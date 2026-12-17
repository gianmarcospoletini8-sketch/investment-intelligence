"""SEC: operazioni degli insider dai moduli 3, 4 e 5 (ADR 0125).

Fonte: "Insider Transactions Data Sets", un file zip per trimestre con le tabelle dei
moduli in testo separato da tabulazioni (UTF-8). Si leggono SUBMISSION (emittente, data di
deposito, tipo di modulo), REPORTINGOWNER (chi e', ruolo) e NONDERIV_TRANS (operazioni su
azioni: data, codice, quantita', prezzo, acquisto o cessione, azioni possedute dopo). Le date
sono nel formato DD-MON-YYYY. Documentazione: insider_transactions_readme.pdf della SEC.

Si tengono solo gli emittenti richiesti (CIK della watchlist): un trimestre intero ha
centinaia di migliaia di righe. La data di conoscenza e' la fine del giorno di deposito
(ora di New York): prima di allora l'operazione non era pubblica.
"""

from __future__ import annotations

import csv
import io
import zipfile
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from pydantic import BaseModel, ConfigDict

from iip.core.periods import NEW_YORK, next_day_start
from iip.core.provenance import License, SourceTier
from iip.dal.adapters.common import Clock, utcnow
from iip.dal.contracts import Domain, ProviderError, ProviderInfo
from iip.dal.http import SourceClient

INFO = ProviderInfo(
    source_id="sec_insider",
    name="SEC, operazioni degli insider (moduli 3, 4, 5)",
    tier=SourceTier.OFFICIAL,
    license=License.REDISTRIBUTABLE,
    domains=frozenset({Domain.FUNDAMENTALS_US}),
    max_requests_per_second=2.0,
    homepage="https://www.sec.gov/data-research/sec-markets-data/insider-transactions-data-sets",
    notes="Un file zip per trimestre; richiede uno User-Agent con nome e contatto.",
)

# Dal 2026 T2 la SEC pubblica sotto un percorso nuovo: si provano entrambi.
URLS = (
    "https://www.sec.gov/files/datastandardsinnovation/data/insider-transactions-data-sets/"
    "{year}q{q}_form345.zip",
    "https://www.sec.gov/files/structureddata/data/insider-transactions-data-sets/"
    "{year}q{q}_form345.zip",
)
FORMS = {"4", "4/A", "5", "5/A"}


class InsiderTrade(BaseModel):
    model_config = ConfigDict(frozen=True)

    issuer_cik: str  # CIK0000000000
    ticker: str
    accession: str
    row_key: str  # NONDERIV_TRANS_SK
    form: str
    filing_date: date
    trans_date: date
    owner_cik: str
    owner_name: str
    relationship: str  # OFFICER, DIRECTOR, TENPERCENTOWNER, OTHER (anche piu' di uno)
    title: str
    code: str  # P acquisto sul mercato, S vendita, A assegnazione, M esercizio, F tasse...
    acquired: bool
    shares: Decimal | None
    price: Decimal | None
    owned_after: Decimal | None
    direct: bool
    security: str
    known_at: datetime
    retrieved_at: datetime


def parse_day(text: str) -> date:
    return datetime.strptime(text.strip().title(), "%d-%b-%Y").date()  # noqa: DTZ007


def _num(text: str | None) -> Decimal | None:
    if text is None or not text.strip():
        return None
    try:
        return Decimal(text.strip())
    except InvalidOperation:
        return None


def _cik(text: str) -> str:
    return f"CIK{int(text):010d}"


def _table(z: zipfile.ZipFile, name: str) -> list[dict[str, str]]:
    match = next((n for n in z.namelist() if n.upper().endswith(f"{name}.TSV")), None)
    if match is None:
        raise ProviderError(f"sec_insider: tabella {name} assente nello zip")
    text = z.read(match).decode("utf-8", errors="replace")
    return list(csv.DictReader(io.StringIO(text), delimiter="\t", quoting=csv.QUOTE_NONE))


def parse_zip(data: bytes, ciks: set[str], retrieved: datetime) -> list[InsiderTrade]:
    """Operazioni su azioni (non derivati) degli emittenti in ``ciks`` (formato CIK##########)."""
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as exc:
        raise ProviderError("sec_insider: file zip non valido") from exc
    subs = {}
    for r in _table(z, "SUBMISSION"):
        try:
            cik = _cik(r["ISSUERCIK"])
        except (KeyError, ValueError):
            continue
        if cik in ciks and r.get("DOCUMENT_TYPE", "") in FORMS:
            subs[r["ACCESSION_NUMBER"]] = (cik, r)
    if not subs:
        return []
    owners: dict[str, list[dict[str, str]]] = {}
    for r in _table(z, "REPORTINGOWNER"):
        if r.get("ACCESSION_NUMBER") in subs:
            owners.setdefault(r["ACCESSION_NUMBER"], []).append(r)
    out = []
    for r in _table(z, "NONDERIV_TRANS"):
        acc = r.get("ACCESSION_NUMBER", "")
        if acc not in subs:
            continue
        cik, sub = subs[acc]
        own = owners.get(acc) or [{}]
        first = own[0]
        try:
            filed = parse_day(sub["FILING_DATE"])
            traded = parse_day(r["TRANS_DATE"])
        except (KeyError, ValueError):
            continue
        out.append(
            InsiderTrade(
                issuer_cik=cik,
                ticker=sub.get("ISSUERTRADINGSYMBOL", "").strip().upper(),
                accession=acc,
                row_key=r.get("NONDERIV_TRANS_SK", ""),
                form=sub.get("DOCUMENT_TYPE", ""),
                filing_date=filed,
                trans_date=traded,
                owner_cik=_cik(first["RPTOWNERCIK"]) if first.get("RPTOWNERCIK") else "",
                owner_name="; ".join(o.get("RPTOWNERNAME", "") for o in own if o)[:300],
                relationship=first.get("RPTOWNER_RELATIONSHIP", ""),
                title=(first.get("RPTOWNER_TITLE") or "")[:150],
                code=(r.get("TRANS_CODE") or "").strip().upper(),
                acquired=(r.get("TRANS_ACQUIRED_DISP_CD") or "").strip().upper() == "A",
                shares=_num(r.get("TRANS_SHARES")),
                price=_num(r.get("TRANS_PRICEPERSHARE")),
                owned_after=_num(r.get("SHRS_OWND_FOLWNG_TRANS")),
                direct=(r.get("DIRECT_INDIRECT_OWNERSHIP") or "D").strip().upper().startswith("D"),
                security=(r.get("SECURITY_TITLE") or "")[:60],
                known_at=next_day_start(filed, NEW_YORK),
                retrieved_at=retrieved,
            )
        )
    return out


class SecInsiderAdapter:
    def __init__(self, user_agent: str, client: SourceClient | None = None, clock: Clock = utcnow):
        if "@" not in user_agent:
            raise ValueError("lo User-Agent SEC deve contenere un contatto email")
        self._client = client or SourceClient(
            INFO.source_id, INFO.max_requests_per_second, headers={"User-Agent": user_agent}
        )
        self._clock = clock

    def quarter(self, year: int, q: int, ciks: set[str]) -> list[InsiderTrade] | None:
        """Operazioni del trimestre; None se il file non e' (ancora) pubblicato."""
        for url in URLS:
            resp = self._client.get(url.format(year=year, q=q), not_found_ok=True)
            if resp.status_code == 404:
                continue
            return parse_zip(resp.content, ciks, self._clock())
        return None
