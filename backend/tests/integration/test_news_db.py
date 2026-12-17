"""Notizie sul database reale (ADR 0035): salvataggio senza doppioni, vista as-of, job, API."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from iip.analysis.news import news_status, news_view
from iip.api import main
from iip.core.periods import NEW_YORK
from iip.core.provenance import Nature, Provenance
from iip.core.watchlist import Watchlist
from iip.dal.adapters import finnhub, sec_filings, yahoo_news
from iip.dal.contracts import ProviderError
from iip.dal.models import PriceAdjustment, PriceBar
from iip.dal.news import NewsItem, NewsKind, NewsResult
from iip.db.repository import Repository
from iip.jobs.news import NewsSources, ingest_news
from tests.integration.conftest import URL

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not URL, reason="IIP_TEST_DATABASE_URL non impostata"),
]

NOW = datetime(2026, 12, 12, 22, 0, tzinfo=UTC)
WL = Watchlist.model_validate(
    {
        "instruments": [
            {
                "id": "AAPL",
                "currency": "USD",
                "sources": {"tiingo": "AAPL", "yfinance": "AAPL"},
                "subject": "CIK0000320193",
            },
            {"id": "SPY", "currency": "USD", "sources": {"tiingo": "SPY"}},
        ]
    }
)


def news(
    headline: str,
    when: datetime,
    source: str,
    ref: str,
    kind: NewsKind = NewsKind.NEWS,
    categories: list[str] | None = None,
    retrieved: datetime = NOW,
) -> NewsItem:
    return NewsItem(
        instrument="AAPL",
        kind=kind,
        published_at=when,
        headline=headline,
        publisher="Reuters" if kind is NewsKind.NEWS else "SEC EDGAR",
        categories=categories or [],
        provenance=Provenance(
            source_id=source,
            source_ref=ref,
            nature=Nature.OFFICIAL if kind is NewsKind.OFFICIAL else Nature.OBSERVED,
            known_at=when,
            retrieved_at=retrieved,
        ),
    )


@pytest.fixture
def nrepo(repo: Repository) -> Repository:
    for info in (sec_filings.INFO, finnhub.INFO, yahoo_news.INFO):
        repo.upsert_source(info)
    bars = []
    d = date(2026, 11, 2)
    while d <= date(2026, 12, 11):
        if d.weekday() < 5:
            bars.append(
                PriceBar(
                    instrument="AAPL",
                    trade_date=d,
                    open=None,
                    high=None,
                    low=None,
                    close=Decimal("200"),
                    volume=None,
                    currency="USD",
                    adjustment=PriceAdjustment.RAW,
                    provenance=Provenance(
                        source_id="tiingo",
                        source_ref="t",
                        nature=Nature.OBSERVED,
                        known_at=datetime.combine(d, datetime.min.time(), UTC)
                        + timedelta(hours=23),
                        retrieved_at=NOW,
                    ),
                )
            )
        d += timedelta(days=1)
    repo.add_bars(bars, "single_source")
    return repo


EARN = datetime(2026, 12, 3, 16, 30, tzinfo=NEW_YORK)


def test_add_news_and_view(nrepo: Repository) -> None:
    items = [
        news("8-K: risultati", EARN, "sec_filings", "8-K 1", NewsKind.OFFICIAL, ["8-K:2.02"]),
        news("Apple beats estimates on iPhone sales", EARN + timedelta(minutes=5), "finnhub", "11"),
        news(
            "Apple beats estimates on iPhone sales - Reuters",
            EARN + timedelta(hours=1),
            "yahoo_news",
            "y1",
        ),
        news("Apple names new CFO", datetime(2026, 12, 8, 9, 0, tzinfo=NEW_YORK), "finnhub", "12"),
    ]
    assert nrepo.add_news(items + items[:1]) == 4
    assert nrepo.add_news(items) == 0  # gia' salvate
    assert nrepo.news_last_published("AAPL", "finnhub") == items[3].published_at
    assert nrepo.news_counts()["AAPL"]["finnhub"]["notizie"] == 2

    v = news_view(nrepo, WL, "AAPL", NOW, days=30)
    assert v["riepilogo"]["notizie"] == 4 and v["riepilogo"]["storie"] == 3
    cfo, rumor, earn = v["storie"]
    assert earn["tipo"] == "ufficiale" and earn["argomento"] == "risultati"
    # 8-K alle 16:30 di New York: il prezzo reagisce alla seduta successiva.
    assert earn["seduta_reazione"] == "2026-12-04" and earn["momento"] == "dopo_chiusura"
    assert rumor["fonti"] == ["finnhub", "yahoo_news"] and len(rumor["altre_versioni"]) == 1
    assert cfo["momento"] == "prima_apertura" and cfo["seduta_reazione"] == "2026-12-08"
    assert cfo["argomento"] == "da_classificare"

    # Vista "alla data": il 5 dicembre la nomina del CFO non era ancora nota.
    past = news_view(nrepo, WL, "AAPL", datetime(2026, 12, 5, 23, 0, tzinfo=UTC), days=30)
    assert past["riepilogo"]["notizie"] == 3
    with pytest.raises(LookupError):
        news_view(nrepo, WL, "XXX", NOW)
    st = news_status(nrepo, WL)
    assert [r["instrument"] for r in st["titoli"]] == ["AAPL"] and st["titoli"][0]["totale"] == 4


def test_append_only(nrepo: Repository) -> None:
    nrepo.add_news([news("t", EARN, "finnhub", "1")])
    with pytest.raises(DBAPIError):
        with nrepo.s.begin_nested():
            nrepo.s.execute(text("UPDATE news_item SET headline = 'x'"))


class FakeSec:
    def __init__(self) -> None:
        self.calls: list[tuple[date | None, bool]] = []

    def news(
        self, cik: str, instrument: str, since: date | None = None, history: bool = False
    ) -> NewsResult:
        self.calls.append((since, history))
        return NewsResult(
            items=[news("8-K", EARN, "sec_filings", "8-K 9", NewsKind.OFFICIAL, ["8-K:2.02"])]
        )


class FakeFinnhub:
    def __init__(self, fail: bool = False) -> None:
        self.windows: list[tuple[date, date]] = []
        self.fail = fail

    def news(
        self, symbol: str, start: date, end: date, instrument: str | None = None
    ) -> NewsResult:
        self.windows.append((start, end))
        if self.fail and len(self.windows) > 2:
            raise ProviderError("finnhub: HTTP 429")
        when = datetime.combine(end, datetime.min.time(), UTC) + timedelta(hours=15)
        return NewsResult(items=[news(f"n {start}", when, "finnhub", f"f{start}")])


class BrokenYahoo:
    def news(self, symbol: str, instrument: str | None = None) -> NewsResult:
        raise ProviderError("yahoo_news: giu'")


def test_ingest(nrepo: Repository) -> None:
    sec, fh = FakeSec(), FakeFinnhub()
    out = ingest_news(nrepo, WL, NewsSources(sec, fh, BrokenYahoo()), lambda: NOW)
    assert out["nuove"]["sec_filings"] == 1 and out["nuove"]["finnhub"] == len(fh.windows)
    assert out["errori"] == 1 and "errore" in out["titoli"]["AAPL"]["yahoo"]
    assert list(out["titoli"]) == ["AAPL"]  # SPY e' un ETF: niente notizie
    assert sec.calls == [(None, False)] and fh.windows[0][0] == date(2025, 12, 12)
    # Seconda volta: solo gli ultimi giorni, con un po' di sovrapposizione.
    fh2 = FakeFinnhub()
    ingest_news(nrepo, WL, NewsSources(sec, fh2), lambda: NOW)
    assert sec.calls[-1] == (date(2026, 11, 30), False)
    assert fh2.windows == [(date(2026, 12, 9), date(2026, 12, 12))]
    # Storico SEC esplicito.
    ingest_news(nrepo, WL, NewsSources(sec), lambda: NOW, sec_history_since=date(2010, 1, 1))
    assert sec.calls[-1] == (date(2010, 1, 1), True)


def test_ingest_keeps_partial_finnhub(repo: Repository) -> None:
    for info in (sec_filings.INFO, finnhub.INFO, yahoo_news.INFO):
        repo.upsert_source(info)
    out = ingest_news(repo, WL, NewsSources(finnhub=FakeFinnhub(fail=True)), lambda: NOW)
    rep = out["titoli"]["AAPL"]["finnhub"]
    assert rep["nuove"] == 2 and "429" in rep["errore"] and out["errori"] == 1


@pytest.fixture
def client(nrepo: Repository) -> Iterator[TestClient]:
    main.app.dependency_overrides = {
        main.get_session: lambda: nrepo.s,
        main.get_watchlist: lambda: WL,
    }
    original = main.now
    main.now = lambda: NOW
    yield TestClient(main.app)
    main.now = original
    main.app.dependency_overrides = {}


def test_api(client: TestClient, nrepo: Repository) -> None:
    nrepo.add_news(
        [news("8-K: risultati", EARN, "sec_filings", "8-K 1", NewsKind.OFFICIAL, ["8-K:2.02"])]
    )
    r = client.get("/api/v1/instruments/AAPL/news", params={"days": 30})
    assert r.status_code == 200 and r.json()["storie"][0]["argomento_nome"] == "Risultati"
    assert client.get("/api/v1/instruments/XXX/news").status_code == 404
    assert client.get("/api/v1/news/status").json()["titoli"][0]["totale"] == 1


def test_red_flags(client: TestClient, nrepo: Repository) -> None:
    """Campanelli d'allarme dai depositi SEC salvati (ADR 0067)."""
    from iip.analysis.red_flags import red_flag_alerts, red_flags_view

    assert red_flags_view(nrepo, WL, "AAPL", NOW)["livello"] == "non_valutabile"
    late = datetime(2026, 12, 3, 17, 0, tzinfo=NEW_YORK)
    old = datetime(2018, 5, 2, 9, 0, tzinfo=NEW_YORK)
    nrepo.add_news(
        [
            news("NT", late, "sec_filings", "NT 10-K 1", NewsKind.OFFICIAL, ["NT 10-K"]),
            news("rev", old, "sec_filings", "8-K 2", NewsKind.OFFICIAL, ["8-K:4.01"]),
            news("ris", EARN, "sec_filings", "8-K 3", NewsKind.OFFICIAL, ["8-K:2.02"]),
            news("x", late, "finnhub", "f1", categories=["NT 10-K"]),  # non ufficiale
        ]
    )
    v = red_flags_view(nrepo, WL, "AAPL", NOW)
    assert v["livello"] == "rosso" and v["depositi_letti"] == 3
    assert [c["codice"] for c in v["campanelli"]] == ["NT 10-K", "4.01"]
    # vista nel passato: il ritardo non era ancora noto
    past = red_flags_view(nrepo, WL, "AAPL", datetime(2026, 12, 1, tzinfo=UTC))
    assert past["livello"] == "verde"
    alerts = red_flag_alerts(nrepo, WL, NOW)
    assert [a.ref for a in alerts] == ["campanello:AAPL:NT 10-K:2026-12-03"]
    r = client.get("/api/v1/instruments/AAPL/red-flags")
    assert r.status_code == 200 and r.json()["livello"] == "rosso"
    assert client.get("/api/v1/instruments/XXX/red-flags").status_code == 404
