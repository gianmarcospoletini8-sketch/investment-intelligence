"""Piano per i crolli via API sul database (ADR 0050)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from iip.api import main
from iip.config import Settings
from iip.db.repository import Repository
from tests.integration.conftest import URL  # noqa: F401
from tests.integration.test_paper_db import END, WL, market  # noqa: F401

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not URL, reason="IIP_TEST_DATABASE_URL non impostata"),
]


def test_crash_plan_api(market: Repository, tmp_path: Path) -> None:  # noqa: F811
    settings = Settings(watchlist_path=str(tmp_path / "watchlist.json"))
    main.app.dependency_overrides = {
        main.get_session: lambda: market.s,
        main.get_watchlist: lambda: WL,
        main.get_settings: lambda: settings,
    }
    original = main.now
    main.now = lambda: END
    try:
        api = TestClient(main.app)
        bad = api.put("/api/v1/crash-plan", json={"index": "ZZZ", "steps": []})
        assert bad.status_code == 422
        body = {"index": "SPY", "steps": [{"drop": 0.2, "plan": "non vendo"}]}
        saved = api.put("/api/v1/crash-plan", json=body).json()
        assert saved["written_at"] is not None
        view = api.get("/api/v1/crash-plan").json()
    finally:
        main.now = original
        main.app.dependency_overrides = {}
    assert view["piano"]["steps"][0]["plan"] == "non vendo"
    # SPY sale piano nel mercato di prova: nessuna soglia superata
    assert view["stato"]["indice"] == "SPY" and view["stato"]["calo"] > -0.01
    assert view["scattati"] == []
