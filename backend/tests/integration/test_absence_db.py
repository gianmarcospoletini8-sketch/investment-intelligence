"""Cosa mi sono perso sul database reale (ADR 0083): vista, riassunto AI, riuso, API."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from iip.ai.llm import Reply, Request, Usage
from iip.analysis import absence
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
SINCE = NOW - timedelta(days=8)


class FakeClaude:
    def __init__(self, text: str) -> None:
        self.calls = 0
        self.text = text

    def call(self, req: Request) -> Reply:
        self.calls += 1
        return Reply(output={"riassunto": self.text}, stop_reason="end_turn", model=req.model,
                     usage=Usage(input_tokens=400, output_tokens=80))  # fmt: skip


@pytest.fixture
def arepo(mrepo: Repository) -> Repository:
    mrepo.save_alerts([
        AlertLogRow(created_at=NOW - timedelta(days=2), kind="zona", instrument="AAA",
                    key="zona:AAA", ref="r1", text="AAA in zona di ingresso", data={}, sent=True),
        AlertLogRow(created_at=NOW - timedelta(days=20), kind="zona", instrument="AAA",
                    key="zona:AAA", ref="r0", text="vecchio", data={}, sent=True),
    ])  # fmt: skip
    return mrepo


def test_view_and_explain(arepo: Repository) -> None:
    v = absence.view(arepo, WL, SETTINGS, SINCE, NOW)
    assert v["stato"] == "ok" and v["giorni"] == 8 and v["avvisi_totali"] == 1
    assert v["mercato"][0]["indice"] == "SPY" and v["mercato"][0]["movimento"] is not None
    assert v["movimenti_maggiori"][0]["titolo"] == "AAA" and v["posizioni"] == []
    claude = FakeClaude("Un avviso in 8 giorni, nessuna posizione.")
    out = absence.explain(arepo, claude, WL, SETTINGS, SINCE, lambda: NOW)  # type: ignore[arg-type]
    assert out["testo"].startswith("Un avviso") and not out["riusato"]
    again = absence.explain(arepo, claude, WL, SETTINGS, SINCE, lambda: NOW)  # type: ignore[arg-type]
    assert again["riusato"] and claude.calls == 1
    bad = FakeClaude("AAA e' salito del 99,9%.")
    out = absence.explain(arepo, bad, WL, SETTINGS, SINCE - timedelta(days=1), lambda: NOW)  # type: ignore[arg-type]
    assert out["testo"] is None and "non verificati" in out["nota"]
    with pytest.raises(ValueError, match="breve"):
        absence.explain(arepo, claude, WL, SETTINGS, NOW - timedelta(days=1), lambda: NOW)  # type: ignore[arg-type]


@pytest.fixture
def client(arepo: Repository) -> Iterator[TestClient]:
    main.app.dependency_overrides = {
        main.get_session: lambda: arepo.s,
        main.get_watchlist: lambda: WL,
    }
    original = main.now
    main.now = lambda: NOW
    yield TestClient(main.app)
    main.now = original
    main.app.dependency_overrides = {}


def test_api(client: TestClient) -> None:
    r = client.get("/api/v1/absence", params={"dal": SINCE.isoformat()})
    assert r.status_code == 200 and r.json()["giorni"] == 8
    future = (NOW + timedelta(days=1)).replace(tzinfo=None).isoformat()
    assert client.get("/api/v1/absence", params={"dal": future}).status_code == 422
