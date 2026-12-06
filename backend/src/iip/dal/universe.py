"""Universo point-in-time: quali titoli erano quotati a una certa data, come si sapeva allora.

Serve contro il survivorship bias: un backtest costruito sui titoli quotati oggi ignora
quelli falliti o delistati nel frattempo. Le fonti gratuite non offrono uno storico completo,
quindi l'universo si ricostruisce da tre tipi di eventi:

1. eventi ufficiali con data: ammissione e cessazione (ESMA FIRDS), comunicazioni di
   delisting alla SEC (moduli 25 e 25-NSE);
2. istantanee periodiche degli elenchi correnti (SEC, FIRDS): un titolo che compare genera
   ``SEEN``, uno che sparisce senza un evento ufficiale genera ``MISSING`` (delisting con
   data stimata, al piu' tardi il giorno dell'istantanea);
3. nessuna ipotesi oltre a queste: prima della prima istantanea l'universo e' noto solo
   tramite gli eventi ufficiali, e la copertura va dichiarata nei backtest.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date, datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict

from iip.core.provenance import Provenance


class ListingEventType(StrEnum):
    LISTED = "listed"  # ammissione o primo giorno di negoziazione (fonte ufficiale)
    SEEN = "seen"  # presente in un'istantanea dell'elenco corrente
    DELISTED = "delisted"  # cessazione o delisting (fonte ufficiale)
    MISSING = "missing"  # sparito da un'istantanea senza evento ufficiale (data stimata)


ACTIVE = {ListingEventType.LISTED, ListingEventType.SEEN}


class ListingEvent(BaseModel):
    model_config = ConfigDict(frozen=True)

    instrument: str  # es. 'ISIN:IT0003132476' o 'CIK0000320193'
    venue: str  # MIC (es. 'XMIL') o nome della borsa per la SEC (es. 'Nasdaq')
    event_type: ListingEventType
    event_date: date
    ticker: str | None = None
    provenance: Provenance


def diff_snapshots(
    previous: set[tuple[str, str]],
    current: set[tuple[str, str]],
    snapshot_date: date,
    provenance: Provenance,
    tickers: dict[tuple[str, str], str] | None = None,
) -> list[ListingEvent]:
    """Eventi derivati dal confronto tra due istantanee consecutive dello stesso elenco."""
    tickers = tickers or {}
    events = [
        ListingEvent(
            instrument=i,
            venue=v,
            event_type=ListingEventType.SEEN,
            event_date=snapshot_date,
            ticker=tickers.get((i, v)),
            provenance=provenance,
        )
        for i, v in sorted(current - previous)
    ]
    missing_prov = provenance.model_copy(update={"known_at_is_estimated": True})
    events += [
        ListingEvent(
            instrument=i,
            venue=v,
            event_type=ListingEventType.MISSING,
            event_date=snapshot_date,
            provenance=missing_prov,
        )
        for i, v in sorted(previous - current)
    ]
    return events


def universe_as_of(events: Iterable[ListingEvent], t: datetime) -> set[tuple[str, str]]:
    """Coppie (strumento, borsa) attive alla data ``t`` secondo cio' che era noto a ``t``.

    Si considerano solo eventi con ``known_at <= t`` e ``event_date <= t``; per ogni coppia
    vale l'ultimo evento in ordine di data (a parita' di data, prevale la fonte ufficiale
    sulla deduzione da istantanea).
    """
    if t.tzinfo is None:
        raise ValueError("t deve avere un fuso orario")
    rank = {
        ListingEventType.SEEN: 0,
        ListingEventType.MISSING: 1,
        ListingEventType.LISTED: 2,
        ListingEventType.DELISTED: 3,
    }
    usable = [e for e in events if e.provenance.known_at <= t and e.event_date <= t.date()]
    usable.sort(key=lambda e: (e.event_date, rank[e.event_type], e.provenance.known_at))
    state: dict[tuple[str, str], bool] = {}
    for e in usable:
        state[(e.instrument, e.venue)] = e.event_type in ACTIVE
    return {k for k, active in state.items() if active}
