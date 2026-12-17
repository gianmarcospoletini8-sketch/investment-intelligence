"""Pagina "Oggi" sul database reale (ADR 0094)."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from iip.analysis import today
from iip.api import main
from iip.db.repository import Repository
from iip.db.schema import AlertLogRow
from tests.integration.conftest import URL
from tests.integration.test_why_moved_db import NOW, SETTINGS, WL, mrepo

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not URL, reason="IIP_TEST_DATABASE_URL non impostata"),
]
__all__ = ["mrepo"]


@pytest.fixture
def trepo(mrepo: Repository) -> Repository:
    mrepo.save_alerts([
        AlertLogRow(created_at=NOW - timedelta(hours=3), kind="zona", instrument="AAA",
                    key="zona:AAA", ref="t1", text="AAA in zona", data={}, sent=True),
        AlertLogRow(created_at=NOW - timedelta(days=3), kind="zona", instrument="AAA",
                    key="zona:AAA", ref="t0", text="vecchio", data={}, sent=True),
    ])  # fmt: skip
    return mrepo


def test_view(trepo: Repository) -> None:
    v = today.view(trepo, WL, SETTINGS, NOW)
    assert v["avvisi_totali"] == 1 and v["avvisi"][0]["testo"] == "AAA in zona"
    assert v["mercato"][0]["indice"] == "SPY" and v["mercato"][0]["movimento"] is not None
    assert v["movimenti_maggiori"][0]["titolo"] == "AAA"
    assert v["notizie"] == [] and v["risultati_in_arrivo"] == [] and not v["niente_di_nuovo"]


@pytest.fixture
def client(trepo: Repository) -> Iterator[TestClient]:
    main.app.dependency_overrides = {
        main.get_session: lambda: trepo.s,
        main.get_watchlist: lambda: WL,
    }
    original = main.now
    main.now = lambda: NOW
    yield TestClient(main.app)
    main.now = original
    main.app.dependency_overrides = {}


def test_api(client: TestClient) -> None:
    r = client.get("/api/v1/today")
    assert r.status_code == 200 and r.json()["avvisi_totali"] == 1
