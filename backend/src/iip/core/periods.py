"""Periodi di riferimento dei dati."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from enum import StrEnum
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, model_validator


class PeriodType(StrEnum):
    INSTANT = "instant"  # valore a una data (es. totale attivo al 31/12)
    DAY = "day"
    WEEK = "week"
    MONTH = "month"
    QUARTER = "quarter"
    HALF_YEAR = "half_year"
    YEAR = "year"
    OTHER = "other"  # durata non standard (es. bilancio di 53 settimane parziale)


class Period(BaseModel):
    model_config = ConfigDict(frozen=True)

    type: PeriodType
    start: date | None = None
    end: date

    @model_validator(mode="after")
    def _check(self) -> Period:
        if self.type is PeriodType.INSTANT and self.start is not None:
            raise ValueError("un periodo istantaneo non ha data di inizio")
        if self.type is not PeriodType.INSTANT and self.start is None:
            raise ValueError("un periodo con durata richiede la data di inizio")
        if self.start is not None and self.start > self.end:
            raise ValueError("start successivo a end")
        return self


def classify_duration(start: date | None, end: date) -> PeriodType:
    """Classifica un intervallo in base alla durata in giorni (estremi inclusi)."""
    if start is None:
        return PeriodType.INSTANT
    days = (end - start).days + 1
    if days == 1:
        return PeriodType.DAY
    if 6 <= days <= 8:
        return PeriodType.WEEK
    if 28 <= days <= 31:
        return PeriodType.MONTH
    if 84 <= days <= 98:
        return PeriodType.QUARTER
    if 175 <= days <= 190:
        return PeriodType.HALF_YEAR
    if 350 <= days <= 380:
        return PeriodType.YEAR
    return PeriodType.OTHER


def add_months(d: date, months: int) -> date:
    """Somma mesi a una data che cade il primo del mese."""
    if d.day != 1:
        raise ValueError("add_months si usa solo con date al primo del mese")
    total = d.month - 1 + months
    return date(d.year + total // 12, total % 12 + 1, 1)


def period_from_start(start: date, frequency: str) -> Period:
    """Periodo a partire dalla data di inizio e dalla frequenza FRED (D, W, M, Q, SA, A)."""
    freq = frequency.upper()
    if freq == "D":
        return Period(type=PeriodType.DAY, start=start, end=start)
    if freq.startswith("W"):
        return Period(type=PeriodType.WEEK, start=start, end=start + timedelta(days=6))
    months = {"M": 1, "Q": 3, "SA": 6, "A": 12}.get(freq)
    if months is None:
        raise ValueError(f"frequenza non gestita: {frequency!r}")
    ptype = {1: PeriodType.MONTH, 3: PeriodType.QUARTER, 6: PeriodType.HALF_YEAR}.get(
        months, PeriodType.YEAR
    )
    return Period(type=ptype, start=start, end=add_months(start, months) - timedelta(days=1))


NEW_YORK = ZoneInfo("America/New_York")
FRANKFURT = ZoneInfo("Europe/Berlin")


def next_day_start(d: date, tz: ZoneInfo) -> datetime:
    """Regola prudenziale: un dato pubblicato nel giorno ``d`` si considera utilizzabile
    solo dall'inizio del giorno successivo nel fuso della fonte. Cosi' un segnale calcolato
    alla chiusura di ``d`` non puo' usare un deposito arrivato dopo la chiusura."""
    return datetime.combine(d + timedelta(days=1), time(0, 0), tzinfo=tz)
