"""SEC EDGAR: moduli 13F-HR, i portafogli trimestrali dei grandi gestori (ADR 0091).

Ogni gestore con piu' di 100 milioni di dollari in azioni americane deposita entro 45 giorni
dalla fine del trimestre l'elenco delle posizioni lunghe (tabella informativa XML dal
secondo trimestre 2013). Si leggono le azioni e i titoli simili; opzioni (put/call) escluse.
La data che conta per i test e' quella di **deposito**, non la fine del trimestre: prima
nessuno poteva conoscere il portafoglio.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET  # noqa: S405 - documenti ufficiali SEC
from datetime import date, datetime, time
from typing import Any
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict

from iip.core.provenance import License, SourceTier
from iip.dal.adapters.sec_edgar import normalize_cik
from iip.dal.contracts import Domain, ProviderError, ProviderInfo
from iip.dal.http import SourceClient

INFO = ProviderInfo(
    source_id="sec_13f",
    name="SEC EDGAR, portafogli dei gestori (13F-HR)",
    tier=SourceTier.OFFICIAL,
    license=License.REDISTRIBUTABLE,
    domains=frozenset({Domain.FUNDAMENTALS_US}),
    max_requests_per_second=5.0,
    homepage="https://www.sec.gov/divisions/investment/13ffaq",
    notes="Richiede uno User-Agent con nome e contatto. Dati pubblici.",
)

SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik:010d}.json"
OLDER_URL = "https://data.sec.gov/submissions/{name}"
INDEX_URL = "https://www.sec.gov/Archives/edgar/data/{cik}/{folder}/index.json"
FILE_URL = "https://www.sec.gov/Archives/edgar/data/{cik}/{folder}/{name}"
FORMS = ("13F-HR", "13F-HR/A")
FIRST_DAY = date(2013, 7, 1)  # tabella XML obbligatoria dal 2013
NEW_YORK = ZoneInfo("America/New_York")


class Filing(BaseModel):
    model_config = ConfigDict(frozen=True)

    accession: str
    form: str
    filed: date
    period: date | None
    accepted: datetime  # ora di New York; se manca, inizio del giorno di deposito


class Position(BaseModel):
    model_config = ConfigDict(frozen=True)

    cusip: str
    name: str
    title: str
    value: float  # dollari o migliaia di dollari (prima del 2023): conta solo il peso
    shares: float


def _rows(block: dict[str, Any]) -> list[Filing]:
    forms = block.get("form")
    if not isinstance(forms, list):
        raise ProviderError("sec_13f: formato inatteso, manca 'form'")
    n = len(forms)

    def col(k: str) -> list[Any]:
        v = block.get(k)
        return list(v) if isinstance(v, list) and len(v) == n else [None] * n

    accn, filed, report, accepted = (
        col("accessionNumber"),
        col("filingDate"),
        col("reportDate"),
        col("acceptanceDateTime"),
    )
    out = []
    for i, form in enumerate(forms):
        if form not in FORMS or not accn[i]:
            continue
        try:
            day = date.fromisoformat(str(filed[i]))
        except ValueError:
            continue
        if day < FIRST_DAY:
            continue
        try:
            period = date.fromisoformat(str(report[i])) if report[i] else None
        except ValueError:
            period = None
        when = datetime.combine(day, time(0, 0), tzinfo=NEW_YORK)
        if accepted[i]:
            try:
                raw = str(accepted[i]).replace("Z", "")
                when = datetime.fromisoformat(raw).replace(tzinfo=None).replace(tzinfo=NEW_YORK)
            except ValueError:
                pass
        out.append(
            Filing(accession=str(accn[i]), form=str(form), filed=day, period=period, accepted=when)
        )
    return out


def parse_filings(payload: dict[str, Any]) -> tuple[list[Filing], list[str]]:
    """Depositi 13F-HR dal file ``submissions`` e nomi dei file piu' vecchi da leggere."""
    filings = payload.get("filings")
    if not isinstance(filings, dict):
        raise ProviderError("sec_13f: formato inatteso, manca 'filings'")
    recent = filings.get("recent")
    rows = _rows(recent) if isinstance(recent, dict) else []
    older = [
        str(f["name"])
        for f in filings.get("files") or []
        if isinstance(f, dict)
        and f.get("name")
        and str(f.get("filingTo", "9999")) >= FIRST_DAY.isoformat()
    ]
    return rows, older


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _child(el: ET.Element, name: str) -> ET.Element | None:
    for c in el.iter():
        if _local(c.tag) == name:
            return c
    return None


def _text(el: ET.Element, name: str) -> str:
    c = _child(el, name)
    return (c.text or "").strip() if c is not None else ""


def parse_infotable(xml: bytes) -> list[Position]:
    """Posizioni lunghe della tabella informativa, sommate per CUSIP (opzioni escluse)."""
    try:
        root = ET.fromstring(xml)  # noqa: S314 - file ufficiale SEC
    except ET.ParseError as exc:
        raise ProviderError(f"sec_13f: tabella non leggibile ({exc})") from exc
    acc: dict[str, dict[str, Any]] = {}
    for row in root.iter():
        if _local(row.tag) != "infoTable":
            continue
        if _text(row, "putCall"):
            continue
        cusip = _text(row, "cusip").upper()
        if len(cusip) != 9:
            continue
        try:
            value = float(_text(row, "value") or 0)
            shares = float(_text(row, "sshPrnamt") or 0)
        except ValueError:
            continue
        if _text(row, "sshPrnamtType").upper() == "PRN":
            continue  # obbligazioni convertibili e simili, non azioni
        a = acc.setdefault(
            cusip,
            {
                "name": _text(row, "nameOfIssuer"),
                "title": _text(row, "titleOfClass"),
                "value": 0.0,
                "shares": 0.0,
            },
        )
        a["value"] += value
        a["shares"] += shares
    return sorted(
        (Position(cusip=k, **v) for k, v in acc.items() if v["value"] > 0),
        key=lambda p: (-p.value, p.cusip),
    )


def infotable_name(index: dict[str, Any]) -> str | None:
    """Il file XML della tabella informativa nella cartella del deposito."""
    items = index.get("directory", {}).get("item", [])
    xmls = [
        (
            str(i.get("name", "")),
            int(i.get("size") or 0) if str(i.get("size") or "").isdigit() else 0,
        )
        for i in items
        if isinstance(i, dict) and str(i.get("name", "")).lower().endswith(".xml")
    ]
    xmls = [(n, s) for n, s in xmls if n.lower() != "primary_doc.xml"]
    if not xmls:
        return None
    named = [x for x in xmls if "info" in x[0].lower()]
    return max(named or xmls, key=lambda x: x[1])[0]


class Sec13fAdapter:
    def __init__(self, user_agent: str, client: SourceClient | None = None):
        if "@" not in user_agent:
            raise ValueError("lo User-Agent SEC deve contenere un contatto email")
        self._client = client or SourceClient(
            INFO.source_id, INFO.max_requests_per_second, headers={"User-Agent": user_agent}
        )

    @property
    def info(self) -> ProviderInfo:
        return INFO

    def _json(self, url: str) -> dict[str, Any]:
        try:
            payload = self._client.get(url).json()
        except ValueError as exc:
            raise ProviderError(f"sec_13f: risposta non JSON ({exc})") from exc
        if not isinstance(payload, dict):
            raise ProviderError("sec_13f: formato inatteso")
        return payload

    def filings(self, cik: str) -> list[Filing]:
        """Tutti i 13F-HR dal 2013, dal piu' vecchio; una rettifica (13F-HR/A) che rifa'
        tutta la tabella e' un deposito come gli altri, con la sua data."""
        rows, older = parse_filings(self._json(SUBMISSIONS_URL.format(cik=normalize_cik(cik))))
        for name in older:
            rows += _rows(self._json(OLDER_URL.format(name=name)))
        uniq = {f.accession: f for f in rows}
        return sorted(uniq.values(), key=lambda f: (f.accepted, f.accession))

    def positions(self, cik: str, filing: Filing) -> list[Position]:
        number = normalize_cik(cik)
        folder = filing.accession.replace("-", "")
        name = infotable_name(self._json(INDEX_URL.format(cik=number, folder=folder)))
        if name is None:
            return []
        body = self._client.get(FILE_URL.format(cik=number, folder=folder, name=name)).content
        return parse_infotable(body)
