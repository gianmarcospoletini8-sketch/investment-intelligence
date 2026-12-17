"""Prezzi al consumo armonizzati (HICP) dell'Italia per capitolo di spesa, BCE (ADR 0079).

API: https://data-api.ecb.europa.eu/service/data/HICP/M.IT.N.{voci}.4D0.INX?format=csvdata
Dal 4 febbraio 2026 la BCE pubblica il dataset HICP (classificazione ECOICOP 2, 13
capitoli, base 2025=100) al posto del vecchio ICP. Un indice mensile per capitolo; 000000
e' l'indice generale. Eurostat pubblica il dato definitivo verso meta' del mese dopo: il
``known_at`` e' stimato al giorno 20 del mese successivo (o al momento del download, se prima).
"""

from __future__ import annotations

import calendar
import csv
import io
from datetime import date, datetime, time
from decimal import Decimal, InvalidOperation

from iip.core.periods import FRANKFURT, Period, PeriodType
from iip.core.provenance import License, Nature, Provenance, SourceTier
from iip.core.units import Unit, UnitKind
from iip.dal.adapters.common import Clock, utcnow
from iip.dal.contracts import Domain, ProviderError, ProviderInfo
from iip.dal.http import SourceClient
from iip.dal.models import Fact, FetchResult, Quarantined

INFO = ProviderInfo(
    source_id="ecb_hicp",
    name="BCE, prezzi al consumo armonizzati per capitolo (HICP)",
    tier=SourceTier.OFFICIAL,
    license=License.REDISTRIBUTABLE,
    domains=frozenset({Domain.MACRO_EU}),
    max_requests_per_second=2.0,
    homepage="https://data.ecb.europa.eu/data/datasets/HICP",
    notes="Indici mensili, base 2025=100, dati Eurostat/ISTAT.",
)

URL = "https://data-api.ecb.europa.eu/service/data/HICP/M.{country}.N.{items}.4D0.INX"
SUBJECT = "HICP:{country}"
TOTAL = "000000"
DIVISIONS = {
    "010000": "Alimentari e bevande analcoliche",
    "020000": "Alcolici e tabacchi",
    "030000": "Abbigliamento e calzature",
    "040000": "Casa, acqua, elettricita', gas",
    "050000": "Mobili e manutenzione della casa",
    "060000": "Salute",
    "070000": "Trasporti",
    "080000": "Informazione e comunicazione",
    "090000": "Tempo libero, sport e cultura",
    "100000": "Istruzione",
    "110000": "Ristoranti e alloggi",
    "120000": "Assicurazioni e servizi finanziari",
    "130000": "Cura della persona e altro",
}
PUBLICATION_DAY = 20


def known_at(year: int, month: int) -> datetime:
    y, m = (year + 1, 1) if month == 12 else (year, month + 1)
    return datetime.combine(date(y, m, PUBLICATION_DAY), time(11, 0), tzinfo=FRANKFURT)


def parse_csv(text: str, country: str, clock: Clock = utcnow) -> FetchResult:
    retrieved_at = clock()
    if not text.strip():
        return FetchResult()
    reader = csv.DictReader(io.StringIO(text))
    missing_cols = {"TIME_PERIOD", "OBS_VALUE"} - set(reader.fieldnames or [])
    if missing_cols:
        raise ProviderError(f"ecb_hicp: colonne mancanti {sorted(missing_cols)}")
    unit = Unit(kind=UnitKind.INDEX, label="indice, 2025=100")
    subject = SUBJECT.format(country=country)
    result = FetchResult()
    for row in reader:
        item = (row.get("ICP_ITEM") or row.get("HICP_ITEM") or "").strip()
        if not item and row.get("KEY"):
            parts = row["KEY"].split(".")
            item = parts[4] if len(parts) > 4 else ""
        if not (row.get("OBS_VALUE") or "").strip():
            result.missing += 1
            continue
        try:
            y, m = (int(x) for x in row["TIME_PERIOD"].split("-")[:2])
            start = date(y, m, 1)
            end = date(y, m, calendar.monthrange(y, m)[1])
            if not item:
                raise ValueError("voce mancante")
            result.facts.append(
                Fact(
                    subject=subject,
                    metric=item,
                    value=Decimal(row["OBS_VALUE"]),
                    unit=unit,
                    period=Period(type=PeriodType.MONTH, start=start, end=end),
                    provenance=Provenance(
                        source_id=INFO.source_id,
                        source_ref=row.get("KEY") or f"HICP.M.{country}.N.{item}.4D0.INX",
                        nature=Nature.OFFICIAL,
                        known_at=min(known_at(y, m), retrieved_at),
                        known_at_is_estimated=True,
                        retrieved_at=retrieved_at,
                    ),
                )
            )
        except (KeyError, ValueError, InvalidOperation) as exc:
            result.quarantined.append(
                Quarantined(
                    source_id=INFO.source_id,
                    entity=subject,
                    reason=f"riga non valida: {exc}",
                    payload=dict(row),
                    detected_at=retrieved_at,
                )
            )
    return result


class EcbHicpAdapter:
    def __init__(self, client: SourceClient | None = None, clock: Clock = utcnow):
        self._client = client or SourceClient(INFO.source_id, INFO.max_requests_per_second)
        self._clock = clock

    @property
    def info(self) -> ProviderInfo:
        return INFO

    def indices(self, start: date, country: str = "IT") -> FetchResult:
        items = "+".join([TOTAL, *DIVISIONS])
        resp = self._client.get(
            URL.format(country=country, items=items),
            params={"format": "csvdata", "startPeriod": f"{start.year}-{start.month:02d}"},
            not_found_ok=True,
        )
        if resp.status_code == 404:
            return FetchResult()
        return parse_csv(resp.text, country, self._clock)
