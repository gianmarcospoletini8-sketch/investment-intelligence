"""SEC EDGAR: sezione "Risk Factors" (Item 1A) dei 10-K, divisa in paragrafi (ADR 0072).

Il documento principale del 10-K e' HTML: lo si riduce a testo con la libreria standard e si
prende il tratto tra "Item 1A" e "Item 1B" (o "Item 2") piu' lungo, per saltare l'indice.
Paragrafi di almeno 25 parole; i titoletti in grassetto si perdono, il testo resta.
"""

from __future__ import annotations

import re
from datetime import date
from html.parser import HTMLParser
from typing import Any

from pydantic import BaseModel, ConfigDict

from iip.core.provenance import License, Nature, Provenance, SourceTier
from iip.dal.adapters.common import Clock, utcnow
from iip.dal.adapters.sec_edgar import normalize_cik
from iip.dal.adapters.sec_segments import SUBMISSIONS_URL, annual_filings, known_at
from iip.dal.contracts import Domain, ProviderError, ProviderInfo
from iip.dal.http import SourceClient

INFO = ProviderInfo(
    source_id="sec_risks",
    name="SEC EDGAR, fattori di rischio dei 10-K",
    tier=SourceTier.OFFICIAL,
    license=License.REDISTRIBUTABLE,
    domains=frozenset({Domain.FUNDAMENTALS_US}),
    max_requests_per_second=5.0,
    homepage="https://www.sec.gov/search-filings/edgar-application-programming-interfaces",
    notes="Richiede uno User-Agent con nome e contatto. Dati pubblici.",
)

DOC_URL = "https://www.sec.gov/Archives/edgar/data/{cik}/{folder}/{name}"
MIN_WORDS = 25
MAX_PARAGRAPHS = 400
BLOCKS = {"p", "div", "br", "tr", "li", "h1", "h2", "h3", "h4", "h5", "h6", "table"}
START = re.compile(r"item\s*1a\.?\s*[\-–—:.]?\s*risk\s+factors", re.I)
END = re.compile(r"item\s*(1b|1c|2)\.?\s*[\-–—:.]?\s*(unresolved|cybersecurity|properties)", re.I)


class RiskSection(BaseModel):
    model_config = ConfigDict(frozen=True)

    subject: str
    accession: str
    report_date: date | None
    paragraphs: tuple[str, ...]
    words: int
    note: str = ""
    provenance: Provenance


class _Text(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in ("script", "style") or (tag.startswith("ix:header")):
            self._skip += 1
        if tag in BLOCKS:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in ("script", "style") or tag.startswith("ix:header"):
            self._skip = max(0, self._skip - 1)
        if tag in BLOCKS:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self._skip:
            self.parts.append(data)


def html_text(html: str) -> str:
    p = _Text()
    p.feed(html)
    text = "".join(p.parts).replace("\xa0", " ")
    lines = [" ".join(line.split()) for line in text.split("\n")]
    return "\n".join(line for line in lines if line)


def risk_paragraphs(text: str) -> list[str]:
    """Paragrafi della sezione 1A: il tratto piu' lungo tra un inizio e la fine successiva."""
    best = ""
    for m in START.finditer(text):
        end = END.search(text, m.end())
        chunk = text[m.end() : end.start() if end else len(text)]
        if len(chunk) > len(best):
            best = chunk
    paras = [p for p in best.split("\n") if len(p.split()) >= MIN_WORDS]
    return paras[:MAX_PARAGRAPHS]


class SecRisksAdapter:
    def __init__(self, user_agent: str, client: SourceClient | None = None, clock: Clock = utcnow):
        if "@" not in user_agent:
            raise ValueError("lo User-Agent SEC deve contenere un contatto email")
        self._client = client or SourceClient(
            INFO.source_id, INFO.max_requests_per_second, headers={"User-Agent": user_agent}
        )
        self._clock = clock

    @property
    def info(self) -> ProviderInfo:
        return INFO

    def filings(self, cik: str) -> list[dict[str, Any]]:
        """Solo i 10-K: i 20-F hanno i rischi altrove (Item 3.D) e non sono letti."""
        try:
            payload = self._client.get(SUBMISSIONS_URL.format(cik=normalize_cik(cik))).json()
        except ValueError as exc:
            raise ProviderError(f"sec_risks: risposta non JSON ({exc})") from exc
        return [f for f in annual_filings(payload) if f["form"] == "10-K" and f["primary"]]

    def read(self, cik: str, subject: str, filing: dict[str, Any]) -> RiskSection:
        folder = filing["accession"].replace("-", "")
        url = DOC_URL.format(cik=normalize_cik(cik), folder=folder, name=filing["primary"])
        html = self._client.get(url).text
        paras = risk_paragraphs(html_text(html))
        when, estimated = known_at(filing)
        return RiskSection(
            subject=subject,
            accession=filing["accession"],
            report_date=filing["report_date"],
            paragraphs=tuple(paras),
            words=sum(len(p.split()) for p in paras),
            note="" if paras else "sezione Item 1A non trovata nel documento",
            provenance=Provenance(
                source_id=INFO.source_id,
                source_ref=f"10-K {filing['accession']}",
                nature=Nature.OFFICIAL,
                known_at=when,
                known_at_is_estimated=estimated,
                retrieved_at=self._clock(),
            ),
        )
