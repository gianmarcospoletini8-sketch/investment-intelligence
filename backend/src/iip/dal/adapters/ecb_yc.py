"""Curva dei rendimenti BCE dei titoli di Stato dell'area euro con rating AAA (dataset YC).

Serie: YC/B.U2.EUR.4F.G_N_A.SV_C_YM.SR_{scadenza}, tasso spot del modello di Svensson,
in percentuale e con capitalizzazione continua (vedi la pagina del dataset). Serve come
tasso privo di rischio in euro: i titoli AAA sono la scelta usuale per l'area euro.

La BCE pubblica la curva nel giorno lavorativo successivo: ``known_at`` e' fissato
prudenzialmente a mezzogiorno di Francoforte del giorno dopo (stimato, non dichiarato
dalla fonte), cosi' un calcolo alla chiusura del giorno ``d`` non usa la curva di ``d``.
"""

from __future__ import annotations

import csv
import io
import re
from datetime import date, datetime, time, timedelta
from decimal import Decimal, InvalidOperation

from iip.core.periods import FRANKFURT, Period, PeriodType
from iip.core.provenance import License, Nature, Provenance, SourceTier
from iip.core.units import Unit, UnitKind
from iip.dal.adapters.common import Clock, utcnow
from iip.dal.contracts import Domain, ProviderError, ProviderInfo
from iip.dal.http import SourceClient
from iip.dal.models import Fact, FetchResult, Quarantined

INFO = ProviderInfo(
    source_id="ecb_yc",
    name="BCE, curva dei rendimenti area euro AAA (YC)",
    tier=SourceTier.OFFICIAL,
    license=License.REDISTRIBUTABLE,
    domains=frozenset({Domain.MACRO_EU}),
    max_requests_per_second=2.0,
    homepage="https://data.ecb.europa.eu/data/datasets/YC",
    notes="Tassi spot con capitalizzazione continua, in percentuale.",
)

URL = "https://data-api.ecb.europa.eu/service/data/YC/B.U2.EUR.4F.G_N_A.SV_C_YM.SR_{maturity}"
SUBJECT = "ECB:YC_AAA"
_MATURITY = re.compile(r"^(\d{1,2})([YM])$")
PUBLICATION_DELAY = timedelta(days=1)
PUBLICATION_TIME = time(12, 0)


def metric_for(maturity: str) -> str:
    if not _MATURITY.match(maturity):
        raise ValueError(f"scadenza non valida: {maturity!r} (es. '10Y', '3M')")
    return f"spot_{maturity}"


def parse_csv(text: str, maturity: str, clock: Clock = utcnow) -> FetchResult:
    retrieved_at = clock()
    if not text.strip():
        return FetchResult()  # nessuna osservazione nel periodo (fine settimana, festivi)
    metric = metric_for(maturity)
    reader = csv.DictReader(io.StringIO(text))
    missing_cols = {"TIME_PERIOD", "OBS_VALUE"} - set(reader.fieldnames or [])
    if missing_cols:
        raise ProviderError(f"ecb_yc: colonne mancanti {sorted(missing_cols)}")
    unit = Unit(kind=UnitKind.PERCENT, label="percent, continuous compounding")
    result = FetchResult()
    for row in reader:
        key = row.get("KEY") or ""
        if key and not key.endswith(f"SR_{maturity}"):
            continue
        if not (row.get("OBS_VALUE") or "").strip():
            result.missing += 1
            continue
        try:
            d = date.fromisoformat(row["TIME_PERIOD"])
            known_at = datetime.combine(d + PUBLICATION_DELAY, PUBLICATION_TIME, tzinfo=FRANKFURT)
            if known_at > retrieved_at:
                raise ValueError("curva non ancora pubblicata secondo la regola prudenziale")
            result.facts.append(
                Fact(
                    subject=SUBJECT,
                    metric=metric,
                    value=Decimal(row["OBS_VALUE"]),
                    unit=unit,
                    period=Period(type=PeriodType.DAY, start=d, end=d),
                    provenance=Provenance(
                        source_id=INFO.source_id,
                        source_ref=key or f"YC.B.U2.EUR.4F.G_N_A.SV_C_YM.SR_{maturity}",
                        nature=Nature.OFFICIAL,
                        known_at=known_at,
                        known_at_is_estimated=True,
                        retrieved_at=retrieved_at,
                    ),
                )
            )
        except (KeyError, ValueError, InvalidOperation) as exc:
            result.quarantined.append(
                Quarantined(
                    source_id=INFO.source_id,
                    entity=f"{SUBJECT}:{metric}",
                    reason=f"riga non valida: {exc}",
                    payload=dict(row),
                    detected_at=retrieved_at,
                )
            )
    return result


class EcbYieldCurveAdapter:
    def __init__(self, client: SourceClient | None = None, clock: Clock = utcnow):
        self._client = client or SourceClient(INFO.source_id, INFO.max_requests_per_second)
        self._clock = clock

    @property
    def info(self) -> ProviderInfo:
        return INFO

    def spot_rates(self, maturity: str, start: date, end: date) -> FetchResult:
        metric_for(maturity)
        resp = self._client.get(
            URL.format(maturity=maturity),
            params={
                "format": "csvdata",
                "startPeriod": start.isoformat(),
                "endPeriod": end.isoformat(),
            },
            not_found_ok=True,
        )
        if resp.status_code == 404:
            return FetchResult()  # la BCE risponde 404 quando il periodo non ha dati
        return parse_csv(resp.text, maturity, self._clock)
