"""Rischio del portafoglio di oggi e verifica del VaR sul passato (Fase 4.2, ADR 0021).

Due domande diverse, due serie diverse:

1. **Quanto puo' perdere in un giorno il portafoglio di oggi?** Simulazione storica: i
   pesi di fine periodo applicati ai rendimenti giornalieri in euro degli ultimi
   ``finestra_sedute`` giorni di ogni titolo (rendimenti totali as-of, ADR 0013, per il
   cambio BCE del giorno). La liquidita' ha rendimento zero. Su questa serie: VaR ed ES
   storici, normali (media e covarianza campionarie) ed EWMA (lambda 0,94), volatilita' e
   contributi al rischio di ogni titolo.
2. **Il VaR avrebbe funzionato?** Sui rendimenti realizzati del portafoglio (con i pesi
   dell'epoca), per ogni giorno il VaR storico stimato sui ``finestra_verifica`` giorni
   precedenti; si contano i giorni con perdita oltre il VaR (Kupiec, Christoffersen).

Calendario comune: unione delle sedute dei titoli; un titolo senza seduta in un giorno
(festivita' locale) mantiene l'ultimo livello noto, quindi quel giorno ha rendimento zero
e il successivo recupera (dichiarato).
"""

from __future__ import annotations

import math
from bisect import bisect_right
from collections.abc import Sequence
from datetime import date

import numpy as np
from pydantic import BaseModel, ConfigDict, Field

from iip.engines.backtest.data import FX_MAX_LAG_DAYS, BacktestData
from iip.engines.risk.measures import (
    christoffersen,
    ewma_cov,
    historical_var_es,
    kupiec_pof,
    normal_var_es,
    risk_contributions,
    rolling_historical_var,
)
from iip.engines.series.returns import ReturnKind, build_return_series

TRADING_DAYS = 252
MIN_RISK_DAYS = 250
MIN_BACKTEST_DAYS = 60
SIGNIFICANCE = 0.05


class RiskSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    livello: float = Field(0.975, ge=0.9, le=0.999)
    finestra_sedute: int = Field(504, ge=MIN_RISK_DAYS, le=2520)
    lambda_ewma: float = Field(0.94, ge=0.8, le=0.999)
    finestra_verifica: int = Field(250, ge=100, le=1000)


class Measure(BaseModel):
    model_config = ConfigDict(frozen=True)

    method: str  # storico | normale | ewma
    var: float  # perdita in un giorno, frazione del patrimonio (positiva)
    es: float
    var_eur: float
    es_eur: float


class Contribution(BaseModel):
    model_config = ConfigDict(frozen=True)

    instrument: str
    weight: float
    volatility_annual: float  # del titolo da solo, in euro
    contribution: float  # quota della volatilita' del portafoglio (somma 1)


class VarBacktest(BaseModel):
    model_config = ConfigDict(frozen=True)

    window: int
    days: int
    exceedances: int
    expected: float
    kupiec_lr: float
    kupiec_p: float
    independence_lr: float
    independence_p: float
    conditional_lr: float
    conditional_p: float
    verdict: str
    series: list[tuple[date, float, float]]  # (giorno, rendimento, VaR previsto)


class RiskReport(BaseModel):
    model_config = ConfigDict(frozen=True)

    level: float
    start: date
    end: date
    observations: int
    nav_eur: float
    volatility_annual: float
    measures: list[Measure]
    worst_day: tuple[date, float]
    contributions: list[Contribution]
    backtest: VarBacktest | None
    backtest_reason: str | None
    notes: list[str]


def _fx_lookup(data: BacktestData, ccy: str) -> tuple[list[date], list[float]]:
    by_day: dict[date, float] = {}
    for p in sorted(data.fx.get(ccy, ()), key=lambda p: (p.day, p.known_at)):
        if p.known_at <= data.data_as_of:
            by_day[p.day] = p.per_eur
    days = sorted(by_day)
    return days, [by_day[d] for d in days]


def eur_levels(data: BacktestData, inst: str, end: date) -> tuple[dict[date, float], list[str]]:
    """Livelli di rendimento totale in euro per seduta (conoscenza finale)."""
    inp = data.instruments[inst]
    series = build_return_series(
        inp.bars,
        inp.actions,
        data.data_as_of,
        source_tier=inp.source_tier,
        agreeing_sources=inp.agreeing_sources,
    )
    notes: list[str] = []
    try:
        levels = series.levels(ReturnKind.TOTAL)
    except ValueError:
        levels = series.levels(ReturnKind.PRICE)
        notes.append(f"{inst}: solo rendimenti di prezzo (dividendi non disponibili)")
    if inp.currency == "EUR":
        return {d: v for d, v in levels if d <= end}, notes
    days, vals = _fx_lookup(data, inp.currency)
    out: dict[date, float] = {}
    missing = 0
    for d, v in levels:
        if d > end:
            continue
        j = bisect_right(days, d)
        if j and (d - days[j - 1]).days <= FX_MAX_LAG_DAYS:
            out[d] = v / vals[j - 1]
        else:
            missing += 1
    if missing:
        notes.append(f"{inst}: {missing} sedute senza cambio EUR/{inp.currency} escluse")
    return out, notes


def return_matrix(
    data: BacktestData, instruments: Sequence[str], end: date, window: int
) -> tuple[list[date], np.ndarray, list[str]]:
    """Rendimenti giornalieri in euro allineati sul calendario comune, ultime ``window``
    sedute in cui tutti i titoli hanno gia' un prezzo."""
    notes: list[str] = []
    levels: dict[str, dict[date, float]] = {}
    for inst in instruments:
        levels[inst], n = eur_levels(data, inst, end)
        notes += n
        if not levels[inst]:
            raise ValueError(f"{inst}: nessun prezzo in euro utilizzabile")
    start = max(min(lv) for lv in levels.values())
    calendar = sorted({d for lv in levels.values() for d in lv if d >= start})
    calendar = calendar[-(window + 1) :]
    cols = []
    for inst in instruments:
        lv = levels[inst]
        filled: list[float] = []
        last = None
        for d in calendar:
            last = lv.get(d, last)
            if last is None:
                last = next(v for dd, v in sorted(lv.items(), reverse=True) if dd <= d)
            filled.append(last)
        a = np.array(filled)
        cols.append(a[1:] / a[:-1] - 1)
    matrix = np.column_stack(cols) if cols else np.zeros((len(calendar) - 1, 0))
    return calendar[1:], matrix, notes


def _verdict(p_pof: float, p_cc: float, x: int, expected: float) -> str:
    if p_pof >= SIGNIFICANCE and p_cc >= SIGNIFICANCE:
        return "coerente: superamenti in linea con il livello e non raggruppati"
    if p_pof < SIGNIFICANCE and x > expected:
        return "sottostima il rischio: troppi superamenti"
    if p_pof < SIGNIFICANCE:
        return "prudente: meno superamenti del previsto"
    return "superamenti raggruppati: il rischio cambia nel tempo (vedi EWMA)"


def backtest_var(
    realized: Sequence[tuple[date, float]], spec: RiskSpec
) -> tuple[VarBacktest | None, str | None]:
    if len(realized) < spec.finestra_verifica + MIN_BACKTEST_DAYS:
        return None, (
            f"{len(realized)} rendimenti del portafoglio: ne servono almeno "
            f"{spec.finestra_verifica + MIN_BACKTEST_DAYS} (stima + verifica)"
        )
    r = np.array([x for _, x in realized])
    fc = rolling_historical_var(r, spec.finestra_verifica, spec.livello)
    hits = [bool(-r[t] > v) for t, v in fc]
    p = 1 - spec.livello
    n, x = len(hits), sum(hits)
    lr_pof, p_pof = kupiec_pof(n, x, p)
    lr_ind, p_ind, lr_cc, p_cc = christoffersen(hits, p)
    return (
        VarBacktest(
            window=spec.finestra_verifica,
            days=n,
            exceedances=x,
            expected=n * p,
            kupiec_lr=lr_pof,
            kupiec_p=p_pof,
            independence_lr=lr_ind,
            independence_p=p_ind,
            conditional_lr=lr_cc,
            conditional_p=p_cc,
            verdict=_verdict(p_pof, p_cc, x, n * p),
            series=[(realized[t][0], float(r[t]), v) for t, v in fc],
        ),
        None,
    )


def compute_risk(
    data: BacktestData,
    weights: dict[str, float],
    nav_eur: float,
    end: date,
    realized: Sequence[tuple[date, float]],
    spec: RiskSpec,
) -> tuple[RiskReport | None, str | None]:
    """``weights``: pesi investiti a fine periodo (il resto e' liquidita' a rendimento zero)."""
    held = sorted(k for k, v in weights.items() if v > 0)
    if not held:
        return None, "nessuna posizione aperta: solo liquidita'"
    days, m, notes = return_matrix(data, held, end, spec.finestra_sedute)
    if len(days) < MIN_RISK_DAYS:
        return None, (
            f"{len(days)} sedute comuni a tutti i titoli: ne servono almeno {MIN_RISK_DAYS}"
        )
    if len(days) < spec.finestra_sedute:
        notes.append(
            f"finestra ridotta a {len(days)} sedute: lo storico comune dei titoli e' piu' corto"
        )
    w = np.array([weights[k] for k in held])
    port = m @ w
    level = spec.livello
    h_var, h_es = historical_var_es(port, level)
    cov = np.cov(m, rowvar=False, ddof=1).reshape(len(held), len(held))
    mu = float(port.mean())
    sigma, rc = risk_contributions(w, cov)
    n_var, n_es = normal_var_es(mu, sigma, level)
    e_sigma, _ = risk_contributions(w, ewma_cov(m, spec.lambda_ewma))
    e_var, e_es = normal_var_es(0.0, e_sigma, level)

    def measure(name: str, var: float, es: float) -> Measure:
        return Measure(method=name, var=var, es=es, var_eur=var * nav_eur, es_eur=es * nav_eur)

    worst = int(np.argmin(port))
    vols = np.sqrt(np.diag(cov) * TRADING_DAYS)
    contribs = [
        Contribution(
            instrument=k,
            weight=float(w[i]),
            volatility_annual=float(vols[i]),
            contribution=float(rc[i] / sigma) if sigma > 0 else 0.0,
        )
        for i, k in enumerate(held)
    ]
    contribs.sort(key=lambda c: -c.contribution)
    bt, bt_reason = backtest_var(realized, spec)
    if days and (end - days[-1]).days > FX_MAX_LAG_DAYS:
        notes.append(f"ultimo rendimento comune al {days[-1]}: dati recenti mancanti")
    return (
        RiskReport(
            level=level,
            start=days[0],
            end=days[-1],
            observations=len(days),
            nav_eur=nav_eur,
            volatility_annual=sigma * math.sqrt(TRADING_DAYS),
            measures=[
                measure("storico", h_var, h_es),
                measure("normale", n_var, n_es),
                measure("ewma", e_var, e_es),
            ],
            worst_day=(days[worst], float(port[worst])),
            contributions=contribs,
            backtest=bt,
            backtest_reason=bt_reason,
            notes=notes,
        ),
        None,
    )
