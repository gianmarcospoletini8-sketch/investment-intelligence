"""Notizie per titolo (ADR 0035): adattatori, argomenti, doppioni, seduta di reazione."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from typing import Any

import httpx
import pytest
import respx

from iip.core.periods import NEW_YORK
from iip.core.provenance import Nature, Provenance
from iip.core.watchlist import Watchlist
from iip.dal.adapters import finnhub, sec_filings, yahoo_news
from iip.dal.contracts import ProviderError
from iip.dal.http import SourceClient
from iip.dal.news import NewsItem, NewsKind, NewsResult
from iip.engines.news.dedup import group_stories, words
from iip.engines.news.sessions import EU, US, Timing, reaction_session
from iip.engines.news.topics import main_topic, official_topics
from iip.jobs import news as jobs_news

NOW = datetime(2026, 12, 12, 22, 0, tzinfo=UTC)


def clock() -> datetime:
    return NOW


def fast(source_id: str, **kw: Any) -> SourceClient:
    return SourceClient(source_id, 1000.0, sleep=lambda _: None, **kw)


def block(**cols: list[Any]) -> dict[str, list[Any]]:
    return cols


SEC_BLOCK = block(
    accessionNumber=["0000320193-26-000101", "0000320193-26-000100", "0000320193-26-000090", ""],
    filingDate=["2026-10-30", "2026-10-20", "2026-09-01", "2026-08-01"],
    acceptanceDateTime=[
        "2026-10-30T16:30:45.000Z",
        "2026-10-20T08:05:00.000Z",
        "",
        "2026-08-01T10:00:00.000Z",
    ],
    form=["8-K", "10-Q", "8-K/A", "8-K"],
    items=["2.02,9.01", "", "5.02", "8.01"],
    primaryDocument=["aapl-20261030.htm", "q.htm", "a.htm", "x.htm"],
    primaryDocDescription=["8-K", "10-Q", "AMENDMENT", "8-K"],
)


class TestSecFilings:
    def test_parse_8k(self) -> None:
        res = sec_filings.parse_filings_block(SEC_BLOCK, 320193, "AAPL", NOW)
        assert [n.provenance.source_ref for n in res.items] == [
            "8-K 0000320193-26-000101",
            "8-K/A 0000320193-26-000090",
        ]
        first = res.items[0]
        # L'orario EDGAR con la 'Z' e' l'ora di New York: 16:30 = dopo la chiusura.
        assert first.published_at == datetime(2026, 10, 30, 16, 30, 45, tzinfo=NEW_YORK)
        assert not first.provenance.known_at_is_estimated
        assert first.provenance.nature is Nature.OFFICIAL and first.kind is NewsKind.OFFICIAL
        assert first.headline == "8-K: risultati e situazione finanziaria"
        assert first.categories == ["8-K:2.02", "8-K:9.01"]
        assert first.url.endswith("/320193/000032019326000101/aapl-20261030.htm")
        amended = res.items[1]
        assert amended.provenance.known_at_is_estimated  # senza orario: inizio del giorno
        assert amended.headline.endswith("(rettifica)") and amended.summary == "AMENDMENT"
        # Deposito senza numero: in quarantena, non scartato in silenzio.
        assert len(res.quarantined) == 1 and "numero" in res.quarantined[0].reason

    def test_since_and_6k(self) -> None:
        res = sec_filings.parse_filings_block(SEC_BLOCK, 320193, "AAPL", NOW, date(2026, 10, 1))
        assert len(res.items) == 1
        six = block(
            accessionNumber=["1"],
            filingDate=["2026-11-02"],
            acceptanceDateTime=["2026-11-02T06:01:00.000Z"],
            form=["6-K"],
            items=[""],
        )
        n = sec_filings.parse_filings_block(six, 879764, "TTE", NOW).items[0]
        assert n.headline.startswith("Comunicato") and n.categories == ["6-K"]
        assert official_topics(n.categories) == ["comunicazione"]

    def test_older_files(self) -> None:
        payload = {
            "filings": {
                "files": [
                    {"name": "a.json", "filingFrom": "2015-01-01", "filingTo": "2019-12-31"},
                    {"name": "b.json", "filingFrom": "2004-01-01", "filingTo": "2014-12-31"},
                ]
            }
        }
        assert sec_filings.older_files(payload, date(2016, 1, 1)) == ["a.json"]
        assert sec_filings.older_files(payload, None) == ["a.json", "b.json"]

    @respx.mock
    def test_adapter_reads_history_pages(self) -> None:
        recent = {"filings": {"recent": SEC_BLOCK, "files": [{"name": "old.json"}]}}
        older = block(
            accessionNumber=["0000320193-10-000001"],
            filingDate=["2010-01-25"],
            acceptanceDateTime=["2010-01-25T16:31:00.000Z"],
            form=["8-K"],
            items=["2.02,9.01"],
        )
        respx.get("https://data.sec.gov/submissions/CIK0000320193.json").mock(
            return_value=httpx.Response(200, json=recent)
        )
        respx.get("https://data.sec.gov/submissions/old.json").mock(
            return_value=httpx.Response(200, json=older)
        )
        a = sec_filings.SecFilingsAdapter("Test test@example.com", fast("sec_filings"), clock)
        assert len(a.news("CIK0000320193", "AAPL").items) == 2
        assert len(a.news("CIK0000320193", "AAPL", history=True).items) == 3

    def test_needs_contact(self) -> None:
        with pytest.raises(ValueError):
            sec_filings.SecFilingsAdapter("senza contatto")


def art(i: int, ts: int, title: str = "Apple beats estimates on iPhone sales") -> dict[str, Any]:
    return {
        "category": "company",
        "datetime": ts,
        "headline": title,
        "id": i,
        "source": "Reuters",
        "summary": "riassunto",
        "url": f"https://example.test/{i}",
        "related": "AAPL",
    }


class TestFinnhub:
    def test_parse(self) -> None:
        payload = [art(1, 1_790_000_000), {"id": 2, "headline": "senza ora"}, art(3, 0)]
        res = finnhub.parse_company_news(payload, "AAPL", "AAPL", NOW)
        assert len(res.items) == 1 and len(res.quarantined) == 2
        n = res.items[0]
        assert n.published_at == datetime.fromtimestamp(1_790_000_000, UTC)
        assert n.provenance.nature is Nature.OBSERVED and n.categories == ["finnhub:company"]
        with pytest.raises(ProviderError):
            finnhub.parse_company_news({"error": "x"}, "AAPL", "AAPL", NOW)

    @respx.mock
    def test_window_split_and_header(self) -> None:
        calls: list[tuple[str, str]] = []

        def handler(request: httpx.Request) -> httpx.Response:
            assert request.headers["X-Finnhub-Token"] == "k"
            assert "token" not in str(request.url)  # la chiave non va nell'indirizzo
            a, b = request.url.params["from"], request.url.params["to"]
            calls.append((a, b))
            n = 250 if a != b and (a, b) == ("2026-11-01", "2026-11-04") else 3
            base = int(datetime.fromisoformat(a).replace(tzinfo=UTC).timestamp())
            return httpx.Response(200, json=[art(hash((a, k)), base + k) for k in range(n)])

        respx.get(finnhub.URL).mock(side_effect=handler)
        a = finnhub.FinnhubAdapter("k", fast("finnhub", headers={"X-Finnhub-Token": "k"}), clock)
        res = a.news("AAPL", date(2026, 11, 1), date(2026, 11, 4))
        assert calls[0] == ("2026-11-01", "2026-11-04")
        assert ("2026-11-01", "2026-11-02") in calls and ("2026-11-03", "2026-11-04") in calls
        assert len(res.items) == 6 and not res.notes

    def test_needs_key(self) -> None:
        with pytest.raises(ValueError):
            finnhub.FinnhubAdapter("")


class TestYahooNews:
    def test_both_formats(self) -> None:
        new = {
            "id": "abc",
            "content": {
                "title": "ENI, nuovo giacimento",
                "pubDate": "2026-12-10T07:15:00Z",
                "provider": {"displayName": "Reuters"},
                "canonicalUrl": {"url": "https://example.test/eni"},
                "summary": "s",
                "contentType": "STORY",
            },
        }
        old = {
            "uuid": "x1",
            "title": "Old style",
            "publisher": "AP",
            "link": "https://example.test/old",
            "providerPublishTime": 1_790_000_000,
            "type": "STORY",
        }
        video = {"id": "v", "content": {"title": "v", "pubDate": "2026-12-10T07:15:00Z"}}
        video["content"]["contentType"] = "VIDEO"  # type: ignore[index]
        res = yahoo_news.parse_news([new, old, video, {"id": "z"}], "ENI", "ENI.MI", NOW)
        assert [n.provenance.source_ref for n in res.items] == ["abc", "x1"]
        assert res.items[0].publisher == "Reuters" and res.items[0].url.endswith("/eni")
        assert res.items[0].published_at == datetime(2026, 12, 10, 7, 15, tzinfo=UTC)
        assert len(res.quarantined) == 1  # senza ora

    def test_adapter(self) -> None:
        a = yahoo_news.YahooNewsAdapter(lambda s, c: [], clock)
        assert a.news("ENI.MI", "ENI").items == []


def item(
    headline: str,
    when: datetime,
    source: str = "finnhub",
    ref: str | None = None,
    kind: NewsKind = NewsKind.NEWS,
    url: str = "",
    categories: list[str] | None = None,
) -> NewsItem:
    return NewsItem(
        instrument="AAPL",
        kind=kind,
        published_at=when,
        headline=headline,
        url=url,
        publisher="P",
        categories=categories or [],
        provenance=Provenance(
            source_id=source,
            source_ref=ref or f"{source}-{headline}-{when.isoformat()}",
            nature=Nature.OFFICIAL if kind is NewsKind.OFFICIAL else Nature.OBSERVED,
            known_at=when,
            retrieved_at=NOW,
        ),
    )


def test_news_item_checks() -> None:
    with pytest.raises(ValueError):
        item("   ", NOW)
    with pytest.raises(ValueError):
        item("dopo il download", NOW + timedelta(hours=1))
    assert item("  due   spazi ", NOW).headline == "due spazi"


class TestTopics:
    def test_official(self) -> None:
        assert official_topics(["8-K:5.02", "8-K:2.02", "8-K:9.01"]) == ["risultati", "dirigenti"]
        assert official_topics(["8-K:9.01"]) == ["altro"]
        assert official_topics(["finnhub:company"]) == []
        n = item("x", NOW, categories=["8-K:1.01"], kind=NewsKind.OFFICIAL, source="sec")
        assert main_topic(n) == "accordi"
        assert main_topic(item("titolo", NOW)) == "da_classificare"


class TestDedup:
    def test_words(self) -> None:
        assert words("Apple beats estimates - Reuters") == frozenset(
            {"apple", "beats", "estimates"}
        )
        assert "2.5" in words("Revenue up 2.5% in Q3")

    def test_groups_same_story(self) -> None:
        t = datetime(2026, 12, 5, 14, 0, tzinfo=UTC)
        a = item("Apple beats estimates on strong iPhone sales", t, "finnhub")
        b = item(
            "Apple beats estimates on strong iPhone sales - Reuters",
            t + timedelta(hours=2),
            "yahoo_news",
        )
        c = item("Apple faces EU antitrust probe over App Store", t + timedelta(hours=3))
        d = item("Apple beats estimates on strong iPhone sales", t + timedelta(days=3))
        stories = group_stories([d, c, b, a])
        assert len(stories) == 3
        assert stories[-1].items == [a, b] and stories[-1].published_at == t
        assert stories[-1].sources == ["finnhub", "yahoo_news"]

    def test_same_url_and_official(self) -> None:
        t = datetime(2026, 12, 10, 14, 0, tzinfo=UTC)
        a = item("Titolo uno", t, url="https://x/1")
        b = item("Titolo diverso", t + timedelta(hours=1), "yahoo_news", url="https://x/1")
        o1 = item("8-K: risultati", t, "sec_filings", kind=NewsKind.OFFICIAL, ref="1")
        o2 = item("8-K: risultati", t, "sec_filings", kind=NewsKind.OFFICIAL, ref="2")
        stories = group_stories([a, b, o1, o2])
        assert sorted(len(s.items) for s in stories) == [1, 1, 2]
        assert all(s.lead.kind is NewsKind.OFFICIAL for s in stories if len(s.items) == 1)


class TestSessions:
    days = [date(2026, 12, 9), date(2026, 12, 10), date(2026, 12, 11), date(2026, 12, 14)]

    def at(self, d: date, h: int, m: int = 0) -> datetime:
        return datetime(d.year, d.month, d.day, h, m, tzinfo=NEW_YORK)

    def test_us(self) -> None:
        r = reaction_session(self.at(date(2026, 12, 10), 8), self.days, US)
        assert (r.session, r.timing) == (date(2026, 12, 10), Timing.BEFORE_OPEN)
        r = reaction_session(self.at(date(2026, 12, 10), 11), self.days, US)
        assert (r.session, r.timing) == (date(2026, 12, 10), Timing.DURING)
        r = reaction_session(self.at(date(2026, 12, 11), 16, 30), self.days, US)
        assert (r.session, r.timing) == (date(2026, 12, 14), Timing.AFTER_CLOSE)
        r = reaction_session(self.at(date(2026, 12, 12), 12), self.days, US)  # sabato
        assert (r.session, r.timing) == (date(2026, 12, 14), Timing.NO_SESSION)
        r = reaction_session(self.at(date(2026, 12, 14), 17), self.days, US)
        assert r.session is None  # la seduta dopo non c'e' ancora

    def test_eu_uses_frankfurt_time(self) -> None:
        # 12:00 a New York = 18:00 a Francoforte: dopo la chiusura europea.
        r = reaction_session(self.at(date(2026, 12, 10), 12), self.days, EU)
        assert (r.session, r.timing) == (date(2026, 12, 11), Timing.AFTER_CLOSE)
        with pytest.raises(ValueError):
            reaction_session(datetime(2026, 12, 10, 10), self.days, EU)  # noqa: DTZ001


WL = Watchlist.model_validate(
    {
        "instruments": [
            {
                "id": "AAPL",
                "currency": "USD",
                "sources": {"tiingo": "AAPL", "yfinance": "AAPL"},
                "subject": "CIK0000320193",
            },
            {
                "id": "TTE",
                "currency": "EUR",
                "sources": {"yfinance": "TTE.PA"},
                "subject": "LEI:529900S21EQ1BO4ESM68",
                "sec_cik": "CIK0000879764",
            },
            {"id": "SPY", "currency": "USD", "sources": {"yfinance": "SPY"}},
            {
                "id": "QQQ",
                "currency": "USD",
                "sources": {"yfinance": "QQQ"},
                "subject": "X",
                "riferimento": True,
            },
        ]
    }
)


def test_targets_and_symbols() -> None:
    targets = jobs_news.news_targets(WL)
    assert [t.id for t in targets] == ["AAPL", "TTE"]
    assert [t.id for t in jobs_news.news_targets(WL, ["tte"])] == ["TTE"]
    aapl, tte = targets
    assert jobs_news.sec_cik(aapl) == "CIK0000320193" and jobs_news.sec_cik(tte) == "CIK0000879764"
    assert jobs_news.finnhub_symbol(aapl) == "AAPL" and jobs_news.finnhub_symbol(tte) is None
    chunks = jobs_news._chunks(date(2026, 1, 1), date(2026, 3, 5), 31)
    assert chunks[0] == (date(2026, 1, 1), date(2026, 1, 31)) and chunks[-1][1] == date(2026, 3, 5)


def test_news_result_extend() -> None:
    a = NewsResult(notes=["x"])
    a.extend(NewsResult(items=[item("t", NOW)], notes=["y"]))
    assert len(a.items) == 1 and a.notes == ["x", "y"]
