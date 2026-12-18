"""Posizioni corte (short interest) da Yahoo Finance via yfinance (ADR 0134).

Le borse USA e la FINRA pubblicano due volte al mese le azioni vendute allo scoperto per ogni
titolo; Yahoo le riporta con la data di riferimento. Il sito della FINRA non e' raggiungibile
da qui e richiede un formato da verificare: si usa Yahoo, gia' fonte dei prezzi, dichiarandola
non ufficiale (natura ``observed``). Si salvano sotto ``SHORT:<titolo>`` con il giorno di
riferimento della rilevazione come periodo, cosi' lo storico cresce ogni due settimane senza
copie: se il giorno non e' cambiato, il dato e' gia' salvato.

Per i titoli europei Yahoo di solito non ha questi campi (in Europa si pubblicano solo le
posizioni nette sopra lo 0,5% per detentore, presso ogni autorita' nazionale).
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from iip.core.periods import Period, PeriodType
from iip.core.provenance import Nature, Provenance
from iip.core.units import Unit, UnitKind
from iip.dal.adapters.common import Clock, utcnow
from iip.dal.adapters.yahoo import INFO
from iip.dal.contracts import ProviderError
from iip.dal.models import Fact, FetchResult, Quarantined

SUBJECT_PREFIX = "SHORT:"
METRICS = [
    "short:shares",
    "short:shares_prior",
    "short:days_to_cover",
    "short:pct_float",
    "short:pct_outstanding",
]

InfoFn = Callable[[str], dict[str, Any]]


def _yfinance_info(symbol: str) -> dict[str, Any]:
    try:
        import yfinance as yf  # noqa: PLC0415 - dipendenza opzionale
    except ImportError as exc:  # pragma: no cover
        raise ProviderError("yfinance non installato: pip install -e '.[unofficial]'") from exc
    try:
        return dict(yf.Ticker(symbol).get_info() or {})
    except Exception as exc:  # noqa: BLE001 - libreria non ufficiale, errori di ogni tipo
        raise ProviderError(f"yfinance {symbol}: dati non disponibili ({exc})") from None


def _num(v: Any) -> Decimal | None:
    if v is None or isinstance(v, bool):
        return None
    try:
        d = Decimal(str(v))
    except (InvalidOperation, ValueError):
        return None
    return d if d.is_finite() else None


def _day(v: Any) -> date | None:
    """Yahoo da' la data come secondi dall'epoca (UTC)."""
    n = _num(v)
    if n is None or n <= 0:
        return None
    return datetime.fromtimestamp(float(n), tz=UTC).date()


def parse_short(instrument: str, info: dict[str, Any], clock: Clock = utcnow) -> FetchResult:
    now = clock()
    out = FetchResult()
    subject = SUBJECT_PREFIX + instrument
    shares = _num(info.get("sharesShort"))
    day = _day(info.get("dateShortInterest"))
    if shares is None:
        out.missing += 1  # titolo senza dato (di solito europeo): niente da salvare
        return out
    if day is None or shares < 0 or day > now.date():
        out.quarantined.append(
            Quarantined(
                source_id=INFO.source_id,
                entity=f"{subject}:short",
                reason="posizioni corte senza data valida o negative",
                payload={k: str(info.get(k)) for k in ("sharesShort", "dateShortInterest")},
                detected_at=now,
            )
        )
        return out
    period = Period(type=PeriodType.INSTANT, end=day)
    prov = Provenance(
        source_id=INFO.source_id,
        source_ref=f"Yahoo short interest al {day.isoformat()}",
        nature=Nature.OBSERVED,
        known_at=now,
        retrieved_at=now,
    )
    shares_unit = Unit(kind=UnitKind.SHARES, label="azioni")
    ratio = Unit(kind=UnitKind.RATIO, label="frazione")
    days_unit = Unit(kind=UnitKind.OTHER, label="giorni")
    values: list[tuple[str, Decimal | None, Unit]] = [
        ("short:shares", shares, shares_unit),
        ("short:shares_prior", _num(info.get("sharesShortPriorMonth")), shares_unit),
        ("short:days_to_cover", _num(info.get("shortRatio")), days_unit),
        ("short:pct_float", _num(info.get("shortPercentOfFloat")), ratio),
        ("short:pct_outstanding", _num(info.get("sharesPercentSharesOut")), ratio),
    ]  # fmt: skip
    for metric, v, unit in values:
        if v is None or v < 0 or (unit is ratio and v > 5):
            continue  # frazioni oltre 500% = dato sbagliato
        out.facts.append(
            Fact(subject=subject, metric=metric, value=v, unit=unit, period=period, provenance=prov)
        )
    return out


class YahooShortAdapter:
    def __init__(self, fn: InfoFn | None = None, clock: Clock = utcnow):
        self._fn = fn or _yfinance_info
        self._clock = clock

    def short_interest(self, symbol: str, instrument: str) -> FetchResult:
        return parse_short(instrument, self._fn(symbol), self._clock)


def new_only(res: FetchResult, stored_days: set[date]) -> FetchResult:
    """Tiene solo le rilevazioni di un giorno non ancora salvato."""
    res.facts = [f for f in res.facts if f.period.end not in stored_days]
    return res
