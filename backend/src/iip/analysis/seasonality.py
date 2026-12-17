"""Stagionalita' di un titolo, ETF o indice (ADR 0124): livelli a rendimento totale noti alla
data, poi il motore dei test."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from iip.analysis.series import load_series
from iip.core.watchlist import Watchlist
from iip.db.repository import Repository
from iip.engines import seasonality as se
from iip.engines.series.returns import ReturnKind

NOTE = (
    "Rendimenti mensili a rendimento totale nella valuta del titolo. Ogni mese e' confrontato "
    "con gli altri undici (test di Welch) e i valori p sono corretti per le 12 prove fatte "
    "insieme (Holm). Un effetto 'significativo' su pochi anni resta fragile: e' un indizio, non "
    "una regola di investimento; i costi di entrare e uscire spesso lo annullano."
)


def view(
    repo: Repository, wl: Watchlist, instrument: str, as_of: datetime, years: int
) -> dict[str, Any]:
    item = wl.instrument(instrument)
    if item is None:
        raise LookupError(f"titolo sconosciuto: {instrument}")
    series, notes = load_series(repo, instrument, list(item.sources), as_of, years)
    levels = series.levels(ReturnKind.TOTAL)
    out = se.analyse(levels)
    return {
        "instrument": instrument,
        "as_of": as_of.isoformat(),
        "dal": levels[0][0].isoformat() if levels else None,
        **out,
        "avvisi": notes,
        "nota": NOTE,
    }
