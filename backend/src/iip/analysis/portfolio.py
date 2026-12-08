"""Portafogli dal database (``iip portafoglio file.json``, API ``/api/v1/portfolio``; ADR 0019).

Carica prezzi validati, eventi, cambi BCE e tasso a breve in euro come il backtest
(``analysis.backtest.load_data``), con la conoscenza disponibile a ``as_of``; il motore
(``engines.portfolio``) ricostruisce il portafoglio. Ogni esecuzione si registra in
``calc_run`` (modello ``portafoglio``) con la specifica completa: nulla si sovrascrive.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from datetime import date, datetime, timedelta
from typing import Any

from iip.analysis.backtest import load_data
from iip.analysis.quant import FACTOR_NAMES, daily_risk_free
from iip.core.watchlist import Watchlist
from iip.dal.adapters.french import subject_for
from iip.db.repository import Repository
from iip.engines.backtest.data import BacktestData, ViewFactory
from iip.engines.portfolio.attribution import compute_attribution
from iip.engines.portfolio.build import simulate_portfolio
from iip.engines.portfolio.construction import compute_construction
from iip.engines.portfolio.spec import PortfolioSpec
from iip.engines.portfolio.stress import compute_stress

MODEL = "portafoglio"
# 1.1: prove di stress (ADR 0022); 1.2: proposte di pesi (ADR 0023); 1.3: versamenti,
# rendimento e attribuzione (ADR 0024)
MODEL_VERSION = "1.3"
NO_SECTOR = "senza settore"
NO_COUNTRY = "paese non indicato"
VIEW_DAYS = 30  # finestra della vista per il volume medio (costi)
STRESS_HISTORY_DAYS = 3700  # ~10 anni di storia per crisi passate e fattori
# Tasso a 10 anni per lo scenario sui tassi (punti percentuali), per valuta del titolo.
TEN_YEAR = {
    "USD": ("FRED:DGS10", "DGS10", "Treasury 10 anni (FRED DGS10)"),
    "EUR": ("ECB:YC_AAA", "spot_10Y", "curva BCE AAA 10 anni"),
}
COUNTRY_NAMES = {
    "US": "Stati Uniti",
    "DE": "Germania",
    "FR": "Francia",
    "IT": "Italia",
    "NL": "Paesi Bassi",
    "ES": "Spagna",
    "GB": "Regno Unito",
    "CH": "Svizzera",
    "IE": "Irlanda",
    "BE": "Belgio",
}
DISCLAIMER = (
    "Portafoglio simulato su dati storici: non garantisce risultati futuri. Strumento di "
    "ricerca, non consulenza finanziaria."
)


def _exposures(holdings: list[dict[str, Any]], cash_weight: float, key: str) -> dict[str, float]:
    out: dict[str, float] = {}
    for h in holdings:
        if h["weight"] > 0:
            k = h.get(key) or (NO_COUNTRY if key == "country" else NO_SECTOR)
            out[k] = out.get(k, 0.0) + h["weight"]
    if cash_weight:
        out["liquidita' (EUR)" if key == "currency" else "liquidita'"] = cash_weight
    return dict(sorted(out.items(), key=lambda kv: -kv[1]))


def _sector(wl: Watchlist, instrument: str) -> str | None:
    item = wl.instrument(instrument)
    return item.sector if item else None


def _series(
    repo: Repository, subject: str, metric: str, as_of: datetime
) -> list[tuple[date, float]]:
    facts = repo.subject_facts_as_of(subject, [metric], as_of)
    return sorted((f.period.end, float(f.value)) for f in facts)


def stress_inputs(
    repo: Repository, wl: Watchlist, spec: PortfolioSpec, ids: list[str], end: date, as_of: datetime
) -> tuple[BacktestData, dict[str, Any]]:
    """Dati con storia lunga (fino a ~10 anni e alle crisi indicate) e serie esterne."""
    starts = [s for _, s, _ in spec.stress.historical()]
    earliest = min([*starts, end - timedelta(STRESS_HISTORY_DAYS)])
    data, _ = load_data(repo, wl, ids, min(earliest, spec.dal), as_of)
    yields: dict[str, list[tuple[date, float]]] = {}
    labels: dict[str, str] = {}
    for ccy in sorted({i.currency for i in data.instruments.values()}):
        if ccy in TEN_YEAR:
            subject, metric, label = TEN_YEAR[ccy]
            series = _series(repo, subject, metric, as_of)
            if series:
                yields[ccy], labels[ccy] = series, label
    factors: dict[str, dict[date, dict[str, float]]] = {}
    for region in ("US", "Europe"):
        table: dict[date, dict[str, float]] = {}
        for f in repo.subject_facts_as_of(subject_for(region), FACTOR_NAMES, as_of):
            table.setdefault(f.period.end, {})[f.metric] = float(f.value) / 100
        if table:
            factors[region] = table
    extra = {
        "yields": yields,
        "yield_labels": labels,
        "usd_per_eur": _series(repo, "FX:EUR/USD", "ecb_reference_rate", as_of),
        "factors": factors,
    }
    return data, extra


def run(
    repo: Repository,
    wl: Watchlist,
    spec: PortfolioSpec,
    as_of: datetime,
    now: Callable[[], datetime],
) -> dict[str, Any]:
    started = now()
    ids = sorted(set(spec.holdings) | set(spec.benchmark or {}))
    unknown = [i for i in ids if wl.instrument(i) is None]
    if unknown:
        raise ValueError(f"titoli non nella watchlist: {unknown}")
    data, sources = load_data(repo, wl, ids, spec.dal, as_of)
    end = spec.al or as_of.date()
    calendar = data.calendar(spec.dal, end)
    warnings: list[str] = []
    if calendar:
        rf, _label, rf_warn = daily_risk_free(repo, "EUR", calendar, as_of)
        if rf is not None:
            data = replace(data, cash_rate=tuple(zip(calendar, rf, strict=True)))
        else:
            warnings += [f"liquidita' senza interessi: {w}" for w in rf_warn]
    result, sim, b_sim = simulate_portfolio(data, spec)
    out = result.model_dump(mode="json")
    for h in out["holdings"]:
        item = wl.instrument(h["instrument"])
        h["sector"] = item.sector if item else None
        code = item.exposure_country() if item else None
        h["country"] = COUNTRY_NAMES.get(code, code) if code else None
        h["source"] = sources.get(h["instrument"], {}).get("fonte")
    out["exposures"] = {
        "settore": _exposures(out["holdings"], out["cash_weight"], "sector"),
        "valuta": _exposures(out["holdings"], out["cash_weight"], "currency"),
        "paese": _exposures(out["holdings"], out["cash_weight"], "country"),
    }
    weights = {h["instrument"]: h["weight"] for h in out["holdings"] if h["weight"] > 0}
    extra: dict[str, Any] = {}
    try:
        s_data, extra = stress_inputs(repo, wl, spec, ids, result.end, as_of)
        stress, stress_reason = compute_stress(
            s_data,
            weights,
            result.summary.final_value_eur,
            result.end,
            spec.stress,
            bench_weights=spec.benchmark,
            **extra,
        )
    except ValueError as e:
        stress, stress_reason = None, str(e)
    out["stress"] = stress.model_dump(mode="json") if stress else None
    out["stress_reason"] = stress_reason
    try:
        holdings = {h["instrument"]: h for h in out["holdings"]}
        construction, construction_reason = compute_construction(
            data,
            {k: holdings[k]["weight"] if k in holdings else 0.0 for k in spec.holdings},
            out["cash_weight"],
            result.summary.final_value_eur,
            result.end,
            spec.costruzione,
            {k: _sector(wl, k) for k in spec.holdings},
            spec.cost_model(),
            level=spec.rischio.livello,
            view=ViewFactory(data, VIEW_DAYS, spec.holdings).view(result.end),
            gains={k: (h["value_eur"], h["unrealized_eur"]) for k, h in holdings.items()},
        )
    except ValueError as e:
        construction, construction_reason = None, str(e)
    out["costruzione"] = construction.model_dump(mode="json") if construction else None
    try:
        usd = sum(v for k, v in weights.items() if data.instruments[k].currency == "USD")
        region = spec.stress.regione_fattori or (
            "US" if usd >= sum(weights.values()) / 2 else "Europe"
        )
        attribution = compute_attribution(
            data,
            sim,
            b_sim,
            {k: _sector(wl, k) for k in ids},
            usd_per_eur=extra.get("usd_per_eur", ()),
            factors=extra.get("factors"),
            region=region,
        )
        out["attribuzione"] = attribution.model_dump(mode="json")
        out["attribuzione_reason"] = None
    except ValueError as e:
        out["attribuzione"], out["attribuzione_reason"] = None, str(e)
    out["costruzione_reason"] = construction_reason
    over = {
        k: v
        for k, v in out["exposures"]["settore"].items()
        if k not in (NO_SECTOR, "liquidita'") and v > spec.stress.limite_settore + 1e-9
    }
    if over:
        warnings.append(
            f"settori oltre la soglia indicativa del {spec.stress.limite_settore:.0%}: "
            + ", ".join(f"{k} {v:.1%}" for k, v in over.items())
        )
    out["avvisi"] = warnings + out.pop("warnings")
    out["fonti"] = sources
    out["avvertenza"] = DISCLAIMER
    out["as_of"] = as_of.isoformat()
    params = {
        "nome": spec.nome,
        "specifica": spec.model_dump(mode="json", by_alias=True),
        "as_of": as_of.isoformat(),
    }
    inputs = {
        k: {"barre": len(v.bars), "ultima": v.bars[-1].trade_date.isoformat()}
        for k, v in data.instruments.items()
    }
    run_id = repo.save_calc_run(MODEL, MODEL_VERSION, params, inputs, out, started, now())
    out["calc_run_id"] = run_id
    return out


def compact(report: dict[str, Any]) -> dict[str, Any]:
    """Versione per la riga di comando: senza le serie giornaliere."""
    return {k: v for k, v in report.items() if k not in ("nav", "benchmark_nav", "fonti")}
