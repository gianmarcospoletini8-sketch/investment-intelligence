"""Simulazione di un portafoglio giorno per giorno (ADR 0016, METHODOLOGY sezione 8).

Ciclo di ogni data di ribilanciamento T:

1. universo di T dagli eventi di quotazione noti a T (o dedotto dai prezzi, dichiarato);
2. la strategia riceve la vista as-of di T (``data.MarketView``) e restituisce i pesi;
3. gli ordini sono dimensionati sui prezzi e sul patrimonio di T, limitati a una quota del
   volume medio, ed eseguiti alla prima seduta dopo T: all'apertura se la fonte la
   fornisce, altrimenti alla chiusura (dichiarato);
4. vendite prima degli acquisti; gli acquisti si riducono se la liquidita' non basta
   (niente leva); costi e imposte da ``costs``;
5. dividendi accreditati in liquidita' alla data di stacco; titoli usciti dal listino
   liquidati alla data dell'evento con il rendimento di uscita dichiarato.

Rendimenti realizzati: calcolati con la conoscenza finale dei dati (sono cio' che
l'investitore avrebbe ottenuto); le decisioni usano solo la vista as-of.
Portafoglio in euro, posizioni nella valuta del titolo, cambio BCE del giorno.
Quote frazionarie: l'arrotondamento ad azioni intere non e' simulato (dichiarato).
"""

from __future__ import annotations

from bisect import bisect_right
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date
from enum import StrEnum

from iip.dal.models import PriceAdjustment
from iip.engines.backtest.costs import CostModel, TaxLedger, trade_cost
from iip.engines.backtest.data import (
    EXIT_EVENTS,
    FX_MAX_LAG_DAYS,
    BacktestData,
    InstrumentInput,
    MarketView,
    ViewFactory,
    drop_contradicted_exits,
)
from iip.engines.backtest.strategies import Strategy, Weights
from iip.engines.series.returns import build_return_series

# Tentativi (sedute del calendario comune) per eseguire un ordine se il titolo non ha
# prezzo il giorno dopo la decisione; poi l'ordine e' annullato e contato.
MAX_EXEC_ATTEMPTS = 5
WEIGHT_TOLERANCE = 1e-9
CASH_RATE_MAX_LAG_DAYS = 10


class Rebalance(StrEnum):
    NONE = "nessuno"  # solo la prima data (portafogli compra e tieni, Fase 4)
    WEEKLY = "settimanale"
    MONTHLY = "mensile"
    QUARTERLY = "trimestrale"


PERIODS_PER_YEAR = {Rebalance.WEEKLY: 52, Rebalance.MONTHLY: 12, Rebalance.QUARTERLY: 4}


class Execution(StrEnum):
    OPEN = "apertura"
    CLOSE = "chiusura"


@dataclass(frozen=True)
class SimConfig:
    start: date
    end: date
    rebalance: Rebalance = Rebalance.MONTHLY
    execution: Execution = Execution.OPEN
    capital_eur: float = 10_000.0
    costs: CostModel = field(default_factory=CostModel)
    exit_return: float = -0.30
    min_trade_share: float = 0.01  # nessun ordine sotto questa quota del patrimonio
    # Ribilanciamento a soglia (portafogli, Fase 4): a una data di ribilanciamento si opera
    # solo se almeno un peso si discosta dall'obiettivo di piu' di questa quota (punti di
    # peso); None = si opera sempre. La prima data opera comunque.
    drift_threshold: float | None = None
    # Versamenti (positivi) e prelievi (negativi) in euro per data (Fase 4.5, ADR 0024):
    # entrano in liquidita' all'inizio della seduta, che diventa data di ribilanciamento
    # (anche dentro la soglia); un prelievo oltre la liquidita' la rende negativa fino
    # all'esecuzione delle vendite alla seduta successiva.
    flows: dict[date, float] = field(default_factory=dict)
    # Registra valore (valuta del titolo) e cambio di ogni posizione a ogni seduta.
    record_positions: bool = False


@dataclass(frozen=True)
class DayMove:
    """Movimento di un giorno rispetto alla chiusura precedente (conoscenza finale)."""

    price_factor: float  # 1 + rendimento di prezzo (split inclusi)
    dividend: float  # dividendo / chiusura precedente
    intraday: float | None  # chiusura / apertura; None se l'apertura manca


@dataclass(frozen=True)
class Realized:
    moves: dict[date, DayMove]
    exit_date: date | None
    warnings: tuple[str, ...]


def realized_moves(inp: InstrumentInput, data: BacktestData) -> Realized:
    series = build_return_series(
        inp.bars, inp.actions, data.data_as_of, source_tier=inp.source_tier
    )
    opens: dict[date, float | None] = {}
    for b in sorted(inp.bars, key=lambda b: (b.trade_date, b.provenance.known_at)):
        if b.provenance.known_at <= data.data_as_of:
            opens[b.trade_date] = float(b.open) if b.open is not None and b.open > 0 else None
    moves: dict[date, DayMove] = {}
    for p in series.points[1:]:
        total = p.total_return
        assert total is not None
        if series.adjustment is PriceAdjustment.SPLIT_DIVIDEND or p.price_return is None:
            price, div = 1 + total, 0.0
        else:
            price, div = 1 + p.price_return, total - p.price_return
        o = opens.get(p.trade_date)
        moves[p.trade_date] = DayMove(price, div, p.close / o if o else None)
    exit_date = None
    last_trade = max(
        (b.trade_date for b in inp.bars if b.provenance.known_at <= data.data_as_of), default=None
    )
    kept, _ = drop_contradicted_exits(
        [e for e in inp.listing if e.provenance.known_at <= data.data_as_of], last_trade
    )
    events = sorted(kept, key=lambda e: e.event_date)
    if events and events[-1].event_type in EXIT_EVENTS:
        exit_date = events[-1].event_date
    return Realized(moves, exit_date, series.warnings)


def rebalance_dates(calendar: Sequence[date], freq: Rebalance) -> list[date]:
    """Ultima seduta di ogni settimana, mese o trimestre del calendario. L'ultima seduta
    disponibile non conta: il periodo potrebbe non essere finito e non c'e' esecuzione.
    Con ``NONE`` nessuna data (il motore aggiunge sempre la prima seduta)."""
    if freq is Rebalance.NONE:
        return []

    def key(d: date) -> tuple[int, int]:
        if freq is Rebalance.WEEKLY:
            iso = d.isocalendar()
            return (iso.year, iso.week)
        if freq is Rebalance.MONTHLY:
            return (d.year, d.month)
        return (d.year, (d.month - 1) // 3)

    return [d for d, nxt in zip(calendar, calendar[1:], strict=False) if key(d) != key(nxt)]


@dataclass
class Position:
    value: float = 0.0  # valuta del titolo
    cost_eur: float = 0.0  # costo fiscale (acquisti + costi)


@dataclass
class Order:
    local: float  # controvalore pianificato a T, valuta del titolo (negativo = vendita)
    close_all: bool
    decided: date
    adv_eur: float | None  # liquidita' nota a T, per lo spread
    attempts: int = 0


@dataclass
class RebalanceRecord:
    day: date
    weights: Weights
    universe: int
    selected: int
    deduced: int
    turnover: float  # controvalore ordinato / patrimonio
    capped: int
    no_fx: list[str] = field(default_factory=list)  # valute senza cambio noto a T


@dataclass
class SimResult:
    dates: list[date]
    nav: list[float]  # euro, a chiusura
    rebalances: list[RebalanceRecord]
    commission: float = 0.0
    spread: float = 0.0
    ftt: float = 0.0
    taxes: float = 0.0
    dividends: float = 0.0
    unfilled: int = 0
    exits: list[dict[str, object]] = field(default_factory=list)
    stale_fx_days: int = 0
    exec_at_close: int = 0
    skipped_within_band: int = 0  # date di ribilanciamento saltate: pesi entro la soglia
    warnings: list[str] = field(default_factory=list)
    # Stato a fine periodo: posizioni (valuta del titolo e costo fiscale), liquidita' in
    # euro e euro per unita' di valuta usati per l'ultima valorizzazione.
    final_positions: dict[str, Position] = field(default_factory=dict)
    final_cash: float = 0.0
    final_eur: dict[str, float] = field(default_factory=dict)
    # Con ``SimConfig.flows``: importi applicati per data. Con ``record_positions``: per
    # ogni seduta {titolo: (valore in valuta, euro per unita')} e liquidita' in euro.
    flows: dict[date, float] = field(default_factory=dict)
    positions: list[dict[str, tuple[float, float]]] = field(default_factory=list)
    cash: list[float] = field(default_factory=list)

    def returns(self) -> list[tuple[date, float]]:
        """Rendimenti giornalieri al netto di versamenti e prelievi (ponderati nel tempo)."""
        return [
            (d, (v - self.flows.get(d, 0.0)) / p - 1)
            for d, v, p in zip(self.dates[1:], self.nav[1:], self.nav[:-1], strict=True)
        ]

    def turnover_annual(self, freq: Rebalance) -> float:
        if not self.rebalances:
            return 0.0
        if freq is Rebalance.NONE or len(self.rebalances) < 2:
            years = max((self.dates[-1] - self.dates[0]).days / 365.25, 1 / 365.25)
            return sum(r.turnover for r in self.rebalances) / 2 / years
        one_way = sum(r.turnover for r in self.rebalances) / len(self.rebalances) / 2
        return one_way * PERIODS_PER_YEAR[freq]


def _cash_rate(rates: Sequence[tuple[date, float]], d: date) -> float:
    best = None
    for rd, r in rates:
        if rd <= d:
            best = (rd, r)
        else:
            break
    if best is None or (d - best[0]).days > CASH_RATE_MAX_LAG_DAYS:
        return 0.0
    return best[1]


def simulate(
    data: BacktestData,
    factory: ViewFactory,
    realized: dict[str, Realized],
    strategy: Strategy,
    params: dict[str, float],
    cfg: SimConfig,
    calendar: Sequence[date],
) -> SimResult:
    """Simula la strategia con i parametri dati tra ``cfg.start`` e ``cfg.end``."""
    days = [d for d in calendar if cfg.start <= d <= cfg.end]
    if len(days) < 2:
        raise ValueError("periodo senza sedute sufficienti")
    rebal = set(rebalance_dates(days + [d for d in calendar if d > cfg.end][:1], cfg.rebalance))
    rebal.add(days[0])
    flow_days = {d for d in cfg.flows if days[0] < d <= days[-1]}
    if len(flow_days) != len(cfg.flows):
        raise ValueError("versamenti e prelievi devono cadere tra la seconda e l'ultima seduta")
    rebal |= {d for d in flow_days if d != days[-1]}
    costs = cfg.costs
    ledger = (
        TaxLedger(costs.capital_gains_tax, costs.loss_carry_years)
        if costs.capital_gains_tax
        else None
    )
    inputs = data.instruments
    rates = sorted(data.cash_rate)
    last_eur: dict[str, float] = {"EUR": 1.0}
    res = SimResult(dates=[], nav=[], rebalances=[])

    fx_days, fx_vals = _fx_tables(data)

    def eur(ccy: str, d: date) -> float:
        if ccy == "EUR":
            return 1.0
        r = None
        if ccy in fx_days:
            j = bisect_right(fx_days[ccy], d)
            if j and (d - fx_days[ccy][j - 1]).days <= FX_MAX_LAG_DAYS:
                r = fx_vals[ccy][j - 1]
        if r is None:
            res.stale_fx_days += 1
            if ccy not in last_eur:
                raise ValueError(f"cambio EUR/{ccy} mancante all'inizio del backtest")
            return last_eur[ccy]
        last_eur[ccy] = 1 / r
        return 1 / r

    cash = cfg.capital_eur
    pos: dict[str, Position] = {}
    orders: dict[str, Order] = {}
    first_decision = True

    for i, d in enumerate(days):
        if i > 0:
            cash *= 1 + _cash_rate(rates, d)
            if d in flow_days:
                cash += cfg.flows[d]
                res.flows[d] = cfg.flows[d]
            fx_today = {c: eur(c, d) for c in {inputs[k].currency for k in set(pos) | set(orders)}}
            # 1. movimento fino al momento dell'esecuzione e dividendi
            exec_factor: dict[str, float] = {}
            post: dict[str, float] = {}
            for inst in sorted(set(pos) | set(orders)):
                mv = realized[inst].moves.get(d)
                if mv is None:
                    if inst in orders:
                        orders[inst].attempts += 1
                        if orders[inst].attempts >= MAX_EXEC_ATTEMPTS:
                            del orders[inst]
                            res.unfilled += 1
                    continue
                p = pos.setdefault(inst, Position())
                k = fx_today[inputs[inst].currency]
                if p.value:
                    div = p.value * mv.dividend * k
                    tax = ledger.dividend(div) if ledger else 0.0
                    cash += div - tax
                    res.dividends += div
                    res.taxes += tax
                if inst in orders and cfg.execution is Execution.OPEN and mv.intraday:
                    pre, post[inst] = mv.price_factor / mv.intraday, mv.intraday
                else:
                    if inst in orders and cfg.execution is Execution.OPEN:
                        res.exec_at_close += 1
                    pre, post[inst] = mv.price_factor, 1.0
                p.value *= pre
                if inst in orders:
                    exec_factor[inst] = pre
            # 2. vendite, 3. acquisti
            sells = [x for x in exec_factor if orders[x].local < 0]
            buys = [x for x in exec_factor if orders[x].local > 0]
            for inst in sells:
                o, p = orders.pop(inst), pos[inst]
                k = fx_today[inputs[inst].currency]
                value_eur = p.value * k
                amount = (
                    value_eur if o.close_all else min(-o.local * exec_factor[inst] * k, value_eur)
                )
                if amount <= 0:
                    continue
                c = trade_cost(costs, amount, False, o.adv_eur, inputs[inst].isin_country, d)
                frac = 1.0 if o.close_all else amount / value_eur
                gain = amount - c.total - frac * p.cost_eur
                tax = ledger.realize(gain, d) if ledger else 0.0
                cash += amount - c.total - tax
                res.commission += c.commission
                res.spread += c.spread
                res.taxes += tax
                p.value *= 1 - frac
                p.cost_eur *= 1 - frac
            plan = {
                inst: orders[inst].local * exec_factor[inst] * fx_today[inputs[inst].currency]
                for inst in buys
            }

            legs = [(a, orders[x].adv_eur, inputs[x].isin_country) for x, a in plan.items()]
            scale = 1.0
            if legs and _buy_need(costs, legs, 1.0, d) > cash:
                # quota massima degli acquisti pagabile con la liquidita' (bisezione)
                lo, hi = 0.0, 1.0
                for _ in range(60):
                    mid = (lo + hi) / 2
                    lo, hi = (mid, hi) if _buy_need(costs, legs, mid, d) <= cash else (lo, mid)
                scale = lo
            for inst, a in plan.items():
                o = orders.pop(inst)
                amount = a * scale
                if amount <= 0:
                    continue
                c = trade_cost(costs, amount, True, o.adv_eur, inputs[inst].isin_country, d)
                cash -= amount + c.total
                res.commission += c.commission
                res.spread += c.spread
                res.ftt += c.ftt
                p = pos[inst]
                p.value += amount / fx_today[inputs[inst].currency]
                p.cost_eur += amount + c.total
            # 4. movimento dall'esecuzione alla chiusura
            for inst, f in post.items():
                pos[inst].value *= f
            # 5. uscite dal listino
            for inst in sorted(pos):
                ex = realized[inst].exit_date
                p = pos[inst]
                if ex is not None and ex <= d and p.value > 0:
                    k = fx_today.get(inputs[inst].currency) or eur(inputs[inst].currency, d)
                    proceeds = p.value * k * (1 + cfg.exit_return)
                    tax = ledger.realize(proceeds - p.cost_eur, d) if ledger else 0.0
                    cash += proceeds - tax
                    res.taxes += tax
                    res.exits.append(
                        {
                            "titolo": inst,
                            "data_uscita": ex.isoformat(),
                            "liquidato_il": d.isoformat(),
                            "rendimento_uscita": cfg.exit_return,
                        }
                    )
                    p.value, p.cost_eur = 0.0, 0.0
                    orders.pop(inst, None)
            pos = {k: v for k, v in pos.items() if v.value > 0 or k in orders}
        nav = cash + sum(p.value * eur(inputs[k].currency, d) for k, p in pos.items() if p.value)
        if d in flow_days and nav <= 0:
            raise ValueError(f"prelievo del {d} superiore al patrimonio")
        res.dates.append(d)
        res.nav.append(nav)
        if cfg.record_positions:
            res.positions.append(
                {k: (p.value, eur(inputs[k].currency, d)) for k, p in pos.items() if p.value}
            )
            res.cash.append(cash)
        if d in rebal and d != days[-1]:
            view = factory.view(d)
            call = dict(params)
            call["_prima_data"] = 1.0 if first_decision else 0.0
            weights = strategy.fn(view, call)
            if weights is None:
                continue
            _check_weights(weights, view.universe, d)
            if (
                cfg.drift_threshold is not None
                and not first_decision
                and d not in flow_days
                and _max_drift(weights, pos, view, inputs, nav) <= cfg.drift_threshold
            ):
                res.skipped_within_band += 1
                continue
            orders, rec = _plan(weights, pos, view, inputs, nav, cfg, d)
            if orders:
                # "prima data" = prima con ordini davvero piazzati (non solo pesi: un ordine
                # puo' mancare per cambio non noto o volume nullo)
                first_decision = False
            rec.universe = len(view.universe)
            rec.deduced = len(view.deduced_from_prices)
            if weights or rec.turnover > 0:  # le date senza nulla da fare non contano
                res.rebalances.append(rec)
    res.final_positions = {k: Position(p.value, p.cost_eur) for k, p in pos.items() if p.value}
    res.final_cash = cash
    res.final_eur = {c: eur(c, days[-1]) for c in {inputs[k].currency for k in res.final_positions}}
    held = sorted({x for r in res.rebalances for x in r.weights})
    res.warnings += [f"{k}: {w}" for k in held for w in realized[k].warnings]
    if no_fx := sorted({c for r in res.rebalances for c in r.no_fx}):
        n = sum(1 for r in res.rebalances if r.no_fx)
        res.warnings.append(
            f"{n} ribilanciamenti senza ordini su titoli in {', '.join(no_fx)}: cambio con "
            "l'euro non noto alla data (scaricare lo storico dei cambi BCE)"
        )
    if scale_short := sum(1 for r in res.rebalances if r.capped):
        res.warnings.append(
            f"{scale_short} ribilanciamenti con ordini ridotti dal limite di volume"
        )
    return res


def _fx_tables(data: BacktestData) -> tuple[dict[str, list[date]], dict[str, list[float]]]:
    """Cambi con la conoscenza finale: per ogni giorno l'ultima versione nota."""
    days: dict[str, list[date]] = {}
    vals: dict[str, list[float]] = {}
    for ccy, pts in data.fx.items():
        by_day: dict[date, float] = {}
        for p in sorted(pts, key=lambda p: (p.day, p.known_at)):
            if p.known_at <= data.data_as_of:
                by_day[p.day] = p.per_eur
        days[ccy] = sorted(by_day)
        vals[ccy] = [by_day[x] for x in days[ccy]]
    return days, vals


def _buy_need(
    costs: CostModel, legs: list[tuple[float, float | None, str | None]], scale: float, d: date
) -> float:
    """Liquidita' necessaria per gli acquisti ridotti alla quota ``scale``, costi inclusi."""
    return sum(
        a * scale + trade_cost(costs, a * scale, True, adv, country, d).total
        for a, adv, country in legs
    )


def _max_drift(
    weights: Weights,
    pos: dict[str, Position],
    view: MarketView,
    inputs: dict[str, InstrumentInput],
    nav: float,
) -> float:
    """Scostamento massimo (in punti di peso) tra pesi correnti e obiettivo. Un titolo con
    cambio non noto a T conta come scostamento pieno: non si puo' sapere se e' in banda."""
    if nav <= 0:
        return float("inf")
    worst = 0.0
    for inst in set(weights) | {k for k, p in pos.items() if p.value > 0}:
        current = 0.0
        if inst in pos and pos[inst].value > 0:
            k = view.eur_per_unit(inputs[inst].currency)
            if k is None:
                return float("inf")
            current = pos[inst].value * k / nav
        worst = max(worst, abs(current - weights.get(inst, 0.0)))
    return worst


def _check_weights(w: Weights, universe: Sequence[str], d: date) -> None:
    outside = set(w) - set(universe)
    if outside:
        raise ValueError(f"{d}: pesi su titoli fuori dall'universo noto: {sorted(outside)}")
    if any(v < 0 for v in w.values()):
        raise ValueError(f"{d}: pesi negativi non ammessi (niente vendite allo scoperto)")
    if sum(w.values()) > 1 + WEIGHT_TOLERANCE:
        raise ValueError(f"{d}: somma dei pesi {sum(w.values()):.4f} oltre 1 (niente leva)")


def _plan(
    weights: Weights,
    pos: dict[str, Position],
    view: MarketView,
    inputs: dict[str, InstrumentInput],
    nav: float,
    cfg: SimConfig,
    d: date,
) -> tuple[dict[str, Order], RebalanceRecord]:
    orders: dict[str, Order] = {}
    traded = 0.0
    capped = 0
    rec_no_fx: set[str] = set()
    for inst in sorted(set(weights) | {k for k, p in pos.items() if p.value > 0}):
        ccy = inputs[inst].currency
        k = view.eur_per_unit(ccy)
        if k is None:
            rec_no_fx.add(ccy)  # cambio non noto a T: nessun ordine (avviso del motore)
            continue
        current = pos[inst].value * k if inst in pos else 0.0
        target = weights.get(inst, 0.0) * nav
        delta = target - current
        close_all = target == 0 and current > 0
        if not close_all and abs(delta) < cfg.min_trade_share * nav:
            continue
        adv = view.adv_eur(inst, cfg.costs.adv_days) if inst in view.universe else None
        if adv is not None and abs(delta) > cfg.costs.max_adv_share * adv:
            delta = cfg.costs.max_adv_share * adv * (1 if delta > 0 else -1)
            close_all = False
            capped += 1
        traded += abs(delta)
        orders[inst] = Order(local=delta / k, close_all=close_all, decided=d, adv_eur=adv)
    rec = RebalanceRecord(
        day=d,
        weights=dict(weights),
        universe=0,
        selected=sum(1 for v in weights.values() if v > 0),
        deduced=0,
        turnover=traded / nav if nav > 0 else 0.0,
        capped=capped,
        no_fx=sorted(rec_no_fx),
    )
    return orders, rec


__all__ = [
    "Execution",
    "Position",
    "Rebalance",
    "SimConfig",
    "SimResult",
    "realized_moves",
    "rebalance_dates",
    "simulate",
]
