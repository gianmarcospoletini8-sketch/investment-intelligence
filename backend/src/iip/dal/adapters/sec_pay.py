"""SEC EDGAR: tabella "Pay versus Performance" delle deleghe di voto DEF 14A (ADR 0074).

Dal 2023 la SEC chiede (Item 402(v)) una tabella con i compensi del capo azienda (PEO) e
degli altri dirigenti, totali e "effettivamente pagati", accanto al rendimento totale per
l'azionista, a quello dei concorrenti e all'utile netto, etichettata in XBRL con la
tassonomia ``ecd``. Si leggono solo i fatti senza dimensioni (un solo PEO nell'anno).
"""

from __future__ import annotations

import xml.etree.ElementTree as ET  # noqa: S405 - documenti ufficiali SEC
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from iip.core.provenance import License, Nature, Provenance, SourceTier
from iip.dal.adapters.common import Clock, utcnow
from iip.dal.adapters.sec_edgar import normalize_cik
from iip.dal.adapters.sec_segments import (
    FILE_URL,
    INDEX_URL,
    SUBMISSIONS_URL,
    XBRLI,
    annual_filings,
    instance_name,
    known_at,
)
from iip.dal.contracts import Domain, ProviderError, ProviderInfo
from iip.dal.http import SourceClient

INFO = ProviderInfo(
    source_id="sec_pay",
    name="SEC EDGAR, compensi contro risultati (DEF 14A)",
    tier=SourceTier.OFFICIAL,
    license=License.REDISTRIBUTABLE,
    domains=frozenset({Domain.FUNDAMENTALS_US}),
    max_requests_per_second=5.0,
    homepage="https://www.sec.gov/search-filings/edgar-application-programming-interfaces",
    notes="Richiede uno User-Agent con nome e contatto. Dati pubblici.",
)

FORMS = ("DEF 14A",)
FIRST_YEAR = 2023  # la tabella esiste dalle deleghe del 2023
CONCEPTS = {
    "PeoTotalCompAmt": "peo_totale",
    "PeoActuallyPaidCompAmt": "peo_pagato",
    "NonPeoNeoAvgTotalCompAmt": "altri_totale",
    "NonPeoNeoAvgCompActuallyPaidAmt": "altri_pagato",
    "TotalShareholderRtnAmt": "tsr",
    "PeerGroupTotalShareholderRtnAmt": "tsr_concorrenti",
    "CoSelectedMeasureAmt": "misura_scelta",
    "NetIncomeLoss": "utile_netto",
}


class PayFact(BaseModel):
    model_config = ConfigDict(frozen=True)

    subject: str
    accession: str
    concept: str  # chiave italiana di CONCEPTS
    period_end: date
    value: Decimal
    provenance: Provenance


class PayResult(BaseModel):
    facts: list[PayFact] = Field(default_factory=list)
    note: str = ""


def parse_pay(
    xml: bytes, subject: str, accession: str, when: datetime, estimated: bool, retrieved: datetime
) -> PayResult:
    try:
        root = ET.fromstring(xml)  # noqa: S314 - file ufficiale SEC
    except ET.ParseError as exc:
        raise ProviderError(f"sec_pay: XBRL non leggibile ({exc})") from exc
    ends: dict[str, date] = {}
    for ctx in root.iter(f"{XBRLI}context"):
        if (
            ctx.find(f".//{XBRLI}segment") is not None
            or ctx.find(f".//{XBRLI}scenario") is not None
        ):
            continue
        end = ctx.find(f".//{XBRLI}endDate")
        if end is None or not end.text:
            continue
        try:
            ends[ctx.get("id", "")] = date.fromisoformat(end.text.strip())
        except ValueError:
            continue
    prov = Provenance(
        source_id=INFO.source_id,
        source_ref=f"DEF 14A {accession}",
        nature=Nature.OFFICIAL,
        known_at=when,
        known_at_is_estimated=estimated,
        retrieved_at=retrieved,
    )
    out = PayResult()
    seen: set[tuple[str, date]] = set()
    for el in root:
        tag = el.tag
        ns = tag[1:].split("}", 1)[0] if tag.startswith("{") else ""
        name = tag.rsplit("}", 1)[-1]
        key = CONCEPTS.get(name)
        if key is None or not (
            "/ecd/" in ns or ("fasb.org/us-gaap" in ns and name == "NetIncomeLoss")
        ):
            continue
        day = ends.get(el.get("contextRef", ""))
        if day is None or (key, day) in seen:
            continue
        try:
            value = Decimal((el.text or "").strip())
        except InvalidOperation:
            continue
        seen.add((key, day))
        out.facts.append(PayFact(subject=subject, accession=accession, concept=key,
                                 period_end=day, value=value, provenance=prov))  # fmt: skip
    if not out.facts:
        out.note = "tabella Pay versus Performance non trovata"
    return out


class SecPayAdapter:
    def __init__(self, user_agent: str, client: SourceClient | None = None, clock: Clock = utcnow):
        if "@" not in user_agent:
            raise ValueError("lo User-Agent SEC deve contenere un contatto email")
        self._client = client or SourceClient(
            INFO.source_id, INFO.max_requests_per_second, headers={"User-Agent": user_agent}
        )
        self._clock = clock

    def _json(self, url: str) -> dict[str, Any]:
        try:
            payload = self._client.get(url).json()
        except ValueError as exc:
            raise ProviderError(f"sec_pay: risposta non JSON ({exc})") from exc
        if not isinstance(payload, dict):
            raise ProviderError("sec_pay: formato inatteso")
        return payload

    def filings(self, cik: str) -> list[dict[str, Any]]:
        payload = self._json(SUBMISSIONS_URL.format(cik=normalize_cik(cik)))
        return [f for f in annual_filings(payload, FORMS) if f["filed"].year >= FIRST_YEAR]

    def read(self, cik: str, subject: str, filing: dict[str, Any]) -> PayResult:
        number = normalize_cik(cik)
        folder = filing["accession"].replace("-", "")
        when, estimated = known_at(filing)
        name = instance_name(self._json(INDEX_URL.format(cik=number, folder=folder)))
        if name is None:
            return PayResult(note="nessun file XBRL nella delega")
        body = self._client.get(FILE_URL.format(cik=number, folder=folder, name=name)).content
        return parse_pay(body, subject, filing["accession"], when, estimated, self._clock())
