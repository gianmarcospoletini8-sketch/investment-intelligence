"""Equivalenti UCITS via API sul database (ADR 0045)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from iip.api import main
from iip.config import Settings
from iip.db.repository import Repository
from iip.engines.etf import equivalents
from tests.integration.conftest import URL  # noqa: F401
from tests.integration.test_paper_db import END, WL, market  # noqa: F401

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not URL, reason="IIP_TEST_DATABASE_URL non impostata"),
]


def test_ucits_api(
    market: Repository,  # noqa: F811
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(equivalents, "MIN_MONTHS", 6)  # il mercato di prova copre un anno
    pairs = [
        {"usa": "SPY", "ucits": "EXSA", "isin": "X", "ter": 0.001},
        {"usa": "SPY", "ucits": "ZZZ", "isin": "Y", "ter": 0.001},
    ]
    (tmp_path / "ucits.json").write_text(json.dumps({"verificato": "oggi", "coppie": pairs}))
    settings = Settings(watchlist_path=str(tmp_path / "watchlist.json"))
    main.app.dependency_overrides = {
        main.get_session: lambda: market.s,
        main.get_watchlist: lambda: WL,
        main.get_settings: lambda: settings,
    }
    original = main.now
    main.now = lambda: END
    try:
        res = TestClient(main.app).get("/api/v1/ucits").json()
    finally:
        main.now = original
        main.app.dependency_overrides = {}
    ok, missing = res["coppie"]
    assert res["verificato"] == "oggi"
    assert ok["confronto"] is not None and ok["confronto"]["mesi"] >= 10
    assert isinstance(ok["note_dati"], list)
    assert missing["confronto"] is None and "ZZZ" in missing["motivo"]
