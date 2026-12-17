"""Confronto ragionato sul database reale (ADR 0084): vista, testo AI, riuso, API."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient

from iip.ai.llm import Reply, Request, Usage
from iip.analysis import compare
from iip.api import main
from iip.config import Settings
from iip.db.repository import Repository
from iip.db.schema import DecisionSnapshotRow
from tests.integration.conftest import URL
from tests.unit.test_decision_ai import sample_card

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not URL, reason="IIP_TEST_DATABASE_URL non impostata"),
]
NOW = datetime(2026, 12, 17, 22, 0, tzinfo=UTC)
SETTINGS = Settings(anthropic_api_key="test", ai_monthly_budget_usd=16.0)


def _save(repo: Repository, run_id: int, inst: str, **kw: Any) -> None:
    card = sample_card(id=inst, **kw)
    for k in ("snapshot_id", "as_of", "calc_run_id"):
        card.pop(k)
    repo.save_decision(DecisionSnapshotRow(
        instrument=inst, as_of=NOW, created_at=NOW, calc_run_id=run_id,
        model_version=card["model_version"], fingerprint="x" * 64, judgment=card["judgment"],
        zone=card["zone"], confidence=card["confidence"], currency="USD",
        price=Decimal(str(card["price"])), base_value=Decimal("100"),
        entry_price=Decimal(str(card["entry_price"])), card=card, valuation=None,
    ))  # fmt: skip


class FakeClaude:
    def __init__(self, sintesi: str) -> None:
        self.calls = 0
        self.sintesi = sintesi

    def call(self, req: Request) -> Reply:
        self.calls += 1
        out = {"sintesi": self.sintesi, "punti": [], "da_controllare": "Niente."}
        return Reply(output=out, stop_reason="end_turn", model=req.model,
                     usage=Usage(input_tokens=2000, output_tokens=400))  # fmt: skip


@pytest.fixture
def crepo(repo: Repository) -> Repository:
    run = repo.save_calc_run("decisione", "1", {}, {}, {}, NOW, NOW)
    _save(repo, run, "AAA")
    _save(repo, run, "BBB", roic=0.10, facts={"roic": 0.10, "wacc": 0.09, "pe": 30.0})
    return repo


def test_view_and_explain(crepo: Repository) -> None:
    v = compare.view(crepo, "AAA", "BBB")
    assert v["valutabili"] and v["righe"] and v["vantaggi"]["a"] >= 2
    with pytest.raises(ValueError):
        compare.view(crepo, "AAA", "AAA")
    with pytest.raises(LookupError):
        compare.view(crepo, "AAA", "NOPE")
    claude = FakeClaude("AAA ha piu' qualita', BBB costa meno.")
    out = compare.explain(crepo, claude, SETTINGS, "AAA", "BBB", lambda: NOW)  # type: ignore[arg-type]
    assert out["testo"]["sintesi"].startswith("AAA") and not out["riusato"]
    again = compare.explain(crepo, claude, SETTINGS, "AAA", "BBB", lambda: NOW)  # type: ignore[arg-type]
    assert again["riusato"] and claude.calls == 1
    bad = compare.explain(crepo, FakeClaude("Vale il 99,9%."), SETTINGS, "BBB", "AAA", lambda: NOW)  # type: ignore[arg-type]
    assert bad["testo"] is None and "non verificati" in bad["nota"]


@pytest.fixture
def client(crepo: Repository) -> Iterator[TestClient]:
    main.app.dependency_overrides = {main.get_session: lambda: crepo.s}
    yield TestClient(main.app)
    main.app.dependency_overrides = {}


def test_api(client: TestClient) -> None:
    r = client.get("/api/v1/compare", params={"a": "AAA", "b": "BBB"})
    assert r.status_code == 200 and r.json()["a"] == "AAA"
    assert client.get("/api/v1/compare", params={"a": "AAA", "b": "NOPE"}).status_code == 404
    assert client.get("/api/v1/compare", params={"a": "AAA", "b": "AAA"}).status_code == 422
