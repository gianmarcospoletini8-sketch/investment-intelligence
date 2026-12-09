"""Portafoglio simulato in avanti (ADR 0028). Motore puro: riceve ordini e prezzi.

Regole:

- Il capitale iniziale (10.000 EUR) e' liquidita' dal giorno del primo ordine.
- Un ordine scritto il giorno D si esegue all'**apertura della prima seduta dopo D** del
  titolo: non puo' usare prezzi che al momento dell'ordine non si conoscevano. Senza
  quella seduta (non ancora avvenuta o prezzi non ancora scaricati) resta "in attesa".
- **Costi** come nel backtest (``engines.backtest.costs``): commissione 0,10% con minimo
  2,50 EUR, mezzo spread per fascia di liquidita', imposta sulle transazioni negli
  acquisti di titoli italiani, francesi e spagnoli. Nessuna imposta sulle plusvalenze
  (come il backtest di default): il risultato e' prima delle tasse.
- Le posizioni sono tenute in **unita' del livello a rendimento totale** del titolo: split
  e dividendi (reinvestiti, lordi) sono gia' compresi. Le "azioni" mostrate sono il valore
  diviso il prezzo di chiusura, quindi equivalenti.
- Un acquisto senza liquidita' sufficiente non si esegue (non si fanno debiti). Una
  vendita oltre il posseduto vende tutto. Un ordine si puo' annullare finche' e' in attesa.
- **Benchmark**: lo stesso capitale investito il primo giorno nei pesi indicati (60% SPY,
  40% EXSA) con gli stessi costi, poi lasciato fermo.
- Valori in euro al cambio BCE del giorno (l'ultimo noto).
"""

from __future__ import annotations

import bisect
import math
from collections.abc import Mapping, Sequence
from datetime import date
from enum import StrEnum

import numpy as np
from pydantic import BaseModel, ConfigDict, Field

from iip.engines.backtest.costs import CostModel, trade_cost
from iip.engines.risk.measures import historical_var_es

MODEL_VERSION = "1.0"
ADV_DAYS = 20
VAR_LEVEL = 0.975
VAR_WINDOW = 504


class Side(StrEnum):
    BUY = "compra"
    SELL = "vendi"
    CANCEL = "annulla"


class Order(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: int
    decided: date  # giorno (ora italiana) in cui l'ordine e' stato scritto
    instrument: str
    side: Side
    amount_eur: float | None = None  # acquisto: importo investito; vendita: importo
    sell_all: bool = False
    target_id: int | None = None  # per "annulla": l'ordine da annullare


class Bar(BaseModel):
    model_config = ConfigDict(frozen=True)

    day: date
    open_tr: float | None  # apertura nella scala del livello a rendimento totale
    close_tr: float
    close_raw: float
    traded_value: float | None  # chiusura x volume, valuta del titolo


class InstrumentPrices(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    currency: str
    isin_country: str | None = None
    bars: tuple[Bar, ...]


class FxTable:
    """EUR per unita' di valuta, l'ultimo valore noto a ogni giorno."""

    def __init__(self, rates: Mapping[str, Sequence[tuple[date, float]]]):
        self._days = {c: [d for d, _ in sorted(v)] for c, v in rates.items()}
        self._vals = {c: [x for _, x in sorted(v)] for c, v in rates.items()}

    def on(self, currency: str, day: date) -> float | None:
        if currency == "EUR":
            return 1.0
        days = self._days.get(currency)
        if not days:
            return None
        i = bisect.bisect_right(days, day) - 1
        return self._vals[currency][i] if i >= 0 else None


class _Series:
    def __init__(self, p: InstrumentPrices):
        self.p = p
        self.days = [b.day for b in p.bars]

    def first_after(self, day: date) -> Bar | None:
        i = bisect.bisect_right(self.days, day)
        while i < len(self.days):
            if self.p.bars[i].open_tr is not None:
                return self.p.bars[i]
            i += 1
        return None

    def last_on(self, day: date) -> Bar | None:
        i = bisect.bisect_right(self.days, day) - 1
        return self.p.bars[i] if i >= 0 else None

    def adv_eur(self, day: date, fx: FxTable) -> float | None:
        i = bisect.bisect_left(self.days, day)
        vals = [b.traded_value for b in self.p.bars[max(0, i - ADV_DAYS) : i]]
        known = [v for v in vals if v is not None]
        k = fx.on(self.p.currency, day)
        if not known or k is None:
            return None
        return float(np.mean(known)) * k


class Trade(BaseModel):
    model_config = ConfigDict(frozen=True)

    order_id: int
    instrument: str
    side: Side
    decided: date
    status: str  # eseguito / in_attesa / annullato / non_eseguito
    executed: date | None = None
    price: float | None = None  # apertura in valuta del titolo (rettificata come la chiusura)
    amount_eur: float | None = None
    costs_eur: float | None = None
    realized_eur: float | None = None
    note: str = ""


class Position(BaseModel):
    model_config = ConfigDict(frozen=True)

    instrument: str
    currency: str
    units: float
    shares: float  # azioni equivalenti al prezzo di chiusura
    price: float  # ultima chiusura
    value_eur: float
    weight: float
    cost_eur: float  # costo medio carico delle unita' possedute
    unrealized_eur: float


class NavPoint(BaseModel):
    model_config = ConfigDict(frozen=True)

    day: date
    nav: float
    benchmark: float | None


class LedgerResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    start: date | None
    end: date
    capital: float
    cash: float
    nav: float
    total_return: float | None
    benchmark_return: float | None
    max_drawdown: float | None
    costs_eur: float
    realized_eur: float
    positions: list[Position]
    trades: list[Trade]
    curve: list[NavPoint]
    notes: list[str] = Field(default_factory=list)
    model_version: str = MODEL_VERSION


def _cancelled(orders: Sequence[Order]) -> dict[int, date]:
    """Ordine annullato -> giorno dell'annullamento (il primo, se piu' d'uno)."""
    out: dict[int, date] = {}
    for o in sorted(orders, key=lambda x: (x.decided, x.id)):
        if o.side is Side.CANCEL and o.target_id is not None:
            out.setdefault(o.target_id, o.decided)
    return out


def run_ledger(
    capital: float,
    orders: Sequence[Order],
    prices: Mapping[str, InstrumentPrices],
    fx: FxTable,
    end: date,
    benchmark: Mapping[str, float] | None = None,
    costs: CostModel | None = None,
) -> LedgerResult:
    cm = costs or CostModel()
    real = [o for o in orders if o.side is not Side.CANCEL]
    cancelled = _cancelled(orders)
    notes: list[str] = []
    if not real:
        return LedgerResult(
            start=None,
            end=end,
            capital=capital,
            cash=capital,
            nav=capital,
            total_return=None,
            benchmark_return=None,
            max_drawdown=None,
            costs_eur=0.0,
            realized_eur=0.0,
            positions=[],
            trades=[],
            curve=[],
        )
    start = min(o.decided for o in real)
    series = {k: _Series(v) for k, v in prices.items()}

    # 1. quando si esegue ogni ordine
    plan: list[tuple[date, int, Order, Bar]] = []
    trades: dict[int, Trade] = {}
    for o in sorted(real, key=lambda x: (x.decided, x.id)):
        base = Trade(
            order_id=o.id,
            instrument=o.instrument,
            side=o.side,
            decided=o.decided,
            status="in_attesa",
        )
        s = series.get(o.instrument)
        bar = s.first_after(o.decided) if s else None
        if bar is not None and bar.day > end:
            bar = None
        cancel_day = cancelled.get(o.id)
        if cancel_day is not None and (bar is None or cancel_day < bar.day):
            trades[o.id] = base.model_copy(update={"status": "annullato"})
        elif bar is None:
            why = "prezzi della seduta successiva non ancora disponibili" if s else "nessun prezzo"
            trades[o.id] = base.model_copy(update={"note": why})
        else:
            if cancel_day is not None:
                notes.append(f"ordine {o.id}: annullamento arrivato dopo l'esecuzione, ignorato")
            plan.append((bar.day, o.id, o, bar))

    # 2. esecuzione in ordine di data
    cash = capital
    units: dict[str, float] = {}
    basis: dict[str, float] = {}
    cost_total = realized_total = 0.0
    for day, _, o, bar in sorted(plan, key=lambda x: (x[0], x[1])):
        s = series[o.instrument]
        k = fx.on(s.p.currency, day)
        base = Trade(
            order_id=o.id,
            instrument=o.instrument,
            side=o.side,
            decided=o.decided,
            status="non_eseguito",
            executed=day,
        )
        if k is None or bar.open_tr is None:
            trades[o.id] = base.model_copy(update={"note": "cambio non disponibile"})
            continue
        px_eur = bar.open_tr * k
        price_raw = bar.open_tr * bar.close_raw / bar.close_tr
        adv = s.adv_eur(day, fx)
        if o.side is Side.BUY:
            amount = o.amount_eur or 0.0
            c = trade_cost(cm, amount, True, adv, s.p.isin_country, day)
            if amount <= 0 or amount + c.total > cash + 1e-9:
                trades[o.id] = base.model_copy(
                    update={"note": f"liquidita' insufficiente ({cash:,.2f} EUR disponibili)"}
                )
                continue
            cash -= amount + c.total
            units[o.instrument] = units.get(o.instrument, 0.0) + amount / px_eur
            basis[o.instrument] = basis.get(o.instrument, 0.0) + amount + c.total
            cost_total += c.total
            trades[o.id] = base.model_copy(
                update={
                    "status": "eseguito",
                    "price": price_raw,
                    "amount_eur": amount,
                    "costs_eur": c.total,
                }
            )
        else:
            held = units.get(o.instrument, 0.0)
            if held <= 0:
                trades[o.id] = base.model_copy(update={"note": "nessuna posizione da vendere"})
                continue
            value = held * px_eur
            amount = value if o.sell_all or o.amount_eur is None else min(o.amount_eur, value)
            sold = held if amount >= value - 1e-9 else amount / px_eur
            c = trade_cost(cm, amount, False, adv, s.p.isin_country, day)
            share = sold / held
            cost_of_sold = basis.get(o.instrument, 0.0) * share
            realized = amount - c.total - cost_of_sold
            cash += amount - c.total
            units[o.instrument] = held - sold
            basis[o.instrument] = basis.get(o.instrument, 0.0) - cost_of_sold
            if units[o.instrument] <= 1e-12:
                units.pop(o.instrument)
                basis.pop(o.instrument, None)
            cost_total += c.total
            realized_total += realized
            trades[o.id] = base.model_copy(
                update={
                    "status": "eseguito",
                    "price": price_raw,
                    "amount_eur": amount,
                    "costs_eur": c.total,
                    "realized_eur": realized,
                }
            )

    # 3. benchmark: comprato all'apertura della prima seduta dopo il primo ordine
    bench_units: dict[str, float] = {}
    bench_cash = capital if benchmark else 0.0
    for inst, w in (benchmark or {}).items():
        s = series.get(inst)
        bar = s.first_after(start) if s else None
        k = fx.on(s.p.currency, bar.day) if s and bar else None
        if s is None or bar is None or bar.day > end or k is None or bar.open_tr is None:
            notes.append(f"benchmark: {inst} non ancora acquistabile")
            continue
        amount = capital * w
        c = trade_cost(cm, amount, True, s.adv_eur(bar.day, fx), s.p.isin_country, bar.day)
        bench_units[inst] = (amount - c.total) / (bar.open_tr * k)
        bench_cash -= amount

    # 4. valore giorno per giorno (con le posizioni ricostruite dalle esecuzioni)
    executed = sorted(
        (t for t in trades.values() if t.status == "eseguito" and t.executed is not None),
        key=lambda t: (t.executed, t.order_id),
    )
    days = sorted({b.day for s in series.values() for b in s.p.bars if start < b.day <= end})
    curve: list[NavPoint] = []
    run_units: dict[str, float] = {}
    run_cash = capital
    j = 0
    for d in days:
        while j < len(executed) and (executed[j].executed or end) <= d:
            t = executed[j]
            s = series[t.instrument]
            bar = s.last_on(t.executed)  # type: ignore[arg-type]
            k = fx.on(s.p.currency, t.executed)  # type: ignore[arg-type]
            assert bar is not None and bar.open_tr is not None and k is not None
            px = bar.open_tr * k
            amt = t.amount_eur or 0.0
            if t.side is Side.BUY:
                run_units[t.instrument] = run_units.get(t.instrument, 0.0) + amt / px
                run_cash -= amt + (t.costs_eur or 0.0)
            else:
                run_units[t.instrument] = max(0.0, run_units.get(t.instrument, 0.0) - amt / px)
                run_cash += amt - (t.costs_eur or 0.0)
            j += 1
        nav = run_cash + _value(run_units, series, fx, d)
        bnav = bench_cash + _value(bench_units, series, fx, d) if bench_units else None
        curve.append(NavPoint(day=d, nav=nav, benchmark=bnav))

    nav_now = cash + _value(units, series, fx, end)
    positions: list[Position] = []
    for inst, u in sorted(units.items()):
        s = series[inst]
        bar = s.last_on(end)
        k = fx.on(s.p.currency, end)
        if bar is None or k is None:
            continue
        value = u * bar.close_tr * k
        positions.append(
            Position(
                instrument=inst,
                currency=s.p.currency,
                units=u,
                shares=u * bar.close_tr / bar.close_raw,
                price=bar.close_raw,
                value_eur=value,
                weight=value / nav_now if nav_now else 0.0,
                cost_eur=basis.get(inst, 0.0),
                unrealized_eur=value - basis.get(inst, 0.0),
            )
        )
    navs = np.array([p.nav for p in curve]) if curve else np.array([capital])
    peaks = np.maximum.accumulate(navs)
    mdd = float(np.min(navs / peaks - 1)) if curve else None
    last_b = next((p.benchmark for p in reversed(curve) if p.benchmark is not None), None)
    return LedgerResult(
        start=start,
        end=end,
        capital=capital,
        cash=cash,
        nav=nav_now,
        total_return=nav_now / capital - 1,
        benchmark_return=last_b / capital - 1 if last_b is not None else None,
        max_drawdown=mdd,
        costs_eur=cost_total,
        realized_eur=realized_total,
        positions=positions,
        trades=sorted(trades.values(), key=lambda t: (t.decided, t.order_id), reverse=True),
        curve=curve,
        notes=notes,
    )


def _value(
    units: Mapping[str, float], series: Mapping[str, _Series], fx: FxTable, d: date
) -> float:
    total = 0.0
    for inst, u in units.items():
        s = series[inst]
        bar = s.last_on(d)
        k = fx.on(s.p.currency, d)
        if bar is not None and k is not None:
            total += u * bar.close_tr * k
    return total


class VarResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    var: float
    es: float
    days: int
    level: float = VAR_LEVEL


def portfolio_var(
    weights: Mapping[str, float],
    prices: Mapping[str, InstrumentPrices],
    fx: FxTable,
    end: date,
    window: int = VAR_WINDOW,
    level: float = VAR_LEVEL,
) -> VarResult | None:
    """VaR storico a un giorno dei pesi di oggi (liquidita' a rendimento zero) sugli
    ultimi ``window`` giorni di rendimenti in euro; giorno di festa di un mercato = 0."""
    held = {k: w for k, w in weights.items() if w > 0 and k in prices}
    if not held:
        return None
    levels: dict[str, dict[date, float]] = {}
    for inst in held:
        p = prices[inst]
        lv = {}
        for b in p.bars:
            k = fx.on(p.currency, b.day)
            if k is not None and b.day <= end:
                lv[b.day] = b.close_tr * k
        levels[inst] = lv
    days = sorted(set().union(*[set(v) for v in levels.values()]))[-(window + 1) :]
    if len(days) < 60:
        return None
    rets = np.zeros(len(days) - 1)
    for inst, w in held.items():
        lv = levels[inst]
        last = None
        col = []
        for d in days:
            last = lv.get(d, last)
            col.append(last)
        arr = np.array([math.nan if x is None else x for x in col], dtype=float)
        r = arr[1:] / arr[:-1] - 1
        rets += w * np.nan_to_num(r, nan=0.0)
    var, es = historical_var_es(rets, level)
    return VarResult(var=var, es=es, days=len(rets), level=level)
