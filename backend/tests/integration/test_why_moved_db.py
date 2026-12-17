"""Perche' si e' mosso sul database reale (ADR 0082): vista, commento AI, riuso, API."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta

import numpy as np
import pytest
from fastapi.testclient import TestClient

from iip.ai.llm import Reply, Request, Usage
from iip.analysis import why_moved
from iip.api import main
from iip.config import Settings
from iip.core.periods import NEW_YORK, next_day_start
from iip.core.provenance import Nature, Provenance
from iip.core.watchlist import Watchlist
from iip.dal.adapters import yahoo
from iip.dal.models import PriceAdjustment, PriceBar
from iip.db.repository import Repository
from tests.integration.conftest import URL

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not URL, reason="IIP_TEST_DATABASE_URL non impostata"),
]

NOW = datetime(2026, 12, 17, 22, 0, tzinfo=UTC)
DAYS = [date(2025, 12, 1) + timedelta(days=i) for i in range(380)]
DAYS = [d for d in DAYS if d.weekday() < 5 and d < NOW.date()]
SETTINGS = Settings(anthropic_api_key="test", ai_monthly_budget_usd=16.0)
WL = Watchlist.model_validate(
    {
        "instruments": [
            {
                "id": "AAA",
                "currency": "USD",
                "sources": {"yfinance": "AAA"},
                "subject": "CIK0000000001",
                "sector": "Tecnologia",
            },
            {"id": "SPY", "currency": "USD", "sources": {"yfinance": "SPY"}, "riferimento": True},
        ]
    }  # fmt: skip
)


def _bars(inst: str, rets: np.ndarray) -> list[PriceBar]:
    level = 100.0
    out = []
    for d, r in zip(DAYS, rets, strict=False):
        level *= 1 + r
        out.append(PriceBar(
            instrument=inst, trade_date=d, open=None, high=None, low=None,
            close=round(level, 4), volume=None, currency="USD", adjustment=PriceAdjustment.RAW,
            provenance=Provenance(source_id="yfinance", nature=Nature.OBSERVED,
                                  known_at=next_day_start(d, NEW_YORK), retrieved_at=NOW),
        ))  # fmt: skip
    return out


class FakeClaude:
    def __init__(self, text: str) -> None:
        self.calls = 0
        self.text = text

    def call(self, req: Request) -> Reply:
        self.calls += 1
        return Reply(output={"spiegazione": self.text}, stop_reason="end_turn", model=req.model,
                     usage=Usage(input_tokens=300, output_tokens=60))  # fmt: skip


@pytest.fixture
def mrepo(repo: Repository) -> Repository:
    repo.upsert_source(yahoo.INFO)
    rng = np.random.default_rng(5)
    rm = rng.normal(0, 0.01, len(DAYS))
    rs = 1.1 * rm + rng.normal(0, 0.005, len(DAYS))
    rx = 0.9 * rm + rng.normal(0, 0.006, len(DAYS))
    repo.add_bars(_bars("AAA", rs) + _bars("SPY", rm) + _bars("XLK", rx), "single_source")
    return repo


def test_view_and_explain(mrepo: Repository) -> None:
    v = why_moved.view(mrepo, WL, "AAA", NOW)
    assert v["stato"] == "ok" and v["settore"] == "XLK" and v["mercato"] == "SPY"
    claude = FakeClaude("Movimento in linea con il mercato.")
    out = why_moved.explain(mrepo, claude, WL, SETTINGS, "AAA", 5, lambda: NOW)  # type: ignore[arg-type]
    assert out["testo"] == "Movimento in linea con il mercato." and not out["riusato"]
    again = why_moved.explain(mrepo, claude, WL, SETTINGS, "AAA", 5, lambda: NOW)  # type: ignore[arg-type]
    assert again["riusato"] and claude.calls == 1
    bad = FakeClaude("Il titolo e' salito del 99,9%.")
    out = why_moved.explain(mrepo, bad, WL, SETTINGS, "AAA", 21, lambda: NOW)  # type: ignore[arg-type]
    assert out["testo"] is None and "non verificati" in out["nota"]
    with pytest.raises(ValueError, match="periodo"):
        why_moved.explain(mrepo, claude, WL, SETTINGS, "AAA", 3, lambda: NOW)  # type: ignore[arg-type]
    with pytest.raises(LookupError):
        why_moved.view(mrepo, WL, "NOPE", NOW)


@pytest.fixture
def client(mrepo: Repository) -> Iterator[TestClient]:
    main.app.dependency_overrides = {
        main.get_session: lambda: mrepo.s,
        main.get_watchlist: lambda: WL,
        main.get_browse_watchlist: lambda: WL,
    }
    original = main.now
    main.now = lambda: NOW
    yield TestClient(main.app)
    main.now = original
    main.app.dependency_overrides = {}


def test_api(client: TestClient) -> None:
    r = client.get("/api/v1/instruments/AAA/why-moved")
    assert r.status_code == 200 and len(r.json()["periodi"]) == 3
    assert client.get("/api/v1/instruments/NOPE/why-moved").status_code == 404
