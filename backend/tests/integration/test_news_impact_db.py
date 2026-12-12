"""Peso dei comunicati sul prezzo, sul database reale (ADR 0036)."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal

import numpy as np
import pytest
from fastapi.testclient import TestClient

from iip.analysis.news_impact import impact_overview, impact_report
from iip.api import main
from iip.core.periods import NEW_YORK
from iip.core.provenance import Nature, Provenance
from iip.core.watchlist import Watchlist
from iip.dal.adapters import sec_filings
from iip.dal.models import PriceAdjustment, PriceBar
from iip.dal.news import NewsItem, NewsKind
from iip.db.repository import Repository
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
                "sources": {"tiingo": "AAPL"},
                "subject": "CIK0000320193",
                "benchmark": "SPY",
            },
            {"id": "SPY", "currency": "USD", "sources": {"tiingo": "SPY"}},
        ]
    }
)


def _bar(inst: str, d: date, close: float) -> PriceBar:
    return PriceBar(
        instrument=inst,
        trade_date=d,
        open=None,
        high=None,
        low=None,
        close=Decimal(str(round(close, 4))),
        volume=Decimal(1_000_000),
        currency="USD",
        adjustment=PriceAdjustment.RAW,
        provenance=Provenance(
            source_id="tiingo",
            source_ref="t",
            nature=Nature.OBSERVED,
            known_at=datetime.combine(d, time(23, 0), UTC),
            retrieved_at=NOW,
        ),
    )


@pytest.fixture
def loaded(repo: Repository) -> Repository:
    repo.upsert_source(sec_filings.INFO)
    rng = np.random.default_rng(3)
    days = []
    d = date(2023, 6, 1)
    while d <= date(2026, 12, 11):
        if d.weekday() < 5:
            days.append(d)
        d += timedelta(days=1)
    m = rng.normal(0.0004, 0.01, len(days))
    s = 1.1 * m + rng.normal(0, 0.008, len(days))
    news = []
    for k, i in enumerate(range(320, len(days) - 25, 60)):
        sign = 1 if k % 2 else -1
        s[i] += sign * 0.06
        # 8-K dei risultati la sera prima, dopo la chiusura: reazione nella seduta i.
        when = datetime.combine(days[i - 1], time(16, 30), NEW_YORK)
        news.append(
            NewsItem(
                instrument="AAPL",
                kind=NewsKind.OFFICIAL,
                published_at=when,
                headline="8-K: risultati e situazione finanziaria",
                categories=["8-K:2.02", "8-K:9.01"],
                provenance=Provenance(
                    source_id="sec_filings",
                    source_ref=f"8-K {k}",
                    nature=Nature.OFFICIAL,
                    known_at=when,
                    retrieved_at=NOW,
                ),
            )
        )
    pa, pm = 100.0, 400.0
    bars = []
    for d, ra, rm in zip(days, s, m, strict=True):
        pa *= 1 + ra
        pm *= 1 + rm
        bars += [_bar("AAPL", d, pa), _bar("SPY", d, pm)]
    repo.add_bars(bars, "single_source")
    repo.add_news(news)
    return repo


def test_report_and_overview(loaded: Repository) -> None:
    r = impact_report(loaded, WL, "AAPL", NOW, years=4)
    res = r["per_argomento"]["risultati"]
    assert res["eventi"] >= 5 and res["peso_significativo"]
    assert res["movimento_medio"] == pytest.approx(0.06, abs=0.02)
    assert r["per_argomento"]["tutti"]["eventi"] == res["eventi"]
    assert r["eventi_recenti"][0]["argomento_nome"] == "Risultati"
    assert r["indice"] == "SPY" and r["conteggi"]["comunicati"] >= 5
    assert any("volte un giorno normale" in line for line in r["lettura"])
    assert r["quota_varianza_anomala"] > r["quota_sedute_con_comunicati"]
    # Alla data di un anno fa i comunicati successivi non esistono.
    past = impact_report(loaded, WL, "AAPL", datetime(2025, 12, 1, tzinfo=UTC), years=4)
    assert past["per_argomento"]["risultati"]["eventi"] < res["eventi"]
    with pytest.raises(LookupError):
        impact_report(loaded, WL, "XXX", NOW)
    with pytest.raises(ValueError):
        impact_report(loaded, WL, "SPY", NOW)
    ov = impact_overview(loaded, WL, NOW, lambda: NOW, years=4)
    assert [t["instrument"] for t in ov["titoli"]] == ["AAPL"] and ov["calc_run_id"]
    assert ov["titoli"][0]["risultati"]["peso_significativo"]
    assert loaded.calc_run(ov["calc_run_id"]).model_name == "impatto_notizie"


@pytest.fixture
def client(loaded: Repository) -> Iterator[TestClient]:
    main.app.dependency_overrides = {
        main.get_session: lambda: loaded.s,
        main.get_watchlist: lambda: WL,
    }
    original = main.now
    main.now = lambda: NOW
    yield TestClient(main.app)
    main.now = original
    main.app.dependency_overrides = {}


def test_api(client: TestClient) -> None:
    r = client.get("/api/v1/instruments/AAPL/news-impact", params={"years": 4})
    assert r.status_code == 200 and r.json()["per_argomento"]["risultati"]["eventi"] >= 5
    assert client.get("/api/v1/instruments/SPY/news-impact").status_code == 422
    assert client.get("/api/v1/instruments/XXX/news-impact").status_code == 404
    ov = client.get("/api/v1/news/impact", params={"years": 4}).json()
    assert "calc_run_id" not in ov and ov["titoli"][0]["instrument"] == "AAPL"
