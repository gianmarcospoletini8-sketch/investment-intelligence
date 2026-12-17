"""SEC EDGAR: ricavi e utile operativo per segmento dai file XBRL dei bilanci annuali
(ADR 0069).

Percorso: ``submissions`` del CIK (elenco dei depositi) -> ``index.json`` della cartella del
deposito -> file XBRL dell'istanza (``*_htm.xml`` per i bilanci Inline XBRL dal 2019, ``*.xml``
prima). Si tengono solo i fatti con UN solo membro su uno degli assi elencati, di durata
annuale (330-380 giorni), in valuta.

Ogni 10-K riporta tre esercizi: per lo storico basta leggerne uno ogni tre anni. Il file e'
pubblico e ufficiale (SEC): lo si analizza con la libreria XML standard.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET  # noqa: S405 - documenti ufficiali SEC
from datetime import date, datetime, time
from decimal import Decimal, InvalidOperation
from typing import Any

from iip.core.periods import NEW_YORK
from iip.core.provenance import License, Nature, Provenance, SourceTier
from iip.dal.adapters.common import Clock, utcnow
from iip.dal.adapters.sec_edgar import normalize_cik
from iip.dal.contracts import Domain, ProviderError, ProviderInfo
from iip.dal.http import SourceClient
from iip.dal.models import Quarantined
from iip.dal.segments import SegmentFact, SegmentFiling, SegmentResult

INFO = ProviderInfo(
    source_id="sec_segments",
    name="SEC EDGAR, segmenti dai bilanci XBRL",
    tier=SourceTier.OFFICIAL,
    license=License.REDISTRIBUTABLE,
    domains=frozenset({Domain.FUNDAMENTALS_US}),
    max_requests_per_second=5.0,
    homepage="https://www.sec.gov/search-filings/edgar-application-programming-interfaces",
    notes="Richiede uno User-Agent con nome e contatto. Dati pubblici.",
)

SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik:010d}.json"
INDEX_URL = "https://www.sec.gov/Archives/edgar/data/{cik}/{folder}/index.json"
FILE_URL = "https://www.sec.gov/Archives/edgar/data/{cik}/{folder}/{name}"
ANNUAL_FORMS = ("10-K", "20-F")

AXES = {
    "StatementBusinessSegmentsAxis": "segmenti",
    "ProductOrServiceAxis": "prodotti",
    "StatementGeographicalAxis": "aree",
    # IFRS (20-F degli emittenti esteri)
    "SegmentsAxis": "segmenti",
    "ProductsAndServicesAxis": "prodotti",
    "GeographicalAreasAxis": "aree",
}
# Concetti tenuti, per tassonomia (riconosciuta dallo spazio dei nomi).
CONCEPTS = {
    "us-gaap": (
        "RevenueFromContractWithCustomerExcludingAssessedTax",
        "Revenues",
        "SalesRevenueNet",
        "RevenueFromContractWithCustomerIncludingAssessedTax",
        "OperatingIncomeLoss",
    ),
    "ifrs-full": (
        "Revenue",
        "RevenueFromContractsWithCustomers",
        "ProfitLossFromOperatingActivities",
    ),
}


def _taxonomy(tag: str) -> str | None:
    ns = tag[1:].split("}", 1)[0] if tag.startswith("{") else ""
    if "fasb.org/us-gaap" in ns:
        return "us-gaap"
    if "xbrl.ifrs.org" in ns:
        return "ifrs-full"
    return None


MIN_DAYS, MAX_DAYS = 330, 380

XBRLI = "{http://www.xbrl.org/2003/instance}"
XBRLDI = "{http://xbrl.org/2006/xbrldi}"


def annual_filings(
    payload: dict[str, Any], forms: tuple[str, ...] = ANNUAL_FORMS
) -> list[dict[str, Any]]:
    """Depositi dei moduli dati (10-K e 20-F, non le rettifiche) da ``filings.recent``, dal
    piu' recente."""
    recent = payload.get("filings", {}).get("recent")
    if not isinstance(recent, dict) or not isinstance(recent.get("form"), list):
        raise ProviderError("sec_segments: formato inatteso, manca 'filings.recent'")
    n = len(recent["form"])

    def col(k: str) -> list[Any]:
        v = recent.get(k)
        return list(v) if isinstance(v, list) and len(v) == n else [None] * n

    accn, filed, report, accepted = (
        col("accessionNumber"), col("filingDate"), col("reportDate"), col("acceptanceDateTime")
    )  # fmt: skip
    primary = col("primaryDocument")
    out = []
    for i, form in enumerate(recent["form"]):
        if form not in forms or not accn[i]:
            continue
        try:
            filed_day = date.fromisoformat(str(filed[i]))
        except ValueError:
            continue
        try:
            rep = date.fromisoformat(str(report[i])) if report[i] else None
        except ValueError:
            rep = None
        out.append(
            {
                "accession": str(accn[i]),
                "form": str(form),
                "filed": filed_day,
                "report_date": rep,
                "accepted": accepted[i],
                "primary": str(primary[i] or ""),
            }
        )
    return sorted(out, key=lambda f: f["filed"], reverse=True)


def pick_for_history(filings: list[dict[str, Any]], since: date) -> list[dict[str, Any]]:
    """Il piu' recente e poi uno ogni tre esercizi (ogni 10-K ne riporta tre), fino a
    ``since``."""
    out: list[dict[str, Any]] = []
    for f in filings:
        if f["filed"] < since:
            break
        if not out or (out[-1]["filed"] - f["filed"]).days >= 2 * 365 + 300:
            out.append(f)
    return out


def known_at(f: dict[str, Any]) -> tuple[datetime, bool]:
    raw = f.get("accepted")
    if raw:
        try:
            naive = datetime.fromisoformat(str(raw).replace("Z", "")).replace(tzinfo=None)
            return naive.replace(tzinfo=NEW_YORK), False
        except ValueError:
            pass
    return datetime.combine(f["filed"], time(0, 0), tzinfo=NEW_YORK), True


def instance_name(index: dict[str, Any]) -> str | None:
    """Il file dell'istanza XBRL nella cartella del deposito."""
    items = index.get("directory", {}).get("item", [])
    names = [str(i.get("name", "")) for i in items if isinstance(i, dict)]
    for n in names:
        if n.endswith("_htm.xml"):
            return n
    skip = ("_cal.xml", "_def.xml", "_lab.xml", "_pre.xml", "FilingSummary.xml")
    plain = [n for n in names if n.endswith(".xml") and not n.endswith(skip)]
    return plain[0] if len(plain) == 1 else None


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _qname(value: str) -> tuple[str, str]:
    prefix, _, local = value.strip().rpartition(":")
    return prefix, local


def parse_instance(
    xml: bytes,
    subject: str,
    accession: str,
    form: str,
    when: datetime,
    estimated: bool,
    retrieved_at: datetime,
) -> SegmentResult:
    """Fatti di segmento di un'istanza XBRL."""
    try:
        root = ET.fromstring(xml)  # noqa: S314 - file ufficiale SEC
    except ET.ParseError as exc:
        raise ProviderError(f"sec_segments: XBRL non leggibile ({exc})") from exc
    # contesti: id -> (asse, membro, inizio, fine) solo se un solo membro su un asse noto
    contexts: dict[str, tuple[str, str, date, date]] = {}
    for ctx in root.iter(f"{XBRLI}context"):
        members = list(ctx.iter(f"{XBRLDI}explicitMember"))
        if len(members) != 1 or ctx.find(f".//{XBRLDI}typedMember") is not None:
            continue
        prefix, axis = _qname(members[0].get("dimension", ""))
        if axis not in AXES:
            continue
        start, end = ctx.find(f".//{XBRLI}startDate"), ctx.find(f".//{XBRLI}endDate")
        if start is None or end is None or not start.text or not end.text:
            continue
        try:
            a, b = date.fromisoformat(start.text.strip()), date.fromisoformat(end.text.strip())
        except ValueError:
            continue
        if not MIN_DAYS <= (b - a).days <= MAX_DAYS:
            continue
        contexts[ctx.get("id", "")] = (f"{prefix}:{axis}", (members[0].text or "").strip(), a, b)
    units: dict[str, str] = {}
    for u in root.iter(f"{XBRLI}unit"):
        measures = [m.text or "" for m in u.iter(f"{XBRLI}measure")]
        if len(measures) == 1 and measures[0].startswith("iso4217:"):
            units[u.get("id", "")] = measures[0].removeprefix("iso4217:")
    out = SegmentResult()
    seen: set[tuple[str, str, str, date, date]] = set()
    prov = Provenance(
        source_id=INFO.source_id,
        source_ref=f"{form} {accession}",
        nature=Nature.OFFICIAL,
        known_at=when,
        known_at_is_estimated=estimated,
        retrieved_at=retrieved_at,
    )
    for el in root:
        name, tax = _local(el.tag), _taxonomy(el.tag)
        found = contexts.get(el.get("contextRef", ""))
        if tax is None or name not in CONCEPTS[tax] or found is None:
            continue
        currency = units.get(el.get("unitRef", ""))
        if currency is None or el.get("{http://www.w3.org/2001/XMLSchema-instance}nil"):
            continue
        axis, member, a, b = found
        concept = f"{tax}:{name}"
        key = (axis, member, concept, a, b)
        if key in seen:
            continue
        try:
            value = Decimal((el.text or "").strip())
        except InvalidOperation:
            out.quarantined.append(
                Quarantined(
                    source_id=INFO.source_id,
                    entity=f"{subject}:{accession}",
                    reason=f"valore non numerico per {name}",
                    payload={"valore": (el.text or "")[:50], "contesto": el.get("contextRef")},
                    detected_at=retrieved_at,
                )
            )
            continue
        seen.add(key)
        out.facts.append(
            SegmentFact(
                subject=subject,
                accession=accession,
                axis=axis,
                member=member,
                concept=concept,
                period_start=a,
                period_end=b,
                value=value,
                currency=currency,
                provenance=prov,
            )
        )
    return out


class SecSegmentsAdapter:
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

    def _json(self, url: str) -> dict[str, Any]:
        try:
            payload = self._client.get(url).json()
        except ValueError as exc:
            raise ProviderError(f"sec_segments: risposta non JSON ({exc})") from exc
        if not isinstance(payload, dict):
            raise ProviderError("sec_segments: formato inatteso")
        return payload

    def filings(self, cik: str) -> list[dict[str, Any]]:
        return annual_filings(self._json(SUBMISSIONS_URL.format(cik=normalize_cik(cik))))

    def read(self, cik: str, subject: str, filing: dict[str, Any]) -> SegmentResult:
        """Legge un bilancio annuale; senza istanza XBRL lo segna come letto con la nota."""
        number = normalize_cik(cik)
        folder = filing["accession"].replace("-", "")
        when, estimated = known_at(filing)
        retrieved = self._clock()
        index = self._json(INDEX_URL.format(cik=number, folder=folder))
        name = instance_name(index)
        if name is None:
            res = SegmentResult()
            note = "nessun file XBRL nel deposito"
        else:
            body = self._client.get(FILE_URL.format(cik=number, folder=folder, name=name)).content
            res = parse_instance(
                body, subject, filing["accession"], filing["form"], when, estimated, retrieved
            )
            note = "" if res.facts else "nessun dato per segmento"
        res.filings.append(
            SegmentFiling(
                subject=subject,
                accession=filing["accession"],
                form=filing["form"],
                report_date=filing["report_date"],
                facts=len(res.facts),
                note=note,
                provenance=Provenance(
                    source_id=INFO.source_id,
                    source_ref=f"{filing['form']} {filing['accession']}",
                    nature=Nature.OFFICIAL,
                    known_at=when,
                    known_at_is_estimated=estimated,
                    retrieved_at=retrieved,
                ),
            )
        )
        return res
