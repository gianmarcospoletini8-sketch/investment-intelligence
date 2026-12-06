"""ESMA FIRDS: anagrafica ufficiale degli strumenti ammessi alla negoziazione nell'UE.

- Ricerca dei file pubblicati: indice Solr ``esma_registers_firds_files`` sul sito ESMA.
- File completi giornalieri ``FULINS_<classe>_<AAAAMMGG>_<n>of<m>.zip`` (classe 'E' =
  azioni) e file di variazione ``DLTINS``; ogni zip contiene un XML ISO 20022 (auth.017)
  con un elemento ``RefData`` per strumento e sede di negoziazione.
- Campi usati (nomi ISO 20022): ``FinInstrmGnlAttrbts/Id`` (ISIN), ``FullNm``,
  ``ClssfctnTp`` (CFI), ``NtnlCcy``, ``Issr`` (LEI), ``TradgVnRltdAttrbts/Id`` (MIC),
  ``AdmssnApprvlDtByIssr``, ``ReqForAdmssnDt``, ``FrstTradDt``, ``TermntnDt``.

Il parser ignora gli spazi dei nomi XML (cambiano tra versioni dello schema) e legge in
streaming, perche' i file completi sono grandi. DA VERIFICARE al primo avvio reale: quanta
storia dei file pubblicati ESMA conserva (lo storico dei delisting dipende da questo).
"""

from __future__ import annotations

import io
import zipfile
from collections.abc import Iterator
from datetime import date, datetime
from typing import IO, Any
from xml.etree.ElementTree import Element, iterparse  # noqa: S405 - fonte ufficiale ESMA

from pydantic import BaseModel, ConfigDict

from iip.core.periods import FRANKFURT, next_day_start
from iip.core.provenance import License, Nature, Provenance, SourceTier
from iip.core.units import ISO_4217
from iip.dal.adapters.common import Clock, utcnow
from iip.dal.contracts import Domain, ProviderError, ProviderInfo
from iip.dal.http import SourceClient
from iip.dal.universe import ListingEvent, ListingEventType

INFO = ProviderInfo(
    source_id="esma_firds",
    name="ESMA FIRDS (Financial Instruments Reference Data System)",
    tier=SourceTier.OFFICIAL,
    license=License.REDISTRIBUTABLE,
    domains=frozenset({Domain.REFERENCE_EU}),
    max_requests_per_second=1.0,
    homepage="https://registers.esma.europa.eu/publication/searchRegister?core=esma_registers_firds",
    notes="File completi giornalieri e file di variazione; azioni = classe E.",
)

SOLR = "https://registers.esma.europa.eu/solr/esma_registers_firds_files/select"


class InstrumentRecord(BaseModel):
    """Una riga FIRDS: uno strumento su una sede di negoziazione."""

    model_config = ConfigDict(frozen=True)

    isin: str
    full_name: str | None
    cfi: str | None
    currency: str | None
    issuer_lei: str | None
    mic: str
    admission_date: date | None
    first_trade_date: date | None
    termination_date: date | None

    @property
    def is_share(self) -> bool:
        """Azioni ordinarie e simili: CFI che inizia con 'ES'."""
        return bool(self.cfi and self.cfi.startswith("ES"))


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _child(el: Element, *path: str) -> Element | None:
    cur: Element | None = el
    for name in path:
        if cur is None:
            return None
        cur = next((c for c in cur if _local(c.tag) == name), None)
    return cur


def _text(el: Element, *path: str) -> str | None:
    c = _child(el, *path)
    return c.text.strip() if c is not None and c.text and c.text.strip() else None


def _date(v: str | None) -> date | None:
    return date.fromisoformat(v[:10]) if v else None


def parse_firds_xml(stream: IO[bytes]) -> Iterator[InstrumentRecord]:
    """Legge in streaming i RefData di un file FULINS/DLTINS."""
    for _event, el in iterparse(stream, events=("end",)):  # noqa: S314
        if _local(el.tag) != "RefData":
            continue
        isin = _text(el, "FinInstrmGnlAttrbts", "Id")
        mic = _text(el, "TradgVnRltdAttrbts", "Id")
        if isin and mic:
            ccy = _text(el, "FinInstrmGnlAttrbts", "NtnlCcy")
            yield InstrumentRecord(
                isin=isin,
                full_name=_text(el, "FinInstrmGnlAttrbts", "FullNm"),
                cfi=_text(el, "FinInstrmGnlAttrbts", "ClssfctnTp"),
                currency=ccy if ccy in ISO_4217 else None,
                issuer_lei=_text(el, "Issr"),
                mic=mic,
                admission_date=_date(_text(el, "TradgVnRltdAttrbts", "AdmssnApprvlDtByIssr")),
                first_trade_date=_date(_text(el, "TradgVnRltdAttrbts", "FrstTradDt")),
                termination_date=_date(_text(el, "TradgVnRltdAttrbts", "TermntnDt")),
            )
        el.clear()


def events_from_records(
    records: Iterator[InstrumentRecord] | list[InstrumentRecord],
    published: date,
    file_name: str,
    clock: Clock = utcnow,
    shares_only: bool = True,
) -> list[ListingEvent]:
    """Eventi ufficiali di quotazione e cessazione. Le date di ammissione e cessazione sono
    note solo dalla pubblicazione del file: ``known_at`` = giorno dopo la pubblicazione."""
    retrieved_at = clock()
    prov = Provenance(
        source_id=INFO.source_id,
        source_ref=file_name,
        nature=Nature.OFFICIAL,
        known_at=next_day_start(published, FRANKFURT),
        retrieved_at=retrieved_at,
    )
    events: list[ListingEvent] = []
    for r in records:
        if shares_only and not r.is_share:
            continue
        instrument = f"ISIN:{r.isin}"
        listed = r.first_trade_date or r.admission_date
        if listed is not None:
            events.append(
                ListingEvent(
                    instrument=instrument,
                    venue=r.mic,
                    event_type=ListingEventType.LISTED,
                    event_date=listed,
                    provenance=prov,
                )
            )
        if r.termination_date is not None:
            events.append(
                ListingEvent(
                    instrument=instrument,
                    venue=r.mic,
                    event_type=ListingEventType.DELISTED,
                    event_date=r.termination_date,
                    provenance=prov,
                )
            )
    return events


def records_from_zip(content: bytes) -> Iterator[InstrumentRecord]:
    try:
        zf = zipfile.ZipFile(io.BytesIO(content))
    except zipfile.BadZipFile as exc:
        raise ProviderError(f"esma_firds: archivio non valido ({exc})") from exc
    for name in zf.namelist():
        if name.lower().endswith(".xml"):
            with zf.open(name) as fh:
                yield from parse_firds_xml(fh)


class FirdsAdapter:
    def __init__(self, client: SourceClient | None = None, clock: Clock = utcnow):
        self._client = client or SourceClient(INFO.source_id, INFO.max_requests_per_second)
        self._clock = clock

    @property
    def info(self) -> ProviderInfo:
        return INFO

    def list_files(self, day: date, file_type: str = "FULINS") -> list[dict[str, Any]]:
        d = day.isoformat()
        resp = self._client.get(
            SOLR,
            params={
                "q": "*",
                "fq": f"publication_date:[{d}T00:00:00Z TO {d}T23:59:59Z]",
                "wt": "json",
                "rows": "500",
            },
        )
        try:
            docs = resp.json()["response"]["docs"]
        except (ValueError, KeyError) as exc:
            raise ProviderError(f"esma_firds: indice in formato inatteso ({exc})") from exc
        return [d for d in docs if str(d.get("file_type", "")).startswith(file_type)]

    def equity_listing_events(self, day: date) -> list[ListingEvent]:
        """Eventi dalle azioni (classe E) nei file completi pubblicati in ``day``."""
        events: list[ListingEvent] = []
        for f in self.list_files(day):
            name = str(f.get("file_name", ""))
            if not name.startswith("FULINS_E_"):
                continue
            content = self._client.get(str(f["download_link"])).content
            events += events_from_records(records_from_zip(content), day, name, self._clock)
        return events


def published_from_name(file_name: str) -> date:
    """'FULINS_E_20241207_01of02.zip' -> 2024-12-07."""
    try:
        return datetime.strptime(file_name.split("_")[2], "%Y%m%d").date()  # noqa: DTZ007
    except (IndexError, ValueError) as exc:
        raise ValueError(f"nome file FIRDS inatteso: {file_name!r}") from exc
