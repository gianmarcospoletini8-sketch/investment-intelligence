"""Download delle notizie per i titoli della watchlist (ADR 0035).

Tre fonti, ognuna indipendente (un errore su una non ferma le altre):

- SEC EDGAR 8-K/6-K per i titoli con un CIK (USA, e gli europei che depositano alla SEC);
- Finnhub per i titoli USA, se c'e' la chiave gratuita (circa un anno di storico);
- Yahoo per tutti i titoli (solo le ultime notizie: l'archivio cresce ogni notte).

Gli ETF e gli strumenti solo di riferimento sono esclusi: le notizie servono a misurare il
peso degli eventi aziendali sul prezzo.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any, Protocol

from iip.core.watchlist import WatchedInstrument, Watchlist
from iip.dal.contracts import ProviderError
from iip.dal.models import Quarantined
from iip.dal.news import EarningsDate, NewsResult
from iip.db.repository import Repository

# Prima volta: quanto indietro chiedere a Finnhub (il piano gratuito arriva a circa un anno).
FINNHUB_FIRST_DAYS = 365
# Dopo: si richiedono anche gli ultimi giorni gia' visti (articoli arrivati in ritardo).
OVERLAP_DAYS = 3
# Finnhub: la prima volta si chiede un mese per richiesta (poi la finestra si divide da se').
FINNHUB_CHUNK_DAYS = 31


class SecNews(Protocol):
    def news(
        self, cik: str, instrument: str, since: date | None = None, history: bool = False
    ) -> NewsResult: ...


class FinnhubNews(Protocol):
    def news(
        self, symbol: str, start: date, end: date, instrument: str | None = None
    ) -> NewsResult: ...


class FinnhubEarnings(Protocol):
    def earnings(
        self, start: date, end: date, symbols: dict[str, str]
    ) -> tuple[list[EarningsDate], list[Quarantined]]: ...


# Calendario dei risultati: quanti giorni avanti si guarda (ADR 0052).
EARNINGS_AHEAD_DAYS = 45


class YahooNews(Protocol):
    def news(self, symbol: str, instrument: str | None = None) -> NewsResult: ...


@dataclass
class NewsSources:
    sec: SecNews | None = None
    finnhub: FinnhubNews | None = None
    yahoo: YahooNews | None = None


def news_targets(wl: Watchlist, only: list[str] | None = None) -> list[WatchedInstrument]:
    """Titoli (con emittente) della watchlist, non gli ETF ne' i riferimenti."""
    wanted = {x.upper() for x in only} if only else None
    return [
        i
        for i in wl.instruments
        if i.subject and not i.riferimento and (wanted is None or i.id.upper() in wanted)
    ]


def sec_cik(item: WatchedInstrument) -> str | None:
    if item.sec_cik:
        return item.sec_cik
    if item.subject and item.subject.startswith("CIK"):
        return item.subject
    return None


def finnhub_symbol(item: WatchedInstrument) -> str | None:
    """Il piano gratuito copre le societa' nordamericane: solo i titoli in dollari."""
    if item.currency != "USD":
        return None
    return item.sources.get("tiingo") or item.sources.get("yfinance") or item.id


def _chunks(start: date, end: date, days: int) -> list[tuple[date, date]]:
    out = []
    a = start
    while a <= end:
        b = min(end, a + timedelta(days=days - 1))
        out.append((a, b))
        a = b + timedelta(days=1)
    return out


def _save(repo: Repository, res: NewsResult) -> dict[str, Any]:
    out: dict[str, Any] = {"nuove": repo.add_news(res.items), "lette": len(res.items)}
    if res.quarantined:
        out["scartate"] = repo.quarantine(res.quarantined)
    if res.notes:
        out["note"] = res.notes
    return out


def ingest_news(
    repo: Repository,
    wl: Watchlist,
    sources: NewsSources,
    now: Callable[[], datetime],
    only: list[str] | None = None,
    sec_history_since: date | None = None,
    progress: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    """Scarica e salva le notizie nuove. Con ``sec_history_since`` legge anche gli 8-K
    piu' vecchi fino a quella data (comando ``iip notizie --storico``)."""
    today = now().date()
    per_item: dict[str, dict[str, Any]] = {}
    totals = {"sec_filings": 0, "finnhub": 0, "yahoo_news": 0}
    errors = 0
    for item in news_targets(wl, only):
        rep: dict[str, Any] = {}
        cik = sec_cik(item)
        if sources.sec is not None and cik:
            last = repo.news_last_published(item.id, "sec_filings")
            since = sec_history_since
            if since is None and last is not None:
                since = last.date() - timedelta(days=OVERLAP_DAYS)
            try:
                res = sources.sec.news(cik, item.id, since, history=sec_history_since is not None)
                rep["sec"] = _save(repo, res)
                totals["sec_filings"] += rep["sec"]["nuove"]
            except ProviderError as exc:
                rep["sec"] = {"errore": str(exc)}
                errors += 1
        symbol = finnhub_symbol(item)
        if sources.finnhub is not None and symbol:
            last = repo.news_last_published(item.id, "finnhub")
            start = (
                today - timedelta(days=FINNHUB_FIRST_DAYS)
                if last is None
                else last.date() - timedelta(days=OVERLAP_DAYS)
            )
            res = NewsResult()
            try:
                for a, b in _chunks(start, today, FINNHUB_CHUNK_DAYS):
                    res.extend(sources.finnhub.news(symbol, a, b, item.id))
                rep["finnhub"] = _save(repo, res)
                totals["finnhub"] += rep["finnhub"]["nuove"]
            except ProviderError as exc:
                # Quello gia' letto si salva comunque: la volta dopo riparte da li'.
                rep["finnhub"] = _save(repo, res) | {"errore": str(exc)}
                totals["finnhub"] += rep["finnhub"]["nuove"]
                errors += 1
        ysym = item.sources.get("yfinance")
        if sources.yahoo is not None and ysym:
            try:
                rep["yahoo"] = _save(repo, sources.yahoo.news(ysym, item.id))
                totals["yahoo_news"] += rep["yahoo"]["nuove"]
            except ProviderError as exc:
                rep["yahoo"] = {"errore": str(exc)}
                errors += 1
        per_item[item.id] = rep
        if progress is not None:
            progress(f"{item.id}: {_line(rep)}")
    return {"nuove": totals, "errori": errors, "titoli": per_item}


def ingest_earnings(
    repo: Repository,
    wl: Watchlist,
    source: FinnhubEarnings,
    now: Callable[[], datetime],
    only: list[str] | None = None,
) -> dict[str, Any]:
    """Date dei prossimi risultati dei titoli USA (una richiesta per tutti, ADR 0052)."""
    symbols = {}
    for item in news_targets(wl, only):
        sym = finnhub_symbol(item)
        if sym:
            symbols[sym.upper()] = item.id
    if not symbols:
        return {"date": 0, "titoli": 0}
    today = now().date()
    try:
        rows, bad = source.earnings(today, today + timedelta(days=EARNINGS_AHEAD_DAYS), symbols)
    except ProviderError as exc:
        return {"errore": str(exc)}
    out: dict[str, Any] = {
        "date": repo.add_earnings_dates(rows),
        "titoli": len({r.instrument for r in rows}),
    }
    if bad:
        out["scartate"] = repo.quarantine(bad)
    return out


def _line(rep: dict[str, Any]) -> str:
    parts = []
    for src, r in rep.items():
        if "errore" in r:
            parts.append(f"{src} errore ({r['errore'][:80]})")
        else:
            parts.append(f"{src} +{r['nuove']}")
    return ", ".join(parts) or "nessuna fonte"
