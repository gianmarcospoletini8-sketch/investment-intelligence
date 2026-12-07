"""Portafogli dal database (``iip portafoglio file.json``, API ``/api/v1/portfolio``; ADR 0019).

Carica prezzi validati, eventi, cambi BCE e tasso a breve in euro come il backtest
(``analysis.backtest.load_data``), con la conoscenza disponibile a ``as_of``; il motore
(``engines.portfolio``) ricostruisce il portafoglio. Ogni esecuzione si registra in
``calc_run`` (modello ``portafoglio``) con la specifica completa: nulla si sovrascrive.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from datetime import datetime
from typing import Any

from iip.analysis.backtest import load_data
from iip.analysis.quant import daily_risk_free
from iip.core.watchlist import Watchlist
from iip.db.repository import Repository
from iip.engines.portfolio.build import run_portfolio
from iip.engines.portfolio.spec import PortfolioSpec

MODEL = "portafoglio"
MODEL_VERSION = "1.0"
NO_SECTOR = "senza settore"
DISCLAIMER = (
    "Portafoglio simulato su dati storici: non garantisce risultati futuri. Strumento di "
    "ricerca, non consulenza finanziaria."
)


def _exposures(holdings: list[dict[str, Any]], cash_weight: float, key: str) -> dict[str, float]:
    out: dict[str, float] = {}
    for h in holdings:
        if h["weight"] > 0:
            k = h.get(key) or NO_SECTOR
            out[k] = out.get(k, 0.0) + h["weight"]
    if cash_weight:
        out["liquidita' (EUR)" if key == "currency" else "liquidita'"] = cash_weight
    return dict(sorted(out.items(), key=lambda kv: -kv[1]))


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
    result = run_portfolio(data, spec)
    out = result.model_dump(mode="json")
    for h in out["holdings"]:
        item = wl.instrument(h["instrument"])
        h["sector"] = item.sector if item else None
        h["source"] = sources.get(h["instrument"], {}).get("fonte")
    out["exposures"] = {
        "settore": _exposures(out["holdings"], out["cash_weight"], "sector"),
        "valuta": _exposures(out["holdings"], out["cash_weight"], "currency"),
    }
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
