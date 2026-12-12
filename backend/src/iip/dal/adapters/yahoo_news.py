"""Yahoo Finance: ultime notizie per titolo tramite yfinance (non ufficiale, ADR 0035).

Copre anche i titoli europei, ma restituisce solo le notizie recenti (nessuno storico):
salvandole ogni notte l'archivio cresce da oggi in poi. API non documentata, puo' cambiare
senza preavviso: un errore qui non ferma le altre fonti.

Formati gestiti: quello attuale di yfinance ({"id", "content": {"title", "pubDate",
"provider": {"displayName"}, "canonicalUrl": {"url"}, ...}}) e quello precedente
({"uuid", "title", "publisher", "link", "providerPublishTime"}).
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from iip.core.provenance import License, Nature, Provenance, SourceTier
from iip.dal.adapters.common import Clock, utcnow
from iip.dal.contracts import Domain, ProviderError, ProviderInfo
from iip.dal.models import Quarantined
from iip.dal.news import NewsItem, NewsKind, NewsResult
from iip.dal.ratelimit import RateLimiter

INFO = ProviderInfo(
    source_id="yahoo_news",
    name="Yahoo Finance, notizie via yfinance (non ufficiale)",
    tier=SourceTier.UNOFFICIAL,
    license=License.PERSONAL,
    domains=frozenset({Domain.NEWS}),
    max_requests_per_second=0.5,
    homepage="https://github.com/ranaroussi/yfinance",
    notes="Solo le notizie recenti, nessuno storico. API non documentata.",
)

# simbolo, numero massimo -> elenco di articoli nel formato yfinance
NewsFn = Callable[[str, int], list[dict[str, Any]]]


def _yfinance_news(symbol: str, count: int) -> list[dict[str, Any]]:
    try:
        import yfinance as yf  # noqa: PLC0415 - dipendenza opzionale
    except ImportError as exc:  # pragma: no cover
        raise ProviderError("yfinance non installato: pip install -e '.[unofficial]'") from exc
    t = yf.Ticker(symbol)
    try:
        if hasattr(t, "get_news"):
            return list(t.get_news(count=count))
        return list(t.news or [])  # pragma: no cover - versioni vecchie
    except Exception as exc:  # la libreria solleva eccezioni di tipo vario
        raise ProviderError(f"yahoo_news: {exc}") from exc


def _when(value: Any) -> datetime:
    if isinstance(value, int | float):
        return datetime.fromtimestamp(value, UTC)
    if isinstance(value, str) and value:
        d = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if d.tzinfo is None:
            raise ValueError("ora senza fuso orario")
        return d
    raise ValueError("ora di pubblicazione mancante")


def _url(v: Any) -> str:
    if isinstance(v, dict):
        return str(v.get("url") or "")
    return str(v or "")


def normalize_article(art: dict[str, Any]) -> dict[str, Any]:
    """Campi comuni ai due formati di yfinance."""
    c = art.get("content")
    if isinstance(c, dict):
        provider = c.get("provider") or {}
        return {
            "id": art.get("id") or c.get("id"),
            "title": c.get("title"),
            "summary": c.get("summary") or c.get("description") or "",
            "when": c.get("pubDate") or c.get("displayTime"),
            "publisher": provider.get("displayName") if isinstance(provider, dict) else "",
            "url": _url(c.get("canonicalUrl")) or _url(c.get("clickThroughUrl")),
            "type": c.get("contentType") or "",
        }
    return {
        "id": art.get("uuid") or art.get("id"),
        "title": art.get("title"),
        "summary": art.get("summary") or "",
        "when": art.get("providerPublishTime"),
        "publisher": art.get("publisher") or "",
        "url": art.get("link") or "",
        "type": art.get("type") or "",
    }


def parse_news(
    articles: list[dict[str, Any]], instrument: str, symbol: str, retrieved_at: datetime
) -> NewsResult:
    out = NewsResult()
    for art in articles:
        try:
            if not isinstance(art, dict):
                raise ValueError("articolo non e' un oggetto")
            a = normalize_article(art)
            if not a["id"]:
                raise ValueError("id mancante")
            when = _when(a["when"])
            kind = str(a["type"]).upper()
            if kind == "VIDEO":
                continue  # i video non hanno testo da analizzare
            out.items.append(
                NewsItem(
                    instrument=instrument,
                    kind=NewsKind.NEWS,
                    published_at=when,
                    headline=str(a["title"] or ""),
                    summary=str(a["summary"] or ""),
                    url=str(a["url"]),
                    publisher=str(a["publisher"] or ""),
                    categories=[f"yahoo:{kind}"] if kind else [],
                    provenance=Provenance(
                        source_id=INFO.source_id,
                        source_ref=str(a["id"]),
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


class YahooNewsAdapter:
    def __init__(self, news_fn: NewsFn = _yfinance_news, clock: Clock = utcnow, count: int = 50):
        self._news = news_fn
        self._clock = clock
        self._count = count
        self._limiter = RateLimiter(INFO.max_requests_per_second)

    @property
    def info(self) -> ProviderInfo:
        return INFO

    def news(self, symbol: str, instrument: str | None = None) -> NewsResult:
        self._limiter.acquire()
        articles = self._news(symbol, self._count)
        return parse_news(articles, instrument or symbol.upper(), symbol, self._clock())
