"""Insider dai data set trimestrali SEC (ADR 0125)."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from iip.analysis.insider import ingest_insider, quarters_back, view
from iip.api import main
from iip.core.periods import NEW_YORK, next_day_start
from iip.core.watchlist import WatchedInstrument, Watchlist
from iip.dal.adapters import sec_insider
from iip.dal.adapters.sec_insider import InsiderTrade
from iip.db.repository import Repository
from tests.integration.conftest import URL

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not URL, reason="IIP_TEST_DATABASE_URL non impostata"),
]

NOW = datetime(2026, 12, 10, 12, tzinfo=UTC)
CIK = "CIK0000000042"
WL = Watchlist(
    instruments=[
        WatchedInstrument(id="XYZ", currency="USD", sources={"yfinance": "XYZ"}, subject=CIK),
        WatchedInstrument(id="SAP", currency="EUR", sources={"yfinance": "SAP.DE"}),
    ]
)


def trade(key: str, day: date, code: str, owner: str, filed: date | None = None) -> InsiderTrade:
    filed = filed or day
    return InsiderTrade(
        issuer_cik=CIK, ticker="XYZ", accession=f"acc-{key}", row_key=key, form="4",
        filing_date=filed, trans_date=day, owner_cik="CIK0000000001", owner_name=owner,
        relationship="OFFICER", title="CEO", code=code, acquired=code == "P",
        shares=Decimal("100"), price=Decimal("50"), owned_after=Decimal("1000"), direct=True,
        security="Common Stock", known_at=next_day_start(filed, NEW_YORK), retrieved_at=NOW,
    )  # fmt: skip


class FakeAdapter:
    def __init__(self) -> None:
        self.calls: list[tuple[int, int]] = []

    def quarter(self, year: int, q: int, ciks: set[str]) -> list[InsiderTrade] | None:
        self.calls.append((year, q))
        assert ciks == {CIK}
        if (year, q) == (2026, 3):
            return [
                trade("1", date(2026, 8, 3), "P", "Alice"),
                trade("2", date(2026, 8, 10), "P", "Bob"),
                trade("3", date(2026, 8, 20), "P", "Carol"),
                trade("4", date(2026, 9, 1), "S", "Dan"),
            ]
        if (year, q) == (2026, 2):
            return None  # non ancora pubblicato
        return []


@pytest.fixture
def irepo(repo: Repository) -> Repository:
    repo.upsert_source(sec_insider.INFO)
    return repo


def test_quarters_back() -> None:
    assert quarters_back(date(2026, 12, 10), 3) == [(2026, 3), (2026, 2), (2026, 1)]
    assert quarters_back(date(2026, 1, 5), 1) == [(2025, 4)]


def test_ingest_and_view(irepo: Repository) -> None:
    fake = FakeAdapter()
    out = ingest_insider(irepo, WL, fake, lambda: NOW, quarters=3, max_per_run=2)  # type: ignore[arg-type]
    assert out["letti"] == ["2026T3"] and out["non_pubblicati"] == ["2026T2"]
    assert out["nuove_operazioni"] == 4 and out["da_leggere"] == ["2026T1"]
    # il trimestre letto non si rilegge; quello non pubblicato si riprova
    fake2 = FakeAdapter()
    ingest_insider(irepo, WL, fake2, lambda: NOW, quarters=3, max_per_run=5)  # type: ignore[arg-type]
    assert fake2.calls == [(2026, 2), (2026, 1)]
    v = view(irepo, WL, "XYZ", NOW)
    assert v["acquisti"]["insider"] == 3 and v["vendite"]["operazioni"] == 1
    assert v["grappoli"] and "grappolo" in v["verdetto"]
    assert v["ultime"][0]["data"] == "2026-09-01" and v["ultime"][0]["controvalore"] == 5000
    assert "2026T3" in v["trimestri_letti"]
    # nel passato le operazioni non erano ancora note
    past = view(irepo, WL, "XYZ", datetime(2026, 8, 3, 20, tzinfo=UTC))
    assert past["acquisti"]["operazioni"] == 0
    with pytest.raises(LookupError):
        view(irepo, WL, "SAP", NOW)


@pytest.fixture
def client(irepo: Repository) -> Iterator[TestClient]:
    main.app.dependency_overrides = {
        main.get_session: lambda: irepo.s,
        main.get_watchlist: lambda: WL,
    }
    original = main.now
    main.now = lambda: NOW
    yield TestClient(main.app)
    main.now = original
    main.app.dependency_overrides = {}


def test_api(client: TestClient, irepo: Repository) -> None:
    irepo.add_insider(2026, 3, 1, [trade("9", date(2026, 7, 1), "P", "Eve")], NOW)
    r = client.get("/api/v1/instruments/XYZ/insider")
    assert r.status_code == 200 and r.json()["acquisti"]["operazioni"] == 1
    assert client.get("/api/v1/instruments/SAP/insider").status_code == 404
