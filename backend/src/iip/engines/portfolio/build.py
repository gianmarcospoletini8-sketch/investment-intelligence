"""Ricostruzione di un portafoglio giorno per giorno, in euro (ADR 0019).

Si riusa il motore del backtest (``engines.backtest.engine.simulate``): le decisioni a ogni
data usano solo la vista as-of di quella data (prezzi, cambi BCE ed eventi noti), gli
ordini si eseguono alla seduta successiva con costi, imposte sulle transazioni e, se
richiesto, imposta sulle plusvalenze; dividendi in liquidita' alla data di stacco.

Il portafoglio e' quindi una "strategia" a pesi fissi: a ogni data di ribilanciamento
chiede i pesi obiettivo dei titoli negoziabili a quella data (un titolo senza prezzi
recenti resta in liquidita', dichiarato). Con ``soglia_scostamento`` il motore opera solo
se un peso esce dalla banda.

Fuori dal motore si calcolano: le posizioni a fine periodo (valore, peso effettivo,
quantita' implicita, costo fiscale), la confidenza del portafoglio (media pesata della
qualita' delle serie, ADR 0013) e il confronto con il benchmark.
"""

from __future__ import annotations

from bisect import bisect_left
from collections.abc import Sequence
from datetime import date

from pydantic import BaseModel, ConfigDict

from iip.engines.backtest.costs import trade_cost
from iip.engines.backtest.data import BacktestData, MarketView, ViewFactory, _latest_versions
from iip.engines.backtest.engine import (
    Rebalance,
    SimConfig,
    SimResult,
    realized_moves,
    simulate,
)
from iip.engines.backtest.strategies import Strategy, Weights
from iip.engines.backtest.study import RunSummary, period_stats, summarize
from iip.engines.portfolio.risk import RiskReport, compute_risk
from iip.engines.portfolio.spec import PortfolioSpec
from iip.engines.quant.stats import ReturnStats
from iip.engines.series.returns import build_return_series

# Un titolo e' negoziabile a T se la sua serie as-of ha un prezzo entro questi giorni.
TRADABLE_MAX_LAG_DAYS = 4
VIEW_WINDOW_DAYS = 30
MIN_SESSIONS = 2


class Holding(BaseModel):
    model_config = ConfigDict(frozen=True)

    instrument: str
    currency: str
    target_weight: float  # peso obiettivo (con 'quantita': peso alla prima seduta)
    weight: float  # peso effettivo a fine periodo, sul patrimonio in euro
    value_eur: float
    value_local: float
    price: float | None  # ultima chiusura nota della fonte (valuta del titolo)
    price_date: date | None
    quantity: float | None  # valore / prezzo (quote frazionarie, ADR 0016)
    eur_per_unit: float
    cost_basis_eur: float  # acquisti + costi, al netto della quota venduta
    unrealized_eur: float
    quality: float | None
    quality_reasons: tuple[str, ...] = ()
    below_threshold: bool = False


class RebalanceInfo(BaseModel):
    model_config = ConfigDict(frozen=True)

    day: date
    turnover: float
    selected: int
    capped: int


class PortfolioResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    name: str
    mode: str  # "pesi" | "quantita"
    start: date
    end: date
    initial_capital_eur: float
    summary: RunSummary
    stats: ReturnStats | None
    stats_reason: str | None
    nav: list[tuple[date, float]]  # euro, a chiusura
    benchmark: RunSummary | None
    benchmark_nav: list[tuple[date, float]]  # euro, stesso capitale iniziale
    excess_return_annual: float | None
    holdings: list[Holding]
    cash_eur: float
    cash_weight: float
    confidence: float | None
    commission_eur: float
    spread_eur: float
    ftt_eur: float
    taxes_eur: float
    dividends_eur: float
    rebalances: list[RebalanceInfo]
    skipped_within_band: int
    exits: list[dict[str, object]]
    risk: RiskReport | None = None
    risk_reason: str | None = None
    warnings: list[str]


def _tradable(view: MarketView, inst: str) -> bool:
    if inst not in view.universe:
        return False
    s = view.series(inst)
    return s is not None and (view.date - s.end).days <= TRADABLE_MAX_LAG_DAYS


def fixed_weights(name: str, target: Weights, skipped: list[tuple[date, str]]) -> Strategy:
    """Strategia a pesi fissi: i titoli non negoziabili a T restano in liquidita'."""

    def fn(view: MarketView, _p: dict[str, float]) -> Weights | None:
        out: Weights = {}
        for inst, w in target.items():
            if _tradable(view, inst):
                out[inst] = w
            else:
                skipped.append((view.date, inst))
        return out

    return Strategy(name, "pesi obiettivo del portafoglio", {}, fn, lambda p: VIEW_WINDOW_DAYS)


def initial_weights_from_quantities(
    view: MarketView, data: BacktestData, quantities: dict[str, float], spec: PortfolioSpec
) -> tuple[Weights, float]:
    """Pesi e capitale per comprare ``quantities`` alla prima seduta: controvalore alla
    chiusura nota della decisione, piu' i costi d'acquisto stimati (l'esecuzione avviene
    alla seduta successiva, quindi le quantita' finali possono differire di poco)."""
    values: dict[str, float] = {}
    costs = 0.0
    model = spec.cost_model()
    for inst, q in sorted(quantities.items()):
        if not _tradable(view, inst):
            raise ValueError(f"{inst}: nessun prezzo noto vicino al {view.date}")
        k = view.eur_per_unit(view.currency(inst))
        if k is None:
            raise ValueError(f"{inst}: cambio EUR/{view.currency(inst)} non noto al {view.date}")
        close = float(view.bars(inst)[-1].close)
        values[inst] = q * close * k
        adv = view.adv_eur(inst, model.adv_days)
        country = data.instruments[inst].isin_country
        costs += trade_cost(model, values[inst], True, adv, country, view.date).total
    capital = sum(values.values()) + costs
    return {k: v / capital for k, v in values.items()}, capital


def _holdings(
    data: BacktestData,
    sim: SimResult,
    targets: Weights,
    end: date,
    min_conf: float,
) -> tuple[list[Holding], float | None]:
    nav = sim.nav[-1]
    out: list[Holding] = []
    num = den = 0.0
    for inst in sorted(set(targets) | set(sim.final_positions)):
        inp = data.instruments[inst]
        p = sim.final_positions.get(inst)
        value_local = p.value if p else 0.0
        k = sim.final_eur.get(inp.currency, 1.0 if inp.currency == "EUR" else 0.0)
        value_eur = value_local * k
        known = _latest_versions([b for b in inp.bars if b.provenance.known_at <= data.data_as_of])
        last = next((b for b in reversed(known) if b.trade_date <= end), None)
        price = float(last.close) if last else None
        try:
            q = build_return_series(
                inp.bars,
                inp.actions,
                data.data_as_of,
                source_tier=inp.source_tier,
                agreeing_sources=inp.agreeing_sources,
            ).quality
            quality, reasons = q.score, q.reasons
        except ValueError as e:
            quality, reasons = None, (str(e),)
        w = value_eur / nav if nav > 0 else 0.0
        if w > 0 and quality is not None:
            num += w * quality
            den += w
        cost = p.cost_eur if p else 0.0
        out.append(
            Holding(
                instrument=inst,
                currency=inp.currency,
                target_weight=targets.get(inst, 0.0),
                weight=w,
                value_eur=value_eur,
                value_local=value_local,
                price=price,
                price_date=last.trade_date if last else None,
                quantity=value_local / price if price and value_local else None,
                eur_per_unit=k,
                cost_basis_eur=cost,
                unrealized_eur=value_eur - cost,
                quality=quality,
                quality_reasons=reasons,
                below_threshold=quality is None or quality < min_conf,
            )
        )
    return out, (num / den if den > 0 else None)


def _skipped_note(skipped: Sequence[tuple[date, str]]) -> list[str]:
    by_inst: dict[str, list[date]] = {}
    for d, inst in skipped:
        by_inst.setdefault(inst, []).append(d)
    return [
        f"{inst}: non negoziabile in {len(ds)} date di ribilanciamento (prima {min(ds)}): "
        "la sua quota e' rimasta in liquidita'"
        for inst, ds in sorted(by_inst.items())
    ]


def session_flows(spec: PortfolioSpec, calendar: Sequence[date]) -> dict[date, float]:
    """Versamenti spostati alla prima seduta dalla loro data in poi (sommati se cadono
    nella stessa); quelli dopo l'ultima seduta sono un errore."""
    out: dict[date, float] = {}
    for d, v in sorted((spec.versamenti or {}).items()):
        j = bisect_left(calendar, d)
        if j >= len(calendar):
            raise ValueError(f"versamento del {d} dopo l'ultima seduta con prezzi ({calendar[-1]})")
        day = calendar[max(j, 1)]
        out[day] = out.get(day, 0.0) + v
    return out


def run_portfolio(data: BacktestData, spec: PortfolioSpec) -> PortfolioResult:
    return simulate_portfolio(data, spec)[0]


def simulate_portfolio(
    data: BacktestData, spec: PortfolioSpec
) -> tuple[PortfolioResult, SimResult, SimResult | None]:
    """Come ``run_portfolio``, restituendo anche le simulazioni di portafoglio e benchmark
    (con le posizioni di ogni seduta, per l'attribuzione della Fase 4.5)."""
    end = spec.al or data.data_as_of.date()
    calendar = data.calendar(spec.dal, end)
    if len(calendar) < MIN_SESSIONS:
        raise ValueError(f"nessuna seduta tra {spec.dal} e {end} con prezzi noti")
    bench_w = spec.benchmark or {}
    needed = set(spec.holdings) | set(bench_w)
    missing = sorted(needed - set(data.instruments))
    if missing:
        raise ValueError(f"titoli senza dati di prezzo: {missing}")
    realized = {k: realized_moves(data.instruments[k], data) for k in needed}
    factory = ViewFactory(data, VIEW_WINDOW_DAYS, spec.holdings)
    warnings: list[str] = []
    capital = spec.capitale_iniziale_eur
    if spec.quantita is not None:
        targets, capital = initial_weights_from_quantities(
            factory.view(calendar[0]), data, spec.quantita, spec
        )
        warnings.append(
            f"quantita' comprate alla seduta dopo il {calendar[0]}: capitale iniziale = "
            f"controvalore alla chiusura del {calendar[0]} piu' costi stimati "
            f"({capital:,.2f} EUR); le quantita' eseguite possono differire di poco"
        )
    else:
        targets = dict(spec.pesi or {})
    cfg = SimConfig(
        start=calendar[0],
        end=calendar[-1],
        rebalance=spec.rebalance,
        execution=spec.esecuzione,
        capital_eur=capital,
        costs=spec.cost_model(),
        exit_return=spec.rendimento_uscita,
        min_trade_share=spec.soglia_minima_ordine,
        drift_threshold=spec.soglia_scostamento if spec.pesi is not None else None,
        flows=session_flows(spec, calendar),
        record_positions=True,
    )
    skipped: list[tuple[date, str]] = []
    sim = simulate(
        data, factory, realized, fixed_weights(spec.nome, targets, skipped), {}, cfg, calendar
    )
    if not any(r.turnover > 0 for r in sim.rebalances):
        raise ValueError(
            "nessun ordine eseguito: nessun titolo negoziabile o cambio non noto alla prima "
            f"seduta ({calendar[0]})"
        )
    warnings += _skipped_note(skipped)
    summary = summarize({}, sim, spec.rebalance)
    stats, reason = period_stats(data, sim.returns())

    b_summary, b_nav = None, []
    b_kept: SimResult | None = None
    if bench_w:
        b_skipped: list[tuple[date, str]] = []
        b_sim = simulate(
            data,
            ViewFactory(data, VIEW_WINDOW_DAYS, sorted(bench_w)),
            realized,
            fixed_weights("benchmark", bench_w, b_skipped),
            {},
            cfg,
            calendar,
        )
        if any(r.turnover > 0 for r in b_sim.rebalances):
            b_summary = summarize({}, b_sim, spec.rebalance)
            # stesso capitale e stessi versamenti del portafoglio
            b_nav = list(zip(b_sim.dates, b_sim.nav, strict=True))
            b_kept = b_sim
            warnings += [f"benchmark, {w}" for w in _skipped_note(b_skipped)]
        else:
            warnings.append(
                "benchmark mai comprato (nessun prezzo o cambio noto alla prima seduta): "
                "confronto non disponibile"
            )
    excess = None
    if b_summary and summary.annual_return is not None and b_summary.annual_return is not None:
        excess = summary.annual_return - b_summary.annual_return

    holdings, confidence = _holdings(data, sim, targets, calendar[-1], spec.confidenza_minima)
    low = [h.instrument for h in holdings if h.below_threshold and h.weight > 0]
    if low:
        warnings.append(
            f"posizioni con qualita' dei dati sotto {spec.confidenza_minima:.2f}: "
            f"{', '.join(low)} (i loro numeri vanno letti con cautela)"
        )
    if sim.exits:
        warnings.append(
            f"{len(sim.exits)} uscite dal listino con rendimento di uscita ipotizzato "
            f"{spec.rendimento_uscita:+.0%}"
        )
    warnings += sim.warnings
    nav = sim.nav[-1]
    try:
        risk, risk_reason = compute_risk(
            data,
            {h.instrument: h.weight for h in holdings},
            nav,
            calendar[-1],
            sim.returns(),
            spec.rischio,
        )
    except ValueError as e:
        risk, risk_reason = None, str(e)
    if sim.flows:
        warnings.append(
            f"{len(sim.flows)} versamenti o prelievi (totale {sum(sim.flows.values()):+,.2f} EUR): "
            "rendimenti e statistiche sono ponderati nel tempo, cioe' al netto dei movimenti"
        )
    result = PortfolioResult(
        name=spec.nome,
        mode="quantita" if spec.quantita is not None else "pesi",
        start=calendar[0],
        end=calendar[-1],
        initial_capital_eur=capital,
        summary=summary,
        stats=stats,
        stats_reason=reason,
        nav=list(zip(sim.dates, sim.nav, strict=True)),
        benchmark=b_summary,
        benchmark_nav=b_nav,
        excess_return_annual=excess,
        holdings=holdings,
        cash_eur=sim.final_cash,
        cash_weight=sim.final_cash / nav if nav > 0 else 0.0,
        confidence=confidence,
        commission_eur=sim.commission,
        spread_eur=sim.spread,
        ftt_eur=sim.ftt,
        taxes_eur=sim.taxes,
        dividends_eur=sim.dividends,
        rebalances=[
            RebalanceInfo(day=r.day, turnover=r.turnover, selected=r.selected, capped=r.capped)
            for r in sim.rebalances
        ],
        skipped_within_band=sim.skipped_within_band,
        exits=sim.exits,
        risk=risk,
        risk_reason=risk_reason,
        warnings=warnings,
    )
    return result, sim, b_kept


__all__ = [
    "Holding",
    "PortfolioResult",
    "Rebalance",
    "fixed_weights",
    "run_portfolio",
    "simulate_portfolio",
]
