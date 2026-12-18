"""Domanda in italiano -> screen (ADR 0128): traduzione, riuso, errori, API."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient

from iip.ai.llm import Reply, Request, Usage
from iip.analysis import screen_question
from iip.api import main
from iip.config import Settings
from iip.db.repository import Repository
from tests.integration.conftest import URL

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not URL, reason="IIP_TEST_DATABASE_URL non impostata"),
]
NOW = datetime(2026, 12, 18, 9, 0, tzinfo=UTC)
SETTINGS = Settings(anthropic_api_key="test", ai_monthly_budget_usd=16.0)
GOOD = {
    "nome": "qualita a buon prezzo",
    "filtri": [
        {"campo": "roic", "op": ">", "valore": 15, "unita": "%"},
        {"campo": "pe", "op": "tra", "valore": 5, "valore_massimo": 20, "unita": "x"},
    ],
    "pesi": {},
    "spiegazione": "ROIC sopra il 15% e P/E tra 5 e 20.",
    "non_tradotto": "",
}


class FakeClaude:
    def __init__(self, out: dict[str, Any]) -> None:
        self.calls = 0
        self.out = out

    def call(self, req: Request) -> Reply:
        self.calls += 1
        return Reply(output=self.out, stop_reason="end_turn", model=req.model,
                     usage=Usage(input_tokens=3000, output_tokens=200))  # fmt: skip


def test_translate_and_reuse(repo: Repository) -> None:
    c = FakeClaude(GOOD)
    q = "Aziende  con ROIC sopra il 15% e P/E tra 5 e 20"
    out = screen_question.translate(repo, c, SETTINGS, q, lambda: NOW)  # type: ignore[arg-type]
    spec = out["specifica"]
    assert spec["nome"] == "qualita a buon prezzo" and len(spec["filtri"]) == 2
    assert spec["filtri"][1]["valore"] == [5.0, 20.0]
    assert out["filtri_leggibili"][0] == "roic > 15 %" and not out["riusato"]
    again = screen_question.translate(repo, c, SETTINGS, q.upper(), lambda: NOW)  # type: ignore[arg-type]
    assert again["riusato"] and c.calls == 1


def test_bad_translation_rejected(repo: Repository) -> None:
    bad = {**GOOD, "filtri": [{"campo": "roic", "op": ">", "valore": 15, "unita": "mld EUR"}]}
    with pytest.raises(ValueError, match="riformulala"):
        screen_question.translate(repo, FakeClaude(bad), SETTINGS, "roic alto", lambda: NOW)  # type: ignore[arg-type]
    unknown = {**GOOD, "filtri": [{"campo": "beta", "op": ">", "valore": 1, "unita": ""}]}
    with pytest.raises(ValueError):
        screen_question.translate(repo, FakeClaude(unknown), SETTINGS, "beta alto", lambda: NOW)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="almeno"):
        screen_question.clean("ok")


def test_api(repo: Repository) -> None:
    main.app.dependency_overrides = {
        main.get_session: lambda: repo.s,
        main.get_settings: lambda: SETTINGS,
        main.get_structured: lambda: FakeClaude(GOOD),
    }
    try:
        c = TestClient(main.app)
        r = c.post("/api/v1/screener/question", json={"domanda": "ROIC alto e P/E basso"})
        assert r.status_code == 200, r.text
        assert r.json()["specifica"]["filtri"]
        assert c.post("/api/v1/screener/question", json={"domanda": "x"}).status_code == 422
    finally:
        main.app.dependency_overrides = {}
