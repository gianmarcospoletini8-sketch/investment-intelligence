"""Crescita per segmento: lettura dei bilanci SEC e vista per titolo (ADR 0069)."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime, timedelta
from typing import Any

from iip.core.watchlist import WatchedInstrument, Watchlist
from iip.dal.adapters.sec_segments import SecSegmentsAdapter, pick_for_history
from iip.dal.contracts import ProviderError
from iip.db.repository import Repository
from iip.engines.fundamentals import segments as seg

HISTORY_YEARS = 10


def sec_cik_of(item: WatchedInstrument) -> str | None:
    if item.sec_cik:
        return item.sec_cik
    if item.subject and item.subject.startswith("CIK"):
        return item.subject
    return None


def to_read(
    filings: list[dict[str, Any]], done: set[str], today: date, years: int = HISTORY_YEARS
) -> list[dict[str, Any]]:
    """Primo giro: uno ogni tre esercizi negli ultimi ``years`` anni. Poi solo i bilanci
    piu' recenti dell'ultimo gia' letto."""
    if not done:
        return pick_for_history(filings, today - timedelta(days=round(365.25 * years)))
    read = [f for f in filings if f["accession"] in done]
    newest = max((f["filed"] for f in read), default=None)
    return [
        f for f in filings if f["accession"] not in done and (newest is None or f["filed"] > newest)
    ]


def ingest_segments(
    repo: Repository,
    wl: Watchlist,
    adapter: SecSegmentsAdapter,
    now: Callable[[], datetime],
    only: list[str] | None = None,
) -> dict[str, Any]:
    """Legge i bilanci annuali non ancora letti dei titoli USA con CIK."""
    wanted = {x.upper() for x in only} if only else None
    out: dict[str, Any] = {}
    errors = tried = 0
    for item in wl.instruments:
        cik = sec_cik_of(item)
        if not cik or not item.subject or item.riferimento:
            continue
        if wanted is not None and item.id.upper() not in wanted:
            continue
        tried += 1
        try:
            filings = adapter.filings(cik)
            todo = to_read(filings, repo.segment_accessions(item.subject), now().date())
            rep = {"bilanci": 0, "fatti": 0}
            for f in todo:
                saved = repo.add_segments(adapter.read(cik, item.subject, f))
                rep["bilanci"] += saved["bilanci"]
                rep["fatti"] += saved["fatti"]
            out[item.id] = rep
        except ProviderError as exc:
            out[item.id] = {"errore": str(exc)[:200]}
            errors += 1
    if tried and errors == tried:
        raise ProviderError(f"segmenti: nessun bilancio letto ({out})")
    return {"titoli": out, "errori": errors}


def segments_view(
    repo: Repository, wl: Watchlist, instrument: str, as_of: datetime
) -> dict[str, Any]:
    item = wl.instrument(instrument)
    if item is None:
        raise LookupError(f"titolo sconosciuto: {instrument}")
    base: dict[str, Any] = {
        "instrument": instrument,
        "as_of": as_of.isoformat(),
        "nota": (
            "Dai bilanci annuali XBRL depositati alla SEC (10-K, 20-F): ricavi e utile operativo "
            "per segmento come scritti dalla societa'. Il peso e' sul totale dei membri "
            "elencati, che puo' differire dai ricavi consolidati."
        ),
    }
    if not item.subject or not sec_cik_of(item):
        return base | {"assi": [], "motivo": "solo per le societa' che depositano alla SEC"}
    rows = repo.segment_facts(item.subject, as_of)
    if not rows:
        return base | {
            "assi": [],
            "motivo": "nessun dato per segmento salvato (bilanci non letti o senza segmenti)",
        }
    return base | seg.analyse(rows)
