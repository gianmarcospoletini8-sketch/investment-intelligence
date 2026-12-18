"""Costituenti dell'S&P 500 (ADR 0133): composizione, ingressi e uscite, collegamenti alle
pagine dei titoli che la piattaforma conosce."""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path
from typing import Any

from iip.core.watchlist import Watchlist
from iip.dal.historical_universe import instrument_id, load_membership
from iip.engines import constituents as co

MEMBERSHIP_FILE = "sp500_membri.csv"
SOURCE = (
    "Periodi di appartenenza all'S&P 500 dal file storico della piattaforma (progetto "
    "fja05680/sp500, licenza MIT), aggiornato fino alla data indicata. Non e' l'elenco "
    "ufficiale di S&P Dow Jones Indices; i pesi nell'indice non sono disponibili gratis."
)


def view(
    storico: Path, wl: Watchlist, browse: Watchlist, names: dict[str, str], day: date, years: int
) -> dict[str, Any]:
    ms = load_membership(storico / MEMBERSHIP_FILE)
    if not ms:
        raise ValueError("file dei membri vuoto")
    at = co.as_of_day(ms, day)
    mine = {i.id for i in wl.instruments}
    known = {i.id for i in browse.instruments}
    rows = []
    for r in co.members(ms, at):
        iid = instrument_id(r["ticker"])
        rows.append(
            r
            | {
                "id": iid,
                "nome": names.get(r["ticker"]) or names.get(iid),
                "in_watchlist": iid in mine,
                "pagina": iid in known,
            }
        )
    since = at - timedelta(days=int(365.25 * years))
    return {
        "indice": "S&P 500",
        "al": at.isoformat(),
        "file_aggiornato_al": at.isoformat() if at < day else None,
        "membri": rows,
        "numero": len(rows),
        "cambi": co.changes(ms, since, at),
        "anni_cambi": years,
        "ricambio": co.turnover(ms, at, 10),
        "fonte": SOURCE,
    }
