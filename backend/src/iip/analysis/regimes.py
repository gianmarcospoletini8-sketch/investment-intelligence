"""Regimi di mercato dal database (ADR 0041)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from iip.analysis.goals import monthly_returns
from iip.analysis.series import load_series
from iip.core.watchlist import Watchlist
from iip.dal.adapters import shiller
from iip.db.repository import Repository
from iip.engines.regime.classify import (
    MODEL_VERSION,
    PHASES,
    STRESS,
    VALUATION,
    classify_history,
    conditional_returns,
)
from iip.engines.series.returns import ReturnKind

FIRST_YEAR = 1990  # inizio del VIX
SERIES = {
    "cfnai": ("FRED:CFNAIMA3", "CFNAIMA3"),
    "vix": ("FRED:VIXCLS", "VIXCLS"),
    "credit": ("FRED:BAA10Y", "BAA10Y"),
    "cape": (shiller.SUBJECT, shiller.METRIC),
}
SOURCES = {
    "cfnai": "Fed di Chicago, CFNAI media a 3 mesi (FRED CFNAIMA3), con versioni storiche",
    "vix": "CBOE VIX (FRED VIXCLS), media del mese",
    "credit": "Spread Moody's Baa - Treasury 10 anni (FRED BAA10Y), media del mese",
    "cape": "CAPE dell'S&P 500, Robert Shiller (Yale)",
}
NOTE = (
    "Fasi descritte con i soli dati noti a fine di ogni mese. I rendimenti per fase sono "
    "del mese successivo alla classificazione, in valuta dello strumento: con pochi mesi "
    "per fase sono indizi, non regole."
)


def _months(as_of: datetime) -> list[tuple[int, int]]:
    out = []
    for y in range(FIRST_YEAR, as_of.year + 1):
        for m in range(1, 13):
            if (y, m) <= (as_of.year, as_of.month):
                out.append((y, m))
    return out


def _returns(
    repo: Repository, wl: Watchlist, as_of: datetime
) -> tuple[dict[str, dict[str, float]], dict[str, str]]:
    """Rendimenti mensili per strumento di riferimento ed ETF e, per i titoli, la media dei
    titoli dello stesso settore (pesi uguali)."""
    out: dict[str, dict[str, float]] = {}
    labels: dict[str, str] = {}
    sectors: dict[str, dict[str, list[float]]] = {}
    for item in wl.instruments:
        try:
            series, _ = load_series(repo, item.id, list(item.sources), as_of, 40)
        except ValueError:
            continue
        rets = {
            f"{d.year}-{d.month:02d}": r
            for d, r in monthly_returns(series.levels(ReturnKind.TOTAL))
        }
        if item.subject and not item.riferimento:
            key = f"settore: {item.sector or 'senza settore'}"
            for k, r in rets.items():
                sectors.setdefault(key, {}).setdefault(k, []).append(r)
        else:
            out[item.id] = rets
            labels[item.id] = "strumento"
    for key, by_month in sectors.items():
        out[key] = {k: sum(v) / len(v) for k, v in by_month.items()}
        labels[key] = "settore (titoli della watchlist, pesi uguali)"
    return out, labels


def regimes(repo: Repository, wl: Watchlist, as_of: datetime) -> dict[str, Any]:
    data = {k: repo.fact_versions(*v) for k, v in SERIES.items()}
    history = classify_history(
        _months(as_of), data["cfnai"], data["vix"], data["credit"], data["cape"]
    )
    history = [r for r in history if r.phase or r.stress or r.valuation]
    rets, labels = _returns(repo, wl, as_of)
    current = history[-1] if history else None
    by_lens = {
        lens: conditional_returns(history[:-1], rets, lens)
        for lens in ("phase", "stress", "valuation")
    }
    missing = [SOURCES[k] for k, v in data.items() if not v]
    return {
        "attuale": current.model_dump() if current else None,
        "storico": [r.model_dump() for r in history],
        "per_fase": by_lens,
        "etichette": {"phase": list(PHASES), "stress": list(STRESS), "valuation": list(VALUATION)},
        "strumenti": labels,
        "fonti": SOURCES,
        "dati_mancanti": missing,
        "versione_modello": MODEL_VERSION,
        "avvertenza": NOTE,
    }
