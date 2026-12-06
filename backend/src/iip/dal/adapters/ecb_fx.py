"""Tassi di cambio di riferimento BCE (dataset EXR, Data Portal).

API: https://data-api.ecb.europa.eu/service/data/EXR/D.{valuta}.EUR.SP00.A?format=csvdata
Il valore e' quante unita' della valuta quotata vale 1 EUR. La BCE pubblica i tassi di
riferimento intorno alle 16:00 ora di Francoforte: il ``known_at`` usa quell'orario.
"""

from __future__ import annotations

import csv
import io
from datetime import date, datetime, time
from decimal import Decimal, InvalidOperation

from iip.core.periods import FRANKFURT, Period, PeriodType
from iip.core.provenance import License, Nature, Provenance, SourceTier
from iip.core.units import ISO_4217, Unit, UnitKind
from iip.dal.adapters.common import Clock, utcnow
from iip.dal.contracts import Domain, ProviderError, ProviderInfo
from iip.dal.http import SourceClient
from iip.dal.models import Fact, FetchResult, Quarantined

INFO = ProviderInfo(
    source_id="ecb_exr",
    name="BCE, tassi di cambio di riferimento (EXR)",
    tier=SourceTier.OFFICIAL,
    license=License.REDISTRIBUTABLE,
    domains=frozenset({Domain.FX}),
    max_requests_per_second=2.0,
    homepage="https://data.ecb.europa.eu/data/datasets/EXR",
    notes="Un fixing per giorno lavorativo TARGET.",
)

URL = "https://data-api.ecb.europa.eu/service/data/EXR/D.{quote}.EUR.SP00.A"
PUBLICATION_TIME = time(16, 0)


def parse_csv(text: str, quote: str, clock: Clock = utcnow) -> FetchResult:
    retrieved_at = clock()
    if not text.strip():
        return FetchResult()  # nessuna osservazione nel periodo (fine settimana, festivi)
    reader = csv.DictReader(io.StringIO(text))
    missing_cols = {"TIME_PERIOD", "OBS_VALUE"} - set(reader.fieldnames or [])
    if missing_cols:
        raise ProviderError(f"ecb_exr: colonne mancanti {sorted(missing_cols)}")
    unit = Unit(kind=UnitKind.FX_RATE, currency=quote, label=f"{quote} per 1 EUR")
    result = FetchResult()
    for row in reader:
        if row.get("CURRENCY", quote) != quote or row.get("CURRENCY_DENOM", "EUR") != "EUR":
            continue
        if not (row.get("OBS_VALUE") or "").strip():
            result.missing += 1
            continue
        try:
            d = date.fromisoformat(row["TIME_PERIOD"])
            result.facts.append(
                Fact(
                    subject=f"FX:EUR/{quote}",
                    metric="ecb_reference_rate",
                    value=Decimal(row["OBS_VALUE"]),
                    unit=unit,
                    period=Period(type=PeriodType.DAY, start=d, end=d),
                    provenance=Provenance(
                        source_id=INFO.source_id,
                        source_ref=row.get("KEY") or f"EXR.D.{quote}.EUR.SP00.A",
                        nature=Nature.OFFICIAL,
                        known_at=datetime.combine(d, PUBLICATION_TIME, tzinfo=FRANKFURT),
                        retrieved_at=retrieved_at,
                    ),
                )
            )
        except (KeyError, ValueError, InvalidOperation) as exc:
            result.quarantined.append(
                Quarantined(
                    source_id=INFO.source_id,
                    entity=f"FX:EUR/{quote}",
                    reason=f"riga non valida: {exc}",
                    payload=dict(row),
                    detected_at=retrieved_at,
                )
            )
    return result


class EcbFxAdapter:
    def __init__(self, client: SourceClient | None = None, clock: Clock = utcnow):
        self._client = client or SourceClient(INFO.source_id, INFO.max_requests_per_second)
        self._clock = clock

    @property
    def info(self) -> ProviderInfo:
        return INFO

    def rates(self, quote: str, start: date, end: date) -> FetchResult:
        if quote not in ISO_4217 or quote == "EUR":
            raise ValueError(f"valuta quotata non valida: {quote!r}")
        resp = self._client.get(
            URL.format(quote=quote),
            params={
                "format": "csvdata",
                "startPeriod": start.isoformat(),
                "endPeriod": end.isoformat(),
            },
            not_found_ok=True,
        )
        if resp.status_code == 404:
            return FetchResult()  # la BCE risponde 404 quando il periodo non ha dati
        return parse_csv(resp.text, quote, self._clock)
