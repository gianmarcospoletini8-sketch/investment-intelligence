"""Analoghi storici (ADR 0127): fine mese a rendimento totale, noti alla data, di ogni titolo
dell'elenco, poi il motore di ricerca e confronto."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from iip.analysis.series import load_series
from iip.core.watchlist import Watchlist
from iip.db.repository import Repository
from iip.engines import analogs as an
from iip.engines.seasonality import month_ends
from iip.engines.series.returns import ReturnKind

HISTORY_YEARS = 30
MAX_INSTRUMENTS = 400
NOTE = (
    "Somiglianza della forma del prezzo (correlazione dei logaritmi di fine mese), a rendimento "
    "totale nella valuta di ciascun titolo. Un percorso simile non e' una causa: conta il "
    "confronto con la base. Se i valori p sono alti (sopra 0,05) gli analoghi non hanno fatto "
    "diversamente dal solito e la somiglianza non dice nulla sul futuro. Le finestre dello "
    "stesso periodo si somigliano tra loro (mercato comune): la prova e' piu' ottimista del "
    "vero. Strumento di ricerca, non consulenza finanziaria."
)


def view(
    repo: Repository,
    wl: Watchlist,
    instrument: str,
    as_of: datetime,
    window: int = an.DEFAULT_WINDOW,
    horizon: int = an.DEFAULT_HORIZON,
    min_corr: float = an.MIN_CORRELATION,
) -> dict[str, Any]:
    item = wl.instrument(instrument)
    if item is None:
        raise LookupError(f"titolo sconosciuto: {instrument}")
    universe: dict[str, list[an.MonthEnd]] = {}
    skipped: list[str] = []
    for it in [item, *[i for i in wl.instruments if i.id != instrument]][:MAX_INSTRUMENTS]:
        try:
            series, _ = load_series(repo, it.id, list(it.sources), as_of, HISTORY_YEARS)
        except ValueError:
            skipped.append(it.id)
            continue
        ends = month_ends(series.levels(ReturnKind.TOTAL))
        if len(ends) >= window + horizon or it.id == instrument:
            universe[it.id] = ends
    out = an.find(instrument, universe, window, horizon, an.DEFAULT_TOP, min_corr)
    return {
        "as_of": as_of.isoformat(),
        **out,
        "titoli_esaminati": len(universe),
        "senza_prezzi": skipped,
        "nota": NOTE,
    }
