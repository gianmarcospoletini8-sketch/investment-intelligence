"""Dati di Robert Shiller (Yale): CAPE dell'S&P 500 dal 1881 (ADR 0041).

Formato: file Excel ``ie_data.xls``, foglio "Data". Una riga di intestazione con "Date"
nella prima colonna; la colonna del CAPE ha "CAPE" nell'intestazione (o nelle due righe
sopra). Le date sono numeri ``AAAA.MM`` con l'ottobre scritto ``AAAA.1``.

Il CAPE di un mese usa il prezzo medio del mese e gli utili reali dei 10 anni prima; il
file viene aggiornato in modo irregolare. ``known_at`` = fine del mese + 35 giorni,
stimato; i mesi non ancora "noti" al download restano fuori fino al download successivo.
L'indirizzo e' configurabile (``IIP_SHILLER_URL``) perche' il file e' gia' stato spostato
in passato.
"""

from __future__ import annotations

from calendar import monthrange
from collections.abc import Sequence
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

from iip.core.periods import Period, PeriodType
from iip.core.provenance import License, Nature, Provenance, SourceTier
from iip.core.units import Unit, UnitKind
from iip.dal.adapters.common import Clock, utcnow
from iip.dal.contracts import Domain, ProviderError, ProviderInfo
from iip.dal.http import SourceClient
from iip.dal.models import Fact, FetchResult

INFO = ProviderInfo(
    source_id="shiller",
    name="Robert J. Shiller, Online Data (Yale University)",
    tier=SourceTier.THIRD_PARTY,
    license=License.PERSONAL,
    domains=frozenset({Domain.MACRO_US}),
    max_requests_per_second=0.2,
    homepage="http://www.econ.yale.edu/~shiller/data.htm",
    notes="CAPE (P/E a 10 anni corretto per l'inflazione) dell'S&P 500, mensile dal 1881.",
)

DEFAULT_URL = "http://www.econ.yale.edu/~shiller/data/ie_data.xls"
SUBJECT = "SHILLER:SP500"
METRIC = "CAPE"
PUBLICATION_LAG = timedelta(days=35)
UNIT = Unit(kind=UnitKind.RATIO, label="Ratio")


def parse_date(x: Any) -> tuple[int, int] | None:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    year = int(v)
    month = round((v - year) * 100)
    if month == 1 and f"{v:.2f}".endswith(".10"):
        month = 10
    if not 1 <= month <= 12 or year < 1800:
        return None
    return year, month


def parse_rows(rows: Sequence[Sequence[Any]], clock: Clock = utcnow) -> FetchResult:
    """Righe del foglio "Data" -> fatti mensili del CAPE."""
    retrieved_at = clock()
    head = next((i for i, r in enumerate(rows) if r and str(r[0]).strip().lower() == "date"), None)
    if head is None:
        raise ProviderError("shiller: intestazione 'Date' non trovata")
    col = None
    for j in range(len(rows[head])):
        label = " ".join(
            str(rows[i][j]) for i in range(max(0, head - 2), head + 1) if j < len(rows[i])
        )
        if "CAPE" in label.upper():
            col = j
            break
    if col is None:
        raise ProviderError("shiller: colonna CAPE non trovata")
    out = FetchResult()
    for r in rows[head + 1 :]:
        ym = parse_date(r[0]) if r else None
        if ym is None or col >= len(r):
            continue
        try:
            value = float(r[col])
        except (TypeError, ValueError):
            out.missing += 1  # i primi dieci anni non hanno il CAPE
            continue
        start = date(ym[0], ym[1], 1)
        end = date(ym[0], ym[1], monthrange(*ym)[1])
        known_at = datetime.combine(end + PUBLICATION_LAG, datetime.min.time(), tzinfo=UTC)
        if known_at > retrieved_at:
            out.missing += 1
            continue
        out.facts.append(
            Fact(
                subject=SUBJECT,
                metric=METRIC,
                value=Decimal(str(round(value, 4))),
                unit=UNIT,
                period=Period(type=PeriodType.MONTH, start=start, end=end),
                provenance=Provenance(
                    source_id=INFO.source_id,
                    source_ref="ie_data.xls, foglio Data",
                    nature=Nature.OBSERVED,
                    known_at=known_at,
                    known_at_is_estimated=True,
                    retrieved_at=retrieved_at,
                ),
            )
        )
    if not out.facts:
        raise ProviderError("shiller: nessun valore del CAPE nel file")
    return out


def parse_xls(content: bytes, clock: Clock = utcnow) -> FetchResult:
    import xlrd  # solo qui: e' l'unico file .xls della piattaforma

    try:
        book = xlrd.open_workbook(file_contents=content)
        sheet = book.sheet_by_name("Data")
    except Exception as exc:  # noqa: BLE001 - formato del file cambiato
        raise ProviderError(f"shiller: file non leggibile ({type(exc).__name__})") from exc
    rows = [sheet.row_values(i) for i in range(sheet.nrows)]
    return parse_rows(rows, clock)


class ShillerAdapter:
    def __init__(
        self, url: str = DEFAULT_URL, client: SourceClient | None = None, clock: Clock = utcnow
    ):
        self._url = url
        self._client = client or SourceClient(INFO.source_id, INFO.max_requests_per_second)
        self._clock = clock

    @property
    def info(self) -> ProviderInfo:
        return INFO

    def cape(self) -> FetchResult:
        resp = self._client.get(self._url)
        return parse_xls(resp.content, self._clock)
