"""In quale seduta di borsa il prezzo puo' reagire a una notizia (ADR 0035).

- prima dell'apertura (o in un giorno senza seduta): la prossima seduta, dall'apertura;
- a borsa aperta: la seduta stessa (reazione solo in parte nella chiusura di quel giorno);
- dopo la chiusura: la seduta successiva.

Gli orari sono quelli regolari della borsa principale per valuta (USD: New York 9:30-16:00;
EUR: Francoforte/Parigi/Milano 9:00-17:30, ora di Francoforte). Le sedute sono le date con un
prezzo salvato: festivi e chiusure straordinarie vengono da li', senza calendari a parte.
"""

from __future__ import annotations

from bisect import bisect_left
from dataclasses import dataclass
from datetime import date, datetime, time
from enum import StrEnum
from zoneinfo import ZoneInfo

from iip.core.periods import FRANKFURT, NEW_YORK


class Timing(StrEnum):
    BEFORE_OPEN = "prima_apertura"
    DURING = "a_borsa_aperta"
    AFTER_CLOSE = "dopo_chiusura"
    NO_SESSION = "giorno_senza_seduta"


@dataclass(frozen=True)
class Exchange:
    tz: ZoneInfo
    open: time
    close: time
    label: str


US = Exchange(NEW_YORK, time(9, 30), time(16, 0), "New York 9:30-16:00")
EU = Exchange(FRANKFURT, time(9, 0), time(17, 30), "Europa 9:00-17:30 (ora di Francoforte)")


def exchange_for(currency: str) -> Exchange:
    return US if currency == "USD" else EU


@dataclass(frozen=True)
class Reaction:
    session: date | None  # None = nessuna seduta salvata dopo la notizia (ancora da venire)
    timing: Timing


def reaction_session(published_at: datetime, sessions: list[date], ex: Exchange) -> Reaction:
    """``sessions`` ordinate in modo crescente."""
    if published_at.tzinfo is None:
        raise ValueError("published_at deve avere un fuso orario")
    local = published_at.astimezone(ex.tz)
    day, t = local.date(), local.time()
    i = bisect_left(sessions, day)
    is_session = i < len(sessions) and sessions[i] == day
    if not is_session:
        timing = Timing.NO_SESSION
    elif t < ex.open:
        timing = Timing.BEFORE_OPEN
    elif t < ex.close:
        timing = Timing.DURING
    else:
        timing = Timing.AFTER_CLOSE
        i += 1
    return Reaction(sessions[i] if i < len(sessions) else None, timing)
