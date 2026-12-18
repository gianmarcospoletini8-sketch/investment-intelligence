"""Posizioni corte di un titolo (ADR 0134)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from iip.core.watchlist import Watchlist
from iip.dal.adapters import yahoo_short as ys
from iip.db.repository import Repository
from iip.engines import short_interest as si

NOTE = (
    "Azioni vendute allo scoperto, rilevate dalle borse USA due volte al mese e riportate da "
    "Yahoo (fonte non ufficiale). Molte posizioni corte = molti investitori scommettono sul "
    "ribasso: puo' segnalare problemi, ma se il prezzo sale chi e' corto deve ricomprare e "
    "spinge in alto (short squeeze). Per i titoli europei il dato di solito non c'e'. "
    "Non e' un consiglio di investimento."
)
KEYS = {
    "short:shares": "shares",
    "short:shares_prior": "shares_prior",
    "short:days_to_cover": "days",
    "short:pct_float": "pct_float",
    "short:pct_outstanding": "pct_outstanding",
}


def view(repo: Repository, wl: Watchlist, instrument: str, as_of: datetime) -> dict[str, Any]:
    if wl.instrument(instrument) is None:
        raise LookupError(f"titolo sconosciuto: {instrument}")
    facts = repo.subject_facts_as_of(ys.SUBJECT_PREFIX + instrument, ys.METRICS, as_of)
    by_day: dict[Any, dict[str, Any]] = {}
    for f in facts:
        row = by_day.setdefault(f.period.end, {"data": f.period.end.isoformat()})
        row[KEYS[f.metric]] = float(f.value)
    history = [by_day[d] for d in sorted(by_day) if "shares" in by_day[d]]
    out = si.summarize(history)
    last_day = max(by_day) if by_day else None
    return {
        "instrument": instrument,
        "as_of": as_of.isoformat(),
        **out,
        "storico": history[-24:],
        "vecchio": si.stale(last_day, as_of.date()),
        "nota": NOTE,
        "versione_modello": si.MODEL_VERSION,
    }
