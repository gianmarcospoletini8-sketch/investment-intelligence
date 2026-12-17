"""Stagione delle trimestrali sul database reale (ADR 0078): calcolo, salvataggio, API."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, date, datetime

import pytest
from fastapi.testclient import TestClient

from iip.analysis import earnings_season
from iip.api import main
from iip.core.watchlist import Watchlist
from iip.dal.adapters.sec_frames import FrameValue
from iip.dal.contracts import ProviderError
from iip.db.repository import Repository
from tests.integration.conftest import URL

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not URL, reason="IIP_TEST_DATABASE_URL non impostata"),
]

NOW = datetime(2026, 12, 17, 22, 0, tzinfo=UTC)
WL = Watchlist.model_validate(
    {
        "instruments": [
            {
                "id": "AAA",
                "currency": "USD",
                "sources": {"tiingo": "AAA"},
                "subject": "CIK0000000001",
            },
            {"id": "SPY", "currency": "USD", "sources": {"yfinance": "SPY"}, "riferimento": True},
        ]
    }  # fmt: skip
)


class FakeFrames:
    def __init__(self, fail: bool = False) -> None:
        self.calls: list[tuple[str, int, int]] = []
        self.fail = fail

    def frame(self, tag: str, unit: str, year: int, quarter: int) -> dict[str, FrameValue]:
        if self.fail:
            raise ProviderError("503")
        self.calls.append((tag, year, quarter))
        if tag != "NetIncomeLoss":
            return {}
        v = 100.0 + (year - 2024) * 10
        cik = "CIK0000000001"
        return {cik: FrameValue(cik=cik, value=v, end=date(year, quarter * 3, 28), accession="a")}


def test_run_and_view(repo: Repository) -> None:
    assert earnings_season.view(repo)["trimestri"] == []
    fake = FakeFrames()
    out = earnings_season.run(repo, WL, fake, lambda: NOW)  # type: ignore[arg-type]
    assert list(out) == ["2024Q4", "2025Q1", "2025Q2", "2025Q3", "2025Q4", "2026Q1", "2026Q2",
                         "2026Q3"]  # fmt: skip
    # la seconda sera solo gli ultimi due trimestri
    fake2 = FakeFrames()
    earnings_season.run(repo, WL, fake2, lambda: NOW)  # type: ignore[arg-type]
    assert {(y, q) for _, y, q in fake2.calls} == {(2026, 2), (2026, 3), (2025, 2), (2025, 3)}
    v = earnings_season.view(repo)
    assert len(v["trimestri"]) == 8 and v["ultimo"]["trimestre"] == "2026Q3"
    assert v["ultimo"]["quota_utile_in_crescita"] == 1.0
    assert v["ultimo"]["crescita_utili_aggregata"] == pytest.approx(120 / 110 - 1)
    with pytest.raises(ProviderError):
        earnings_season.run(repo, WL, FakeFrames(fail=True), lambda: NOW)  # type: ignore[arg-type]


@pytest.fixture
def client(repo: Repository) -> Iterator[TestClient]:
    main.app.dependency_overrides = {main.get_session: lambda: repo.s}
    yield TestClient(main.app)
    main.app.dependency_overrides = {}


def test_api(client: TestClient) -> None:
    r = client.get("/api/v1/earnings-season")
    assert r.status_code == 200 and r.json()["trimestri"] == []
