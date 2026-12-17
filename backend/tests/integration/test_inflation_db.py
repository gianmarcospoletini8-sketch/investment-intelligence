"""Inflazione personale sul database reale (ADR 0079): fatti HICP e API."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from iip.api import main
from iip.dal.adapters import ecb_hicp
from iip.db.repository import Repository
from tests.integration.conftest import URL

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not URL, reason="IIP_TEST_DATABASE_URL non impostata"),
]

NOW = datetime(2026, 12, 17, 22, 0, tzinfo=UTC)


def _csv() -> str:
    rows = ["KEY,ICP_ITEM,TIME_PERIOD,OBS_VALUE"]
    for k in range(24):
        y, m = 2024 + k // 12, k % 12 + 1
        rows.append(f"K,000000,{y}-{m:02d},{100 + k * 0.2}")
        rows.append(f"K,010000,{y}-{m:02d},{100 + k * 0.5}")
    return "\n".join(rows) + "\n"


@pytest.fixture
def client(repo: Repository) -> Iterator[TestClient]:
    repo.upsert_source(ecb_hicp.INFO)
    repo.add_facts(ecb_hicp.parse_csv(_csv(), "IT", lambda: NOW).facts)
    main.app.dependency_overrides = {main.get_session: lambda: repo.s}
    original = main.now
    main.now = lambda: NOW
    yield TestClient(main.app)
    main.now = original
    main.app.dependency_overrides = {}


def test_api(client: TestClient) -> None:
    r = client.post("/api/v1/goals/inflation", json={"pesi": {"010000": 1}})
    body = r.json()
    assert r.status_code == 200 and body["stato"] == "ok" and body["mese"] == "2025-12"
    assert body["personale_12m"] == pytest.approx(111.5 / 105.5 - 1)
    assert body["ufficiale_12m"] == pytest.approx(104.6 / 102.2 - 1)
    assert client.post("/api/v1/goals/inflation", json={"pesi": {}}).json()["stato"] == (
        "solo_ufficiale"
    )
    assert client.post("/api/v1/goals/inflation", json={"pesi": {"x": -1}}).status_code == 422
