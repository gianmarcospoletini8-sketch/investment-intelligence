"""Finnhub: notizie per societa' (piano gratuito, ADR 0035).

Formato: ``GET https://finnhub.io/api/v1/company-news?symbol=AAPL&from=AAAA-MM-GG&to=...``
restituisce un elenco di articoli {category, datetime (secondi Unix, UTC), headline, id,
image, related, source, summary, url}. Piano gratuito: uso personale, societa' nordamericane,
circa un anno di storico, 60 richieste al minuto. La chiave va nell'intestazione
``X-Finnhub-Token`` (mai nell'indirizzo, che finirebbe nei log).

La fonte restituisce al massimo qualche centinaio di articoli per richiesta: se una finestra
ne restituisce troppi viene divisa a meta' finche' non bastano, cosi' i titoli molto seguiti
(es. AAPL) non perdono articoli in silenzio. Se nemmeno un giorno basta, lo si dichiara.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from typing import Any

from iip.core.provenance import License, Nature, Provenance, SourceTier
from iip.dal.adapters.common import Clock, utcnow
from iip.dal.contracts import Domain, ProviderError, ProviderInfo
from iip.dal.http import SourceClient
from iip.dal.models import Quarantined
from iip.dal.news import EarningsDate, NewsItem, NewsKind, NewsResult

INFO = ProviderInfo(
    source_id="finnhub",
    name="Finnhub, notizie per societa' (piano gratuito)",
    tier=SourceTier.THIRD_PARTY,
    license=License.PERSONAL,
    domains=frozenset({Domain.NEWS}),
    # 60 richieste al minuto nel piano gratuito: si resta un po' sotto.
    max_requests_per_second=0.9,
    homepage="https://finnhub.io/docs/api/company-news",
    notes="Chiave gratuita, uso personale. Societa' nordamericane, circa 1 anno di storico.",
)

URL = "https://finnhub.io/api/v1/company-news"
# Calendario dei risultati (ADR 0052): una sola richiesta per tutte le societa' del periodo.
# Risposta {"earningsCalendar": [{date, epsEstimate, hour, quarter, symbol, year, ...}]}.
EARNINGS_URL = "https://finnhub.io/api/v1/calendar/earnings"
# Oltre questo numero di articoli una finestra si considera forse troncata e si divide.
SPLIT_AT = 200


def parse_company_news(
    payload: Any, instrument: str, symbol: str, retrieved_at: datetime
) -> NewsResult:
    if not isinstance(payload, list):
        raise ProviderError(f"finnhub: formato inatteso per {symbol}")
    out = NewsResult()
    for art in payload:
        try:
            if not isinstance(art, dict):
                raise ValueError("articolo non e' un oggetto")
            ts = art.get("datetime")
            if not isinstance(ts, int | float) or ts <= 0:
                raise ValueError("ora di pubblicazione mancante")
            when = datetime.fromtimestamp(ts, UTC)
            ref = art.get("id")
            if ref in (None, ""):
                raise ValueError("id mancante")
            category = str(art.get("category") or "").strip()
            out.items.append(
                NewsItem(
                    instrument=instrument,
                    kind=NewsKind.NEWS,
                    published_at=when,
                    headline=str(art.get("headline") or ""),
                    summary=str(art.get("summary") or ""),
                    url=str(art.get("url") or ""),
                    publisher=str(art.get("source") or ""),
                    categories=[f"finnhub:{category}"] if category else [],
                    provenance=Provenance(
                        source_id=INFO.source_id,
                        source_ref=str(ref),
                        nature=Nature.OBSERVED,
                        known_at=when,
                        retrieved_at=retrieved_at,
                    ),
                )
            )
        except (TypeError, ValueError, OverflowError, OSError) as exc:
            out.quarantined.append(
                Quarantined(
                    source_id=INFO.source_id,
                    entity=f"{instrument}:{symbol}",
                    reason=f"articolo non valido: {exc}",
                    payload={"articolo": str(art)[:1000]},
                    detected_at=retrieved_at,
                )
            )
    return out


def parse_earnings(
    payload: Any, symbols: dict[str, str], retrieved_at: datetime
) -> tuple[list[EarningsDate], list[Quarantined]]:
    """Solo le societa' in ``symbols`` (simbolo Finnhub -> id della watchlist)."""
    rows = payload.get("earningsCalendar") if isinstance(payload, dict) else None
    if not isinstance(rows, list):
        raise ProviderError("finnhub: calendario dei risultati in formato inatteso")
    out: list[EarningsDate] = []
    bad: list[Quarantined] = []
    for r in rows:
        sym = str(r.get("symbol") or "").upper() if isinstance(r, dict) else ""
        inst = symbols.get(sym)
        if inst is None:
            continue
        try:
            day = date.fromisoformat(str(r.get("date")))
            eps = r.get("epsEstimate")
            out.append(
                EarningsDate(
                    instrument=inst,
                    report_date=day,
                    hour=str(r.get("hour") or ""),
                    fiscal_year=int(r["year"]) if r.get("year") else None,
                    fiscal_quarter=int(r["quarter"]) if r.get("quarter") else None,
                    eps_estimate=float(eps) if isinstance(eps, int | float) else None,
                    provenance=Provenance(
                        source_id=INFO.source_id,
                        source_ref=f"risultati:{sym}:{day.isoformat()}",
                        nature=Nature.OBSERVED,
                        known_at=retrieved_at,
                        retrieved_at=retrieved_at,
                    ),
                )
            )
        except (TypeError, ValueError) as exc:
            bad.append(
                Quarantined(
                    source_id=INFO.source_id,
                    entity=f"{inst}:{sym}",
                    reason=f"data dei risultati non valida: {exc}",
                    payload={"riga": str(r)[:1000]},
                    detected_at=retrieved_at,
                )
            )
    return out, bad


class FinnhubAdapter:
    def __init__(self, api_key: str, client: SourceClient | None = None, clock: Clock = utcnow):
        if not api_key:
            raise ValueError("chiave Finnhub mancante")
        self._client = client or SourceClient(
            INFO.source_id, INFO.max_requests_per_second, headers={"X-Finnhub-Token": api_key}
        )
        self._clock = clock

    @property
    def info(self) -> ProviderInfo:
        return INFO

    def _window(self, symbol: str, start: date, end: date) -> Any:
        resp = self._client.get(
            URL, params={"symbol": symbol, "from": start.isoformat(), "to": end.isoformat()}
        )
        try:
            return resp.json()
        except ValueError as exc:
            raise ProviderError(f"finnhub: risposta non JSON ({exc})") from exc

    def earnings(
        self, start: date, end: date, symbols: dict[str, str]
    ) -> tuple[list[EarningsDate], list[Quarantined]]:
        """Date dei risultati tra ``start`` e ``end`` per le societa' di ``symbols``."""
        resp = self._client.get(
            EARNINGS_URL, params={"from": start.isoformat(), "to": end.isoformat()}
        )
        try:
            payload = resp.json()
        except ValueError as exc:
            raise ProviderError(f"finnhub: risposta non JSON ({exc})") from exc
        return parse_earnings(payload, symbols, self._clock())

    def news(
        self, symbol: str, start: date, end: date, instrument: str | None = None
    ) -> NewsResult:
        """Articoli pubblicati tra ``start`` e ``end`` compresi (date UTC della fonte)."""
        inst = instrument or symbol.upper()
        out = NewsResult()
        todo = [(start, end)]
        while todo:
            a, b = todo.pop()
            payload = self._window(symbol, a, b)
            if isinstance(payload, list) and len(payload) >= SPLIT_AT and b > a:
                mid = a + timedelta(days=(b - a).days // 2)
                todo += [(a, mid), (mid + timedelta(days=1), b)]
                continue
            part = parse_company_news(payload, inst, symbol, self._clock())
            if len(part.items) >= SPLIT_AT:
                out.notes.append(
                    f"{symbol} {a.isoformat()}: forse incompleto ({SPLIT_AT}+ articoli)"
                )
            out.extend(part)
        return out
