"""Regimi di mercato via API sul database (ADR 0041)."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from iip.api import main
from iip.core.watchlist import Watchlist
from iip.dal.adapters import shiller
from iip.db.repository import Repository
from tests.integration.conftest import URL  # noqa: F401
from tests.integration.test_paper_db import END, WL, market  # noqa: F401

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not URL, reason="IIP_TEST_DATABASE_URL non impostata"),
]


def test_regimes_api(market: Repository) -> None:  # noqa: F811
    rows: list[list[object]] = [["Date", "P", "CAPE"]]
    rows += [[y + m / 100, 1.0, 20.0 + (y - 1990)] for y in range(1990, 2026) for m in range(1, 13)]
    market.upsert_source(shiller.INFO)
    market.add_facts(shiller.parse_rows(rows, clock=lambda: END).facts)
    versions = market.fact_versions(shiller.SUBJECT, shiller.METRIC)
    assert versions[0][1] == 20.0 and len(versions) > 400

    aaa = WL.instruments[0].model_copy(update={"subject": "CIK0000000001"})
    wl = Watchlist(instruments=[aaa, *WL.instruments[1:]])
    main.app.dependency_overrides = {
        main.get_session: lambda: market.s,
        main.get_watchlist: lambda: wl,
    }
    original = main.now
    main.now = lambda: END
    try:
        res = TestClient(main.app).get("/api/v1/regimes").json()
    finally:
        main.now = original
        main.app.dependency_overrides = {}
    now = res["attuale"]
    assert now["month"] == "2025-12" and now["valuation"] == "cara"
    assert now["phase"] is None and now["stress"] is None
    assert len(res["dati_mancanti"]) == 3  # CFNAI, VIX, spread non caricati
    assert "SPY" in res["per_fase"]["valuation"]
    assert "settore: Tech" in res["strumenti"] and "AAA" not in res["strumenti"]
