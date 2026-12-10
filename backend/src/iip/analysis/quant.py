"""Statistiche di rischio/rendimento, regressioni a fattori e punteggi fattoriali con i soli
dati noti alla data (``iip statistiche``, ``iip fattori``; ADR 0015)."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, datetime, timedelta
from typing import Any

import numpy as np

from iip.analysis.series import load_series
from iip.core.watchlist import WatchedInstrument, Watchlist
from iip.dal.adapters.french import subject_for
from iip.dal.models import Fact
from iip.db.repository import Repository
from iip.engines.fundamentals.concepts import ALL_CONCEPTS, Item
from iip.engines.fundamentals.quarterly import build_quarters
from iip.engines.fundamentals.ratios import compute_ratios
from iip.engines.fundamentals.statements import build_history
from iip.engines.market import RateConvention, annual_effective
from iip.engines.quant.factors import MODELS, ScoreRow, cross_sectional_scores, factor_regression
from iip.engines.quant.stats import TRADING_DAYS, return_stats
from iip.engines.series.market_cap import ALL_SHARE_CONCEPTS, market_cap
from iip.engines.series.returns import ReturnKind, ReturnSeries

# Tasso privo di rischio a breve per Sharpe e Sortino.
SHORT_RATE = {
    "USD": ("FRED:DTB3", "DTB3", RateConvention.DISCOUNT_3M, "Treasury bill 3 mesi (FRED DTB3)"),
    "EUR": ("ECB:YC_AAA", "spot_3M", RateConvention.CONTINUOUS, "curva BCE AAA 3 mesi"),
}
RATE_MAX_LAG_DAYS = 10
FACTOR_NAMES = ("Mkt-RF", "SMB", "HML", "RMW", "CMA", "Mom", "RF")
# Pesi del punteggio composito (ipotesi modificabili, design della Fase 3).
SCORE_WEIGHTS = {
    "valore": 0.25,
    "qualita": 0.25,
    "momentum": 0.2,
    "bassa_volatilita": 0.15,
    "crescita": 0.15,
}
MOMENTUM_SKIP = 21  # momentum 12-1: si esclude l'ultimo mese (inversione di breve)


def factor_region(item: WatchedInstrument | None, currency: str) -> str:
    if item is not None and item.factor_region:
        return item.factor_region
    return "US" if currency == "USD" else "Europe"


def _sorted_values(facts: list[Fact]) -> list[tuple[date, float]]:
    return sorted((f.period.end, float(f.value)) for f in facts)


def daily_risk_free(
    repo: Repository, currency: str, days: Sequence[date], as_of: datetime
) -> tuple[list[float] | None, str, list[str]]:
    """Tasso giornaliero per ogni seduta: ultimo valore pubblicato prima della seduta."""
    if currency not in SHORT_RATE:
        return None, "", [f"nessun tasso a breve per {currency}"]
    subject, metric, conv, label = SHORT_RATE[currency]
    rates = _sorted_values(repo.subject_facts_as_of(subject, [metric], as_of))
    if not rates:
        return None, "", [f"manca {label}: viene scaricato dai job notturni"]
    out: list[float] = []
    i = -1
    stale = 0
    for d in days:
        while i + 1 < len(rates) and rates[i + 1][0] < d:
            i += 1
        if i < 0 or (d - rates[i][0]).days > RATE_MAX_LAG_DAYS:
            return None, "", [f"{label} non copre il periodo dal {days[0]}"]
        if (d - rates[i][0]).days > 5:
            stale += 1
        annual = annual_effective(rates[i][1], conv)
        out.append((1 + annual) ** (1 / TRADING_DAYS) - 1)
    warns = [f"{stale} sedute con tasso di oltre 5 giorni prima"] if stale else []
    return out, label, warns


def monthly_returns(series: ReturnSeries, as_of: datetime) -> list[tuple[date, float]]:
    """Rendimenti totali mensili dai livelli di fine mese; solo mesi completi."""
    levels = series.levels(ReturnKind.TOTAL)
    month_end: dict[tuple[int, int], tuple[date, float]] = {}
    for d, lv in levels:
        month_end[(d.year, d.month)] = (d, lv)
    keys = sorted(month_end)
    out = []
    for prev, cur in zip(keys, keys[1:], strict=False):
        d, lv = month_end[cur]
        nxt = date(cur[0] + cur[1] // 12, cur[1] % 12 + 1, 1)
        last_day = nxt - timedelta(days=1)
        if last_day >= as_of.date() or (last_day - d).days > 6:
            continue  # mese non concluso o senza prezzi a fine mese
        out.append((last_day, lv / month_end[prev][1] - 1))
    return out


def _usd_per(repo: Repository, currency: str, as_of: datetime) -> dict[date, float] | None:
    """USD per unita' di ``currency`` a ogni data con cambi BCE (valuta per 1 EUR)."""
    usd = dict(
        _sorted_values(repo.subject_facts_as_of("FX:EUR/USD", ["ecb_reference_rate"], as_of))
    )
    if currency == "EUR":
        return usd or None
    other = dict(
        _sorted_values(
            repo.subject_facts_as_of(f"FX:EUR/{currency}", ["ecb_reference_rate"], as_of)
        )
    )
    common = sorted(set(usd) & set(other))
    return {d: usd[d] / other[d] for d in common} or None


def _at_or_before(rates: dict[date, float], d: date) -> float | None:
    best = [k for k in rates if d - timedelta(days=7) <= k <= d]
    return rates[max(best)] if best else None


def quant_report(
    repo: Repository, wl: Watchlist, instrument: str, as_of: datetime, years: int = 5
) -> dict[str, Any]:
    item = wl.instrument(instrument)
    series, notes = load_series(repo, instrument, list(item.sources) if item else [], as_of, years)
    rets = series.returns(ReturnKind.TOTAL)
    days = [d for d, _ in rets]
    rf, rf_label, rf_warn = daily_risk_free(repo, series.currency, days, as_of)
    st = return_stats(days, [r for _, r in rets], rf, rf_label)
    out: dict[str, Any] = {
        "titolo": instrument,
        "as_of": as_of.isoformat(),
        "valuta": series.currency,
        "fonte": series.source_id,
        "qualita_serie": series.quality.model_dump(mode="json"),
        "statistiche": st.model_dump(mode="json"),
        "avvisi": list(series.warnings) + notes + rf_warn,
    }
    region = factor_region(item, series.currency)
    monthly = monthly_returns(series, as_of)
    if series.currency != "USD":
        fx = _usd_per(repo, series.currency, as_of)
        if fx is None:
            out["fattori"] = {"motivo": f"manca il cambio per convertire {series.currency} in USD"}
            return out
        conv = []
        prev_end: date | None = None
        for d, r in monthly:
            start = prev_end or (d.replace(day=1) - timedelta(days=1))
            x0, x1 = _at_or_before(fx, start), _at_or_before(fx, d)
            prev_end = d
            if x0 is not None and x1 is not None:
                conv.append((d, (1 + r) * x1 / x0 - 1))
        monthly = conv
    ff_facts = repo.subject_facts_as_of(subject_for(region), FACTOR_NAMES, as_of)
    table: dict[date, dict[str, float]] = {}
    for f in ff_facts:
        table.setdefault(f.period.end, {})[f.metric] = float(f.value) / 100
    rows = [(d, r, table[d]) for d, r in monthly if d in table and "RF" in table[d]]
    regs: dict[str, Any] = {}
    for model, names in MODELS.items():
        usable = [(d, r, fx) for d, r, fx in rows if all(n in fx for n in names)]
        try:
            reg = factor_regression(
                [r - fx["RF"] for _, r, fx in usable],
                {n: [fx[n] for _, _, fx in usable] for n in names},
                model,
            )
            regs[model] = reg.model_dump(mode="json")
        except ValueError as exc:
            regs[model] = {"motivo": str(exc)}
    out["fattori"] = {
        "regione": region,
        "fonte": "Kenneth R. French Data Library (rendimenti in USD)",
        "mesi_disponibili": len(rows),
        "ultimo_mese": rows[-1][0].isoformat() if rows else None,
        "regressioni": regs,
    }
    return out


def _momentum_and_vol(series: ReturnSeries) -> tuple[float | None, float | None]:
    lv = series.levels(ReturnKind.TOTAL)
    if len(lv) < TRADING_DAYS + 1:
        return None, None
    mom = lv[-1 - MOMENTUM_SKIP][1] / lv[-1 - TRADING_DAYS][1] - 1
    r = [x for d, x in series.returns(ReturnKind.TOTAL) if d > lv[-1 - TRADING_DAYS][0]]
    if len(r) < TRADING_DAYS * 0.8:
        return mom, None
    vol = float(np.std(np.log1p(np.array(r)), ddof=1) * (TRADING_DAYS**0.5))
    return mom, vol


def raw_factors(
    repo: Repository, item: WatchedInstrument, as_of: datetime
) -> tuple[dict[str, float | None], list[str]]:
    """Valori grezzi dei fattori di un titolo ("piu' alto = meglio")."""
    notes: list[str] = []
    raw: dict[str, float | None] = dict.fromkeys(SCORE_WEIGHTS)
    try:
        series, _ = load_series(repo, item.id, list(item.sources), as_of, 2)
    except ValueError as exc:
        return raw, [str(exc)]
    mom, vol = _momentum_and_vol(series)
    raw["momentum"] = mom
    raw["bassa_volatilita"] = -vol if vol is not None else None
    if not item.subject:
        notes.append("senza 'subject': solo momentum e volatilita'")
        return raw, notes
    facts = repo.subject_facts_as_of(item.subject, ALL_CONCEPTS, as_of)
    hist = build_history(facts, item.subject, as_of)
    ratios = {r.name: r for r in compute_ratios(hist) if hist.years and
              r.fiscal_year_end == hist.years[-1].fiscal_year_end}  # fmt: skip
    roic = ratios.get("roic")
    growth = ratios.get("revenue_growth")
    raw["qualita"] = float(roic.value) if roic and roic.value is not None else None
    raw["crescita"] = float(growth.value) if growth and growth.value is not None else None
    q = build_quarters(facts, item.subject, as_of)
    shares = repo.subject_facts_as_of(item.subject, ALL_SHARE_CONCEPTS, as_of)
    end = as_of.date()
    bars = repo.bars_as_of(item.id, end - timedelta(days=10), end, as_of).get(series.source_id, [])
    mc = market_cap(shares, bars, repo.actions_as_of(item.id, as_of), as_of)
    ni = q.ttm.values.get(Item.NET_INCOME) if q.ttm else None
    if mc.value and ni is not None and q.ttm and q.ttm.currency == mc.currency:
        raw["valore"] = float(ni.value) / mc.value
    elif mc.value and q.ttm and q.ttm.currency != mc.currency:
        notes.append("bilancio e prezzo in valute diverse: valore non calcolato")
    else:
        notes.append(mc.reason or "utile degli ultimi 12 mesi non disponibile")
    return raw, notes


def factor_scores(repo: Repository, wl: Watchlist, as_of: datetime) -> dict[str, Any]:
    rows, notes = [], {}
    for item in wl.instruments:
        if item.riferimento:
            continue
        raw, n = raw_factors(repo, item, as_of)
        rows.append(ScoreRow(id=item.id, group=item.sector, raw=raw))
        notes[item.id] = n
    scored = cross_sectional_scores(rows, SCORE_WEIGHTS)
    return {
        "as_of": as_of.isoformat(),
        "pesi": SCORE_WEIGHTS,
        "definizioni": {
            "valore": "utile netto degli ultimi 12 mesi / capitalizzazione",
            "qualita": "ROIC dell'ultimo esercizio",
            "momentum": "rendimento totale da 12 mesi a 1 mese fa",
            "bassa_volatilita": "volatilita' annua dell'ultimo anno, con segno meno",
            "crescita": "crescita dei ricavi dell'ultimo esercizio",
        },
        "titoli": [
            {**s.model_dump(mode="json"), "grezzi": r.raw, "note": notes[r.id]}
            for s, r in zip(scored, rows, strict=True)
        ],
    }
