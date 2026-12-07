"""Kenneth R. French Data Library: rendimenti mensili dei fattori Fama-French e momentum.

Formato: archivi ZIP con un CSV ciascuno. Il CSV ha qualche riga di intestazione testuale,
una riga con i nomi delle colonne (prima colonna vuota), le righe mensili ``AAAAMM``, una
riga vuota e poi la sezione annuale (ignorata). Valori in punti percentuali; -99.99 o
-999 = mancante. I fattori europei sono espressi in dollari USA.

Data di pubblicazione: la libreria non la indica; e' aggiornata circa una volta al mese con
uno-due mesi di ritardo. ``known_at`` = fine del mese + 60 giorni, stimato; i mesi per cui
questa data non e' ancora passata al download vengono tenuti fuori fino al download
successivo (prudenza, e nessuna nuova versione a ogni esecuzione).
La libreria viene rivista nel tempo (metodologia, dati CRSP): le revisioni sono conservate
come nuove versioni, non sovrascritte.
"""

from __future__ import annotations

import csv
import io
import re
import zipfile
from calendar import monthrange
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal, InvalidOperation

from iip.core.periods import Period, PeriodType
from iip.core.provenance import License, Nature, Provenance, SourceTier
from iip.core.units import Unit, UnitKind
from iip.dal.adapters.common import Clock, utcnow
from iip.dal.contracts import Domain, ProviderError, ProviderInfo
from iip.dal.http import SourceClient
from iip.dal.models import Fact, FetchResult, Quarantined

INFO = ProviderInfo(
    source_id="french",
    name="Kenneth R. French Data Library (Tuck School of Business)",
    tier=SourceTier.THIRD_PARTY,
    license=License.PERSONAL,
    domains=frozenset({Domain.MACRO_US, Domain.MACRO_EU}),
    max_requests_per_second=0.5,
    homepage="https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/data_library.html",
    notes="Dati accademici gratuiti; citare la fonte. Fattori europei in USD.",
)

BASE = "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/"
# regione -> archivi (5 fattori + tasso privo di rischio, momentum)
DATASETS: dict[str, tuple[str, ...]] = {
    "US": ("F-F_Research_Data_5_Factors_2x3_CSV.zip", "F-F_Momentum_Factor_CSV.zip"),
    "Europe": ("Europe_5_Factors_CSV.zip", "Europe_Mom_Factor_CSV.zip"),
}
ALIASES = {"WML": "Mom", "UMD": "Mom", "MOM": "Mom", "Mom": "Mom"}
PUBLICATION_LAG = timedelta(days=60)
_MONTH = re.compile(r"^\d{6}$")
UNIT = Unit(kind=UnitKind.PERCENT, label="Percent")


def subject_for(region: str) -> str:
    return f"FF:{region}"


def _month_end(yyyymm: str) -> tuple[date, date]:
    y, m = int(yyyymm[:4]), int(yyyymm[4:])
    return date(y, m, 1), date(y, m, monthrange(y, m)[1])


def parse_csv(text: str, region: str, filename: str, clock: Clock = utcnow) -> FetchResult:
    retrieved_at = clock()
    result = FetchResult()
    header: list[str] | None = None
    for row in csv.reader(io.StringIO(text)):
        cells = [c.strip() for c in row]
        if not any(cells):
            if header is not None and result.facts:
                break  # fine della sezione mensile
            continue
        if header is None:
            if cells[0] == "" and len(cells) > 1:
                header = [ALIASES.get(c, c) for c in cells]
            continue
        if not _MONTH.match(cells[0]):
            if result.facts:
                break  # inizia la sezione annuale o un'altra tabella
            continue
        start, end = _month_end(cells[0])
        known_at = datetime.combine(end + PUBLICATION_LAG, datetime.min.time(), tzinfo=UTC)
        if known_at > retrieved_at:
            result.missing += len(header) - 1
            continue
        for name, raw in zip(header[1:], cells[1:], strict=False):
            try:
                value = Decimal(raw)
            except InvalidOperation:
                result.quarantined.append(
                    Quarantined(
                        source_id=INFO.source_id,
                        entity=f"{subject_for(region)}:{name}",
                        reason=f"valore non numerico {raw!r}",
                        payload={"month": cells[0], "file": filename},
                        detected_at=retrieved_at,
                    )
                )
                continue
            if value <= Decimal("-99.99"):
                result.missing += 1
                continue
            result.facts.append(
                Fact(
                    subject=subject_for(region),
                    metric=name,
                    value=value,
                    unit=UNIT,
                    period=Period(type=PeriodType.MONTH, start=start, end=end),
                    provenance=Provenance(
                        source_id=INFO.source_id,
                        source_ref=filename,
                        nature=Nature.OBSERVED,
                        known_at=known_at,
                        known_at_is_estimated=True,
                        retrieved_at=retrieved_at,
                    ),
                )
            )
    if header is None or not result.facts:
        raise ProviderError(f"french: formato inatteso in {filename}")
    return result


def parse_zip(content: bytes, region: str, filename: str, clock: Clock = utcnow) -> FetchResult:
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as zf:
            names = [n for n in zf.namelist() if n.lower().endswith(".csv")]
            if not names:
                raise ProviderError(f"french: nessun CSV in {filename}")
            text = zf.read(names[0]).decode("latin-1")
    except zipfile.BadZipFile as exc:
        raise ProviderError(f"french: archivio non valido {filename}") from exc
    return parse_csv(text, region, filename, clock)


class FrenchAdapter:
    def __init__(self, client: SourceClient | None = None, clock: Clock = utcnow):
        self._client = client or SourceClient(INFO.source_id, INFO.max_requests_per_second)
        self._clock = clock

    @property
    def info(self) -> ProviderInfo:
        return INFO

    def factors(self, region: str) -> FetchResult:
        if region not in DATASETS:
            raise ValueError(f"regione non gestita: {region!r}")
        out = FetchResult()
        for filename in DATASETS[region]:
            resp = self._client.get(BASE + filename)
            out.extend(parse_zip(resp.content, region, filename, self._clock))
        return out
