"""SEC EDGAR: comunicazioni ufficiali degli emittenti (8-K, 6-K, avvisi NT) come notizie
(ADR 0035, 0067).

Fonte: ``https://data.sec.gov/submissions/CIK##########.json``. ``filings.recent`` contiene
gli ultimi depositi (almeno un anno o mille depositi); i piu' vecchi sono in file a parte
elencati in ``filings.files`` (stessa struttura a colonne). Ogni 8-K dichiara i suoi
"item" (es. '2.02' risultati, '5.02' dirigenti): sono la classificazione ufficiale
dell'evento, usata per lo storico senza AI.

Orario: ``acceptanceDateTime`` e' l'istante in cui EDGAR ha accettato il deposito. Il
valore porta il suffisso 'Z' ma e' l'ora di New York (comportamento noto di EDGAR: i
comunicati sui risultati delle 16:30 compaiono come 'T16:30'); qui si legge come ora di
New York. Senza quell'orario si usa l'inizio del giorno di deposito a New York, segnato
come stimato.
"""

from __future__ import annotations

from datetime import date, datetime, time
from typing import Any

from iip.core.periods import NEW_YORK
from iip.core.provenance import License, Nature, Provenance, SourceTier
from iip.dal.adapters.common import Clock, utcnow
from iip.dal.adapters.sec_edgar import normalize_cik
from iip.dal.contracts import Domain, ProviderError, ProviderInfo
from iip.dal.http import SourceClient
from iip.dal.models import Quarantined
from iip.dal.news import NewsItem, NewsKind, NewsResult

INFO = ProviderInfo(
    source_id="sec_filings",
    name="SEC EDGAR, comunicazioni 8-K e 6-K",
    tier=SourceTier.OFFICIAL,
    license=License.REDISTRIBUTABLE,
    domains=frozenset({Domain.NEWS}),
    max_requests_per_second=5.0,
    homepage="https://www.sec.gov/search-filings/edgar-application-programming-interfaces",
    notes="Richiede uno User-Agent con nome e contatto. Dati pubblici.",
)

SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik:010d}.json"
OLDER_URL = "https://data.sec.gov/submissions/{name}"
ARCHIVE_URL = "https://www.sec.gov/Archives/edgar/data/{cik}/{accn}/{doc}"
# 8-K: eventi rilevanti degli emittenti USA. 6-K: comunicati degli emittenti esteri (es.
# TotalEnergies, ENI, ASML) depositati alla SEC. Le rettifiche (/A) restano distinte.
NEWS_FORMS = frozenset({"8-K", "8-K/A", "6-K", "6-K/A"}) | frozenset(
    # avvisi di ritardo nel deposito dei conti: campanelli d'allarme (ADR 0067)
    f"NT {f}{a}"
    for f in ("10-K", "10-Q", "20-F")
    for a in ("", "/A")
)
LATE_LABELS = {
    "NT 10-K": "bilancio annuale in ritardo",
    "NT 10-Q": "trimestrale in ritardo",
    "NT 20-F": "bilancio annuale in ritardo",
}

# Item dell'8-K (dal 23 agosto 2004), in italiano.
ITEM_LABELS = {
    "1.01": "accordo rilevante",
    "1.02": "fine di un accordo rilevante",
    "1.03": "fallimento o amministrazione controllata",
    "1.04": "sicurezza delle miniere",
    "1.05": "incidente di sicurezza informatica",
    "2.01": "acquisizione o cessione completata",
    "2.02": "risultati e situazione finanziaria",
    "2.03": "nuovo debito o obbligo finanziario",
    "2.04": "eventi che accelerano un debito",
    "2.05": "costi di uscita o ristrutturazione",
    "2.06": "svalutazioni rilevanti",
    "3.01": "avviso di delisting o mancato rispetto delle regole di quotazione",
    "3.02": "vendita di azioni non registrata",
    "3.03": "modifica dei diritti degli azionisti",
    "4.01": "cambio del revisore",
    "4.02": "bilanci precedenti non piu' affidabili",
    "5.01": "cambio di controllo",
    "5.02": "dirigenti o consiglieri: uscite, nomine, compensi",
    "5.03": "modifiche dello statuto o dell'esercizio",
    "5.04": "sospensione dei piani pensione dei dipendenti",
    "5.05": "codice etico",
    "5.06": "cambio dello status di shell company",
    "5.07": "voto degli azionisti",
    "5.08": "candidature al consiglio",
    "6.01": "titoli garantiti da attivi",
    "7.01": "comunicazione al mercato (Reg FD)",
    "8.01": "altri eventi",
    "9.01": "bilanci e allegati",
}


def _column(block: dict[str, Any], name: str, n: int) -> list[Any]:
    col = block.get(name)
    return list(col) if isinstance(col, list) and len(col) == n else [None] * n


def accepted_at(raw: str | None, filed: date) -> tuple[datetime, bool]:
    """Istante di accettazione (ora di New York) e se e' stimato."""
    if raw:
        try:
            naive = datetime.fromisoformat(raw.replace("Z", "")).replace(tzinfo=None)
            return naive.replace(tzinfo=NEW_YORK), False
        except ValueError:
            pass
    return datetime.combine(filed, time(0, 0), tzinfo=NEW_YORK), True


def headline_for(form: str, items: list[str]) -> str:
    base = form.split("/")[0]
    labels = [ITEM_LABELS.get(i, f"item {i}") for i in items if i != "9.01"]
    if base == "6-K":
        title = "Comunicato depositato alla SEC (6-K)"
    elif base in LATE_LABELS:
        title = f"Avviso di ritardo ({base}): {LATE_LABELS[base]}"
    elif labels:
        title = f"{base}: " + "; ".join(labels)
    else:
        title = f"{base}: comunicazione"
    return title + (" (rettifica)" if form.endswith("/A") else "")


def parse_filings_block(
    block: dict[str, Any],
    cik: int,
    instrument: str,
    retrieved_at: datetime,
    since: date | None = None,
) -> NewsResult:
    """Un blocco a colonne di ``submissions`` (``filings.recent`` o un file piu' vecchio)."""
    out = NewsResult()
    forms = block.get("form")
    if not isinstance(forms, list):
        raise ProviderError("sec_filings: formato inatteso, manca la colonna 'form'")
    n = len(forms)
    cols = {
        k: _column(block, k, n)
        for k in (
            "accessionNumber",
            "filingDate",
            "acceptanceDateTime",
            "items",
            "primaryDocument",
            "primaryDocDescription",
        )
    }
    for i, form in enumerate(forms):
        if form not in NEWS_FORMS:
            continue
        accn = cols["accessionNumber"][i]
        try:
            filed = date.fromisoformat(str(cols["filingDate"][i]))
            if since is not None and filed < since:
                continue
            if not accn:
                raise ValueError("numero di deposito mancante")
            when, estimated = accepted_at(cols["acceptanceDateTime"][i], filed)
            raw_items = str(cols["items"][i] or "")
            items = [x.strip() for x in raw_items.split(",") if x.strip()]
            doc = cols["primaryDocument"][i] or ""
            url = (
                ARCHIVE_URL.format(cik=cik, accn=str(accn).replace("-", ""), doc=doc) if doc else ""
            )
            desc = str(cols["primaryDocDescription"][i] or "")
            out.items.append(
                NewsItem(
                    instrument=instrument,
                    kind=NewsKind.OFFICIAL,
                    published_at=when,
                    headline=headline_for(str(form), items),
                    summary=desc if desc and desc.upper() != str(form).upper() else "",
                    url=url,
                    publisher="SEC EDGAR",
                    categories=[f"{str(form).split('/')[0]}:{x}" for x in items]
                    or [str(form).split("/")[0]],
                    provenance=Provenance(
                        source_id=INFO.source_id,
                        source_ref=f"{form} {accn}",
                        nature=Nature.OFFICIAL,
                        known_at=when,
                        known_at_is_estimated=estimated,
                        retrieved_at=retrieved_at,
                    ),
                )
            )
        except (TypeError, ValueError) as exc:
            out.quarantined.append(
                Quarantined(
                    source_id=INFO.source_id,
                    entity=f"{instrument}:{accn}",
                    reason=f"deposito non valido: {exc}",
                    payload={k: str(v[i]) for k, v in cols.items()} | {"form": str(form)},
                    detected_at=retrieved_at,
                )
            )
    return out


def older_files(payload: dict[str, Any], since: date | None) -> list[str]:
    """File con i depositi piu' vecchi che servono per arrivare a ``since`` (tutti se None)."""
    names = []
    for f in payload.get("filings", {}).get("files", []) or []:
        name = f.get("name")
        if not name:
            continue
        try:
            to = date.fromisoformat(str(f.get("filingTo")))
        except ValueError:
            to = None
        if since is None or to is None or to >= since:
            names.append(str(name))
    return names


class SecFilingsAdapter:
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
            raise ProviderError(f"sec_filings: risposta non JSON ({exc})") from exc
        if not isinstance(payload, dict):
            raise ProviderError("sec_filings: formato inatteso")
        return payload

    def news(
        self, cik: str, instrument: str, since: date | None = None, history: bool = False
    ) -> NewsResult:
        """8-K e 6-K depositati da ``since`` in poi. Con ``history`` legge anche i file dei
        depositi piu' vecchi (una richiesta in piu' per file)."""
        number = normalize_cik(cik)
        payload = self._json(SUBMISSIONS_URL.format(cik=number))
        retrieved_at = self._clock()
        recent = payload.get("filings", {}).get("recent")
        if not isinstance(recent, dict):
            raise ProviderError("sec_filings: formato inatteso, manca 'filings.recent'")
        out = parse_filings_block(recent, number, instrument, retrieved_at, since)
        if history:
            for name in older_files(payload, since):
                block = self._json(OLDER_URL.format(name=name))
                out.extend(parse_filings_block(block, number, instrument, retrieved_at, since))
        return out
