"""SEC: elenco corrente dei titoli quotati negli USA e comunicazioni di delisting.

- ``https://www.sec.gov/files/company_tickers_exchange.json``: elenco corrente
  {fields: [cik, name, ticker, exchange], data: [...]}. Non ha storia: va salvato ogni
  giorno come istantanea (vedi ``universe.diff_snapshots``).
- ``https://data.sec.gov/submissions/CIK##########.json``: cronologia dei depositi di una
  societa'. I moduli '25-NSE' (delisting chiesto dalla borsa) e '25' (chiesto dall'emittente)
  segnano il delisting; la data usata e' quella di deposito. Limite noto: un modulo 25 puo'
  riguardare un'altra classe di titoli (es. obbligazioni); in quel caso la successiva
  istantanea in cui il titolo compare ancora lo riporta attivo.
"""

from __future__ import annotations

from datetime import date
from typing import Any

from iip.core.periods import NEW_YORK, next_day_start
from iip.core.provenance import License, Nature, Provenance, SourceTier
from iip.dal.adapters.common import Clock, utcnow
from iip.dal.adapters.sec_edgar import normalize_cik
from iip.dal.contracts import Domain, ProviderError, ProviderInfo
from iip.dal.http import SourceClient
from iip.dal.universe import ListingEvent, ListingEventType

INFO = ProviderInfo(
    source_id="sec_listings",
    name="SEC EDGAR, elenco titoli e depositi",
    tier=SourceTier.OFFICIAL,
    license=License.REDISTRIBUTABLE,
    domains=frozenset({Domain.REFERENCE_US}),
    max_requests_per_second=5.0,
    homepage="https://www.sec.gov/search-filings/edgar-application-programming-interfaces",
    notes="Richiede uno User-Agent con nome e contatto.",
)

TICKERS_URL = "https://www.sec.gov/files/company_tickers_exchange.json"
SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik:010d}.json"
DELISTING_FORMS = {"25", "25-NSE"}
# Tutti i nomi di societa' (anche non piu' quotate) con il loro CIK, una riga per nome.
CIK_LOOKUP_URL = "https://www.sec.gov/Archives/edgar/cik-lookup-data.txt"


def parse_tickers(
    payload: dict[str, Any],
) -> tuple[set[tuple[str, str]], dict[tuple[str, str], str]]:
    """Istantanea: insieme di (CIK, borsa) e mappa verso il ticker."""
    fields = payload.get("fields")
    if fields is None or not {"cik", "ticker", "exchange"} <= set(fields):
        raise ProviderError("sec_listings: formato inatteso dell'elenco titoli")
    idx = {f: i for i, f in enumerate(fields)}
    keys: set[tuple[str, str]] = set()
    tickers: dict[tuple[str, str], str] = {}
    for row in payload.get("data", []):
        exchange = row[idx["exchange"]]
        if not exchange:
            continue  # titoli senza borsa (OTC non classificati): esclusi dall'universo
        key = (f"CIK{int(row[idx['cik']]):010d}", str(exchange))
        keys.add(key)
        tickers[key] = str(row[idx["ticker"]])
    return keys, tickers


def parse_ticker_ciks(payload: dict[str, Any]) -> dict[str, str]:
    fields = payload.get("fields")
    if fields is None or not {"cik", "ticker"} <= set(fields):
        raise ProviderError("sec_listings: formato inatteso dell'elenco titoli")
    idx = {f: i for i, f in enumerate(fields)}
    return {
        str(row[idx["ticker"]]).upper().replace(".", "-"): f"CIK{int(row[idx['cik']]):010d}"
        for row in payload.get("data", [])
        if row[idx["ticker"]]
    }


def parse_cik_names(payload: dict[str, Any]) -> dict[str, str]:
    """CIK (formato CIK0000000000) -> nome della societa' nell'elenco corrente."""
    fields = payload.get("fields")
    if fields is None or not {"cik", "name"} <= set(fields):
        raise ProviderError("sec_listings: formato inatteso dell'elenco titoli")
    idx = {f: i for i, f in enumerate(fields)}
    return {
        f"CIK{int(row[idx['cik']]):010d}": str(row[idx["name"]])
        for row in payload.get("data", [])
        if row[idx["name"]]
    }


def delisting_events(payload: dict[str, Any], clock: Clock = utcnow) -> list[ListingEvent]:
    retrieved_at = clock()
    cik = f"CIK{int(payload['cik']):010d}"
    recent = payload.get("filings", {}).get("recent", {})
    forms = recent.get("form", [])
    dates = recent.get("filingDate", [])
    accns = recent.get("accessionNumber", [])
    exchanges = payload.get("exchanges") or []
    venue = str(exchanges[0]) if exchanges else "unknown"
    events = []
    for form, filed, accn in zip(forms, dates, accns, strict=False):
        if form not in DELISTING_FORMS:
            continue
        d = date.fromisoformat(filed)
        events.append(
            ListingEvent(
                instrument=cik,
                venue=venue,
                event_type=ListingEventType.DELISTED,
                event_date=d,
                provenance=Provenance(
                    source_id=INFO.source_id,
                    source_ref=f"{form} {accn}",
                    nature=Nature.OFFICIAL,
                    known_at=next_day_start(d, NEW_YORK),
                    retrieved_at=retrieved_at,
                ),
            )
        )
    return events


class SecListingsAdapter:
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

    def current_snapshot(self) -> tuple[set[tuple[str, str]], dict[tuple[str, str], str]]:
        return parse_tickers(self._client.get(TICKERS_URL).json())

    def delistings(self, cik: str) -> list[ListingEvent]:
        url = SUBMISSIONS_URL.format(cik=normalize_cik(cik))
        return delisting_events(self._client.get(url).json(), self._clock)

    def ticker_ciks(self) -> dict[str, str]:
        """Ticker oggi quotati -> CIK, tutte le classi di azioni (es. BRK-A e BRK-B)."""
        return parse_ticker_ciks(self._client.get(TICKERS_URL).json())

    def cik_names(self) -> dict[str, str]:
        """CIK -> nome delle societa' oggi quotate (per mostrare i nomi nelle pagine)."""
        return parse_cik_names(self._client.get(TICKERS_URL).json())

    def cik_lookup_text(self) -> str:
        """Elenco completo nomi -> CIK della SEC (decine di MB, testo latin-1)."""
        return self._client.get(CIK_LOOKUP_URL).content.decode("latin-1")
