"""PAC e obiettivi via API sul database (ADR 0040)."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from iip.api import main
from iip.db.repository import Repository
from tests.integration.conftest import URL  # noqa: F401
from tests.integration.test_paper_db import END, WL, market  # noqa: F401

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not URL, reason="IIP_TEST_DATABASE_URL non impostata"),
]


def test_goals_api(market: Repository) -> None:  # noqa: F811
    main.app.dependency_overrides = {
        main.get_session: lambda: market.s,
        main.get_watchlist: lambda: WL,
    }
    original = main.now
    main.now = lambda: END
    try:
        api = TestClient(main.app)
        res = api.post("/api/v1/goals/pac", json={"titolo": "spy", "importo_eur": 100}).json()
        assert res["pac"]["payments"] == 12 and res["pac"]["invested_eur"] == 1200
        assert any("cambio BCE" in n for n in res["note"])
        assert res["trimestrale"]["payments"] == 4
        missing = api.post("/api/v1/goals/pac", json={"titolo": "ZZZ"})
        assert missing.status_code == 404
        short = api.post(
            "/api/v1/goals/simulate", json={"pesi": {"EXSA": 1}, "obiettivo_eur": 10000}
        )
        assert short.status_code == 422 and "24" in short.json()["detail"]
    finally:
        main.now = original
        main.app.dependency_overrides = {}
