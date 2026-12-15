"""Movimenti anomali, risultati in arrivo, avvisi e notizie della watchlist (ADR 0052)."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from iip.analysis.alerts import run_alerts
from iip.analysis.news_moves import news_alerts, news_feed, news_moves
from iip.api import main
from iip.core.periods import NEW_YORK
from iip.core.provenance import Nature, Provenance
from iip.dal.adapters import finnhub
from iip.dal.models import PriceBar
from iip.dal.news import EarningsDate, NewsItem, NewsKind
from iip.db.repository import Repository
from tests.integration.conftest import URL
from tests.integration.test_news_impact_db import WL, _bar, loaded  # noqa: F401 - fixture

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not URL, reason="IIP_TEST_DATABASE_URL non impostata"),
]

DAY = date(2026, 12, 14)  # lunedi': il titolo sale dell'8% con l'indice fermo
NOW = datetime(2026, 12, 14, 22, 30, tzinfo=UTC)


def _earn(day: date, retrieved: datetime) -> EarningsDate:
    return EarningsDate(
        instrument="AAPL",
        report_date=day,
        hour="amc",
        provenance=Provenance(
            source_id="finnhub",
            source_ref=f"risultati:AAPL:{day.isoformat()}",
            nature=Nature.OBSERVED,
            known_at=retrieved,
            retrieved_at=retrieved,
        ),
    )


def _new_bar(inst: str, close: float) -> PriceBar:
    b = _bar(inst, date(2026, 12, 11), close)
    prov = b.provenance.model_copy(
        update={"known_at": datetime(2026, 12, 14, 22, 0, tzinfo=UTC), "retrieved_at": NOW}
    )
    return b.model_copy(update={"trade_date": DAY, "provenance": prov})


@pytest.fixture
def moved(loaded: Repository) -> Repository:  # noqa: F811
    loaded.upsert_source(finnhub.INFO)
    bars = loaded.bars_as_of("AAPL", date(2026, 12, 11), date(2026, 12, 11), NOW)["tiingo"]
    spy = loaded.bars_as_of("SPY", date(2026, 12, 11), date(2026, 12, 11), NOW)["tiingo"]
    loaded.add_bars(
        [
            _new_bar("AAPL", float(bars[0].close) * 1.08),
            _new_bar("SPY", float(spy[0].close)),
        ],
        "single_source",
    )
    when = datetime(2026, 12, 14, 8, 0, tzinfo=NEW_YORK)
    loaded.add_news(
        [
            NewsItem(
                instrument="AAPL",
                kind=NewsKind.NEWS,
                published_at=when,
                headline="Apple signs huge AI chip deal",
                publisher="Reuters",
                provenance=Provenance(
                    source_id="finnhub",
                    source_ref="deal",
                    nature=Nature.OBSERVED,
                    known_at=when,
                    retrieved_at=NOW,
                ),
            )
        ]
    )
    return loaded


def test_earnings_dates_latest_download_wins(moved: Repository) -> None:
    first = datetime(2026, 12, 10, 22, 0, tzinfo=UTC)
    second = datetime(2026, 12, 13, 22, 0, tzinfo=UTC)
    assert moved.add_earnings_dates([_earn(date(2026, 12, 16), first)]) == 1
    assert moved.add_earnings_dates([_earn(date(2026, 12, 16), first)]) == 0  # stesso giorno
    moved.add_earnings_dates([_earn(date(2026, 12, 18), second)])  # data spostata
    cal = moved.earnings_dates(NOW)
    assert [r.report_date for r in cal["AAPL"]] == [date(2026, 12, 18)]
    # alla data del primo scarico vale la data di allora
    assert moved.earnings_dates(first)["AAPL"][0].report_date == date(2026, 12, 16)


def test_moves_alerts_and_feed(moved: Repository) -> None:
    out = news_moves(moved, WL, "AAPL", NOW, days=30)
    strong = out["movimenti_forti"][0]
    assert strong["seduta"] == DAY.isoformat() and strong["anomalo"]
    assert strong["notizie"][0]["titolo"] == "Apple signs huge AI chip deal"
    # nessuna data annunciata e la stima dai comunicati passati (9 dicembre) e' gia' scaduta
    assert out["prossimi_risultati"] is None
    early = news_moves(moved, WL, "AAPL", datetime(2026, 12, 1, 22, 0, tzinfo=UTC), days=30)
    nxt = early["prossimi_risultati"]
    assert nxt["stima"] and nxt["data"] == "2026-12-09" and nxt["giorni"] == 8

    moved.add_earnings_dates([_earn(date(2026, 12, 17), NOW - timedelta(hours=1))])
    alerts = {a.kind.value: a for a in news_alerts(moved, WL, NOW, NOW)}
    move = alerts["movimento_anomalo"]
    assert move.instrument == "AAPL" and "+8," in move.text and "AI chip deal" in move.text
    earn = alerts["risultati_in_arrivo"]
    assert "17/12/2026 (dopo la chiusura)" in earn.text and "di solito" in earn.text

    res = run_alerts(moved, WL, NOW, lambda: NOW)
    kinds = {a["kind"] for a in res["nuovi"]}
    assert {"movimento_anomalo", "risultati_in_arrivo"} <= kinds
    assert "Risultati in arrivo" in res["messaggio"]

    feed = news_feed(moved, WL, NOW, days=7)
    row = feed["titoli"][0]
    assert row["instrument"] == "AAPL" and row["prossimi_risultati"]["data"] == "2026-12-17"
    assert row["ultimo_movimento"]["seduta"] == DAY.isoformat()


@pytest.fixture
def client(moved: Repository) -> Iterator[TestClient]:
    main.app.dependency_overrides = {
        main.get_session: lambda: moved.s,
        main.get_watchlist: lambda: WL,
    }
    original = main.now
    main.now = lambda: NOW
    yield TestClient(main.app)
    main.now = original
    main.app.dependency_overrides = {}


def test_api(client: TestClient) -> None:
    r = client.get("/api/v1/instruments/AAPL/news-moves", params={"days": 30})
    assert r.status_code == 200 and r.json()["movimenti_forti"]
    assert client.get("/api/v1/instruments/SPY/news-moves").status_code == 422
    assert client.get("/api/v1/instruments/XXX/news-moves").status_code == 404
    assert client.get("/api/v1/news/feed").json()["titoli"][0]["instrument"] == "AAPL"
