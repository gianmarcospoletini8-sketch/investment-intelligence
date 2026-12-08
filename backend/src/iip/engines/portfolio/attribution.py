"""Rendimento e attribuzione del portafoglio (Fase 4.5, ADR 0024).

- **Rendimento ponderato nel tempo (TWR)**: prodotto dei rendimenti giornalieri al netto di
  versamenti e prelievi; misura la strategia. **Ponderato per il denaro (MWR)**: tasso
  interno di rendimento dei flussi dell'investitore (capitale iniziale, versamenti,
  prelievi, valore finale); misura il risultato dell'investitore. Senza versamenti i due
  coincidono.
- **Brinson-Fachler** (1985) per segmento (settore se tutti i titoli di portafoglio e
  benchmark hanno un settore, altrimenti area valutaria), giorno per giorno con i pesi di
  chiusura del giorno prima e i rendimenti totali in euro dei titoli; liquidita' come
  segmento a parte. Effetti giornalieri collegati sul periodo con Carino (1999): la somma
  di allocazione, selezione e interazione e' esattamente la differenza tra il rendimento
  "dei titoli" del portafoglio e quello del benchmark. Lo scarto rispetto alla differenza
  effettiva (TWR) viene da costi, imposte, uscite dal listino ed esecuzione: a parte.
- **Effetto cambio**: per i titoli non in euro, rendimento in euro = (1 + locale)(1 +
  cambio) - 1; la parte dovuta al cambio e' peso x (euro - locale), collegata con Carino.
- **Fattori**: regressione Fama-French 5 + momentum dei rendimenti mensili realizzati
  (convertiti in dollari); contributo annuo di ogni fattore = beta x premio medio annuo
  del fattore nel periodo; il resto e' alfa.
"""

from __future__ import annotations

import math
from bisect import bisect_right
from collections.abc import Mapping, Sequence
from datetime import date

import numpy as np
from pydantic import BaseModel, ConfigDict
from scipy.optimize import brentq

from iip.engines.backtest.data import BacktestData
from iip.engines.backtest.engine import SimResult, _cash_rate
from iip.engines.backtest.study import calendar_years
from iip.engines.portfolio.risk import eur_levels
from iip.engines.portfolio.stress import FactorExposure, factor_exposure, monthly_from_daily
from iip.engines.series.returns import ReturnKind, build_return_series

CASH = "liquidita'"
FACTOR_NAMES = ("Mkt-RF", "SMB", "HML", "RMW", "CMA", "Mom")


class Performance(BaseModel):
    model_config = ConfigDict(frozen=True)

    twr_total: float
    twr_annual: float | None
    mwr_annual: float | None
    benchmark_twr_total: float | None
    benchmark_twr_annual: float | None
    flows: list[tuple[date, float]]
    years: float


class SegmentEffect(BaseModel):
    model_config = ConfigDict(frozen=True)

    segment: str
    portfolio_weight: float  # media del periodo
    benchmark_weight: float
    portfolio_return: float | None  # rendimento composto del segmento quando presente
    benchmark_return: float | None
    allocation: float
    selection: float
    interaction: float

    @property
    def total(self) -> float:
        return self.allocation + self.selection + self.interaction


class Brinson(BaseModel):
    model_config = ConfigDict(frozen=True)

    by: str  # "settore" | "area valutaria"
    portfolio_return: float  # dei titoli (pesi x rendimenti), periodo intero
    benchmark_return: float
    allocation: float
    selection: float
    interaction: float
    other: float  # costi, imposte, uscite dal listino, esecuzione: effettiva - attribuita
    segments: list[SegmentEffect]


class FxEffect(BaseModel):
    model_config = ConfigDict(frozen=True)

    total: float  # parte del rendimento del portafoglio dovuta ai cambi
    by_currency: dict[str, float]
    benchmark_total: float | None


class FactorContribution(BaseModel):
    model_config = ConfigDict(frozen=True)

    factor: str
    beta: float
    t_stat: float
    premium_annual: float  # rendimento medio annuo del fattore nel periodo
    contribution_annual: float


class FactorAttribution(BaseModel):
    model_config = ConfigDict(frozen=True)

    exposure: FactorExposure
    risk_free_annual: float
    contributions: list[FactorContribution]
    alpha_annual: float


class AttributionReport(BaseModel):
    model_config = ConfigDict(frozen=True)

    performance: Performance
    brinson: Brinson | None
    brinson_reason: str | None
    fx: FxEffect
    factors: FactorAttribution | None
    factors_reason: str | None
    notes: list[str]


# --- rendimenti ------------------------------------------------------------------------------


def xirr(flows: Sequence[tuple[date, float]]) -> float | None:
    """Tasso annuo che azzera il valore attuale dei flussi (anno di 365,25 giorni)."""
    if len(flows) < 2 or not any(v > 0 for _, v in flows) or not any(v < 0 for _, v in flows):
        return None
    t0 = flows[0][0]

    def npv(r: float) -> float:
        return float(sum(v / (1 + r) ** ((d - t0).days / 365.25) for d, v in flows))

    try:
        return float(brentq(npv, -0.99, 10.0, xtol=1e-10))
    except ValueError:
        return None


def performance(sim: SimResult, bench: SimResult | None) -> Performance:
    r = np.array([x for _, x in sim.returns()])
    years = calendar_years(sim.dates[0], sim.dates[-1])
    total = float(np.prod(1 + r) - 1)
    annual = (1 + total) ** (1 / years) - 1 if years > 0 and total > -1 else None
    flows = sorted(sim.flows.items())
    investor = [(sim.dates[0], -sim.nav[0])] + [(d, -v) for d, v in flows]
    investor.append((sim.dates[-1], sim.nav[-1]))
    merged: dict[date, float] = {}
    for d, v in investor:
        merged[d] = merged.get(d, 0.0) + v
    mwr = xirr(sorted(merged.items()))
    b_total = b_annual = None
    if bench is not None:
        rb = np.array([x for _, x in bench.returns()])
        b_total = float(np.prod(1 + rb) - 1)
        b_annual = (1 + b_total) ** (1 / years) - 1 if years > 0 and b_total > -1 else None
    return Performance(
        twr_total=total,
        twr_annual=annual,
        mwr_annual=mwr,
        benchmark_twr_total=b_total,
        benchmark_twr_annual=b_annual,
        flows=flows,
        years=years,
    )


# --- rendimenti dei titoli ---------------------------------------------------------------------


def _daily(levels: Mapping[date, float], days: Sequence[date]) -> list[float | None]:
    """Rendimento tra sedute consecutive del calendario (ultimo livello noto; None prima del
    primo livello)."""
    keys = sorted(levels)
    out: list[float | None] = []
    prev: float | None = None
    for i, d in enumerate(days):
        j = bisect_right(keys, d)
        cur = levels[keys[j - 1]] if j else None
        out.append(cur / prev - 1 if i and cur is not None and prev else None)
        prev = cur
    return out


def _local_levels(data: BacktestData, inst: str, end: date) -> dict[date, float]:
    inp = data.instruments[inst]
    series = build_return_series(
        inp.bars,
        inp.actions,
        data.data_as_of,
        source_tier=inp.source_tier,
        agreeing_sources=inp.agreeing_sources,
    )
    try:
        lv = series.levels(ReturnKind.TOTAL)
    except ValueError:
        lv = series.levels(ReturnKind.PRICE)
    return {d: v for d, v in lv if d <= end}


def _weights(sim: SimResult, t: int) -> tuple[dict[str, float], float]:
    """Pesi in euro alla chiusura della seduta ``t`` (titoli, liquidita')."""
    nav = sim.nav[t]
    pos = sim.positions[t]
    w = {k: v * k_eur / nav for k, (v, k_eur) in pos.items()} if nav > 0 else {}
    return w, (sim.cash[t] / nav if nav > 0 else 0.0)


def _carino(r: float, b: float) -> float:
    if abs(r - b) < 1e-12:
        return 1 / (1 + r)
    return (math.log1p(r) - math.log1p(b)) / (r - b)


# --- Brinson-Fachler --------------------------------------------------------------------------


def _segments(
    w: Mapping[str, float],
    cash_w: float,
    rc: float,
    eur_ret: Mapping[str, Sequence[float | None]],
    t: int,
    segment_of: Mapping[str, str],
) -> tuple[dict[str, float], dict[str, float], float]:
    """Pesi e contributi per segmento nella seduta ``t``; un titolo senza rendimento quel
    giorno (festivo) contribuisce 0."""
    sw: dict[str, float] = {}
    sc: dict[str, float] = {}
    for k, x in w.items():
        r = eur_ret[k][t]
        s = segment_of.get(k, "altro")
        sw[s] = sw.get(s, 0.0) + x
        sc[s] = sc.get(s, 0.0) + x * (r or 0.0)
    if cash_w:
        sw[CASH] = sw.get(CASH, 0.0) + cash_w
        sc[CASH] = sc.get(CASH, 0.0) + cash_w * rc
    return sw, sc, sum(sc.values())


def brinson(
    sim: SimResult,
    bench: SimResult,
    eur_ret: Mapping[str, Sequence[float | None]],
    cash_ret: Sequence[float],
    segment_of: Mapping[str, str],
    by: str,
    twr_gap: float,
) -> Brinson:
    n = len(sim.dates)
    rows: dict[str, dict[str, float]] = {}
    seg_r: dict[str, list[float]] = {}
    seg_b: dict[str, list[float]] = {}
    days_p: list[float] = []
    days_b: list[float] = []
    effects: list[dict[str, tuple[float, float, float]]] = []
    wsum_p: dict[str, float] = {}
    wsum_b: dict[str, float] = {}
    for t in range(1, n):
        wp, cp = _weights(sim, t - 1)
        wb, cb = _weights(bench, t - 1)

        sp_w, sp_c, rp = _segments(wp, cp, cash_ret[t], eur_ret, t, segment_of)
        sb_w, sb_c, rb = _segments(wb, cb, cash_ret[t], eur_ret, t, segment_of)
        days_p.append(rp)
        days_b.append(rb)
        day: dict[str, tuple[float, float, float]] = {}
        for s in set(sp_w) | set(sb_w):
            pw, bw = sp_w.get(s, 0.0), sb_w.get(s, 0.0)
            rbs = sb_c[s] / bw if abs(bw) > 1e-12 else rb
            rps = sp_c[s] / pw if abs(pw) > 1e-12 else rbs
            a = (pw - bw) * (rbs - rb)
            sel = bw * (rps - rbs)
            inter = (pw - bw) * (rps - rbs)
            day[s] = (a, sel, inter)
            wsum_p[s] = wsum_p.get(s, 0.0) + pw
            wsum_b[s] = wsum_b.get(s, 0.0) + bw
            if abs(pw) > 1e-12:
                seg_r.setdefault(s, []).append(rps)
            if abs(bw) > 1e-12:
                seg_b.setdefault(s, []).append(rbs)
        effects.append(day)
    r_tot = float(np.prod(1 + np.array(days_p)) - 1)
    b_tot = float(np.prod(1 + np.array(days_b)) - 1)
    k = _carino(r_tot, b_tot)
    for day, rp, rb in zip(effects, days_p, days_b, strict=True):
        f = _carino(rp, rb) / k
        for s, (a, sel, inter) in day.items():
            row = rows.setdefault(s, {"a": 0.0, "s": 0.0, "i": 0.0})
            row["a"] += f * a
            row["s"] += f * sel
            row["i"] += f * inter
    m = max(n - 1, 1)
    segments = [
        SegmentEffect(
            segment=s,
            portfolio_weight=wsum_p.get(s, 0.0) / m,
            benchmark_weight=wsum_b.get(s, 0.0) / m,
            portfolio_return=float(np.prod(1 + np.array(seg_r[s])) - 1) if s in seg_r else None,
            benchmark_return=float(np.prod(1 + np.array(seg_b[s])) - 1) if s in seg_b else None,
            allocation=v["a"],
            selection=v["s"],
            interaction=v["i"],
        )
        for s, v in rows.items()
    ]
    segments.sort(key=lambda x: -abs(x.total))
    alloc = sum(x.allocation for x in segments)
    sel = sum(x.selection for x in segments)
    inter = sum(x.interaction for x in segments)
    return Brinson(
        by=by,
        portfolio_return=r_tot,
        benchmark_return=b_tot,
        allocation=alloc,
        selection=sel,
        interaction=inter,
        other=twr_gap - (alloc + sel + inter),
        segments=segments,
    )


def fx_effect(
    sim: SimResult,
    eur_ret: Mapping[str, Sequence[float | None]],
    local_ret: Mapping[str, Sequence[float | None]],
    cash_ret: Sequence[float],
    currency: Mapping[str, str],
) -> tuple[float, dict[str, float]]:
    """Parte del rendimento (titoli) dovuta ai cambi, collegata con Carino."""
    n = len(sim.dates)
    days: list[tuple[float, dict[str, float]]] = []
    for t in range(1, n):
        w, c = _weights(sim, t - 1)
        total = c * cash_ret[t]
        part: dict[str, float] = {}
        for k, x in w.items():
            re, rl = eur_ret[k][t], local_ret[k][t]
            total += x * (re or 0.0)
            if currency[k] != "EUR" and re is not None and rl is not None:
                part[currency[k]] = part.get(currency[k], 0.0) + x * (re - rl)
        days.append((total, part))
    r_tot = float(np.prod([1 + x for x, _ in days]) - 1)
    link = math.log1p(r_tot) / r_tot if abs(r_tot) > 1e-12 else 1.0
    out: dict[str, float] = {}
    for r, part in days:
        f = (math.log1p(r) / r if abs(r) > 1e-12 else 1.0) / link
        for cur, v in part.items():
            out[cur] = out.get(cur, 0.0) + f * v
    return sum(out.values()), out


# --- insieme ---------------------------------------------------------------------------------


def _cash_returns(data: BacktestData, days: Sequence[date]) -> list[float]:
    """Rendimento giornaliero della liquidita', come nel motore."""
    rates = sorted(data.cash_rate)
    return [0.0] + [_cash_rate(rates, d) for d in days[1:]]


def compute_attribution(
    data: BacktestData,
    sim: SimResult,
    bench: SimResult | None,
    sectors: Mapping[str, str | None],
    usd_per_eur: Sequence[tuple[date, float]] = (),
    factors: Mapping[str, Mapping[date, Mapping[str, float]]] | None = None,
    region: str | None = None,
) -> AttributionReport:
    """``sim`` e ``bench`` simulati con ``record_positions``."""
    notes: list[str] = []
    perf = performance(sim, bench)
    days = sim.dates
    end = days[-1]
    insts = sorted(
        {k for p in sim.positions for k in p}
        | {k for p in (bench.positions if bench else []) for k in p}
    )
    eur_ret: dict[str, list[float | None]] = {}
    local_ret: dict[str, list[float | None]] = {}
    currency = {k: data.instruments[k].currency for k in insts}
    for k in insts:
        lv, _ = eur_levels(data, k, end)
        eur_ret[k] = _daily(lv, days)
        local_ret[k] = _daily(_local_levels(data, k, end), days)
    cash_ret = _cash_returns(data, days)

    b_report: Brinson | None = None
    b_reason: str | None = None
    if bench is None or perf.benchmark_twr_total is None:
        b_reason = "serve un benchmark nel file del portafoglio"
    else:
        all_sectors = all(sectors.get(k) for k in insts)
        if all_sectors:
            segment_of = {k: str(sectors[k]) for k in insts}
            by = "settore"
        else:
            segment_of = {k: f"area {currency[k]}" for k in insts}
            by = "area valutaria"
            notes.append(
                "attribuzione per area valutaria: non tutti i titoli (benchmark compreso) hanno "
                "un settore, quindi "
                "allocazione = scelta tra titoli in dollari ed euro, selezione = titoli scelti "
                "dentro ogni area rispetto all'ETF di quell'area"
            )
        gap = perf.twr_total - perf.benchmark_twr_total
        b_report = brinson(sim, bench, eur_ret, cash_ret, segment_of, by, gap)

    fx_tot, fx_by = fx_effect(sim, eur_ret, local_ret, cash_ret, currency)
    b_fx = fx_effect(bench, eur_ret, local_ret, cash_ret, currency)[0] if bench else None

    f_report: FactorAttribution | None = None
    f_reason: str | None = None
    table = (factors or {}).get(region or "")
    if not table:
        f_reason = f"fattori Fama-French ({region}) non disponibili"
    elif not usd_per_eur:
        f_reason = "manca il cambio EUR/USD"
    else:
        rets = sim.returns()
        exp, f_reason = factor_exposure(
            [d for d, _ in rets], [r for _, r in rets], end, usd_per_eur, table, region or ""
        )
        if exp is not None:
            months = [
                d
                for d, _ in monthly_from_daily([d for d, _ in rets], [r for _, r in rets], end)
                if exp.start <= d <= exp.end and d in table
            ]
            contribs = []
            for c in exp.regression.betas:
                vals = [table[d][c.name] for d in months if c.name in table[d]]
                prem = float(np.mean(vals)) * 12 if vals else 0.0
                contribs.append(
                    FactorContribution(
                        factor=c.name,
                        beta=c.value,
                        t_stat=c.t_stat,
                        premium_annual=prem,
                        contribution_annual=c.value * prem,
                    )
                )
            rf = [table[d]["RF"] for d in months if "RF" in table[d]]
            f_report = FactorAttribution(
                exposure=exp,
                risk_free_annual=float(np.mean(rf)) * 12 if rf else 0.0,
                contributions=contribs,
                alpha_annual=exp.regression.alpha_monthly.value * 12,
            )
    if perf.flows:
        notes.append(
            f"{len(perf.flows)} versamenti o prelievi: il rendimento ponderato per il denaro "
            "differisce da quello ponderato nel tempo perche' conta quando sono entrati i soldi"
        )
    return AttributionReport(
        performance=perf,
        brinson=b_report,
        brinson_reason=b_reason,
        fx=FxEffect(total=fx_tot, by_currency=fx_by, benchmark_total=b_fx),
        factors=f_report,
        factors_reason=f_reason,
        notes=notes,
    )
