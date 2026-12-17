"""Controllo di qualita' dei testi AI sul database (ADR 0059)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from iip.ai.decision_ai import PROMPT_VERSION
from iip.analysis.ai_quality import comment_model, quality_alerts, quality_view
from iip.config import Settings
from iip.db.repository import Repository
from iip.db.schema import AiCommentRow
from tests.integration.conftest import URL  # noqa: F401

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not URL, reason="IIP_TEST_DATABASE_URL non impostata"),
]

NOW = datetime(2026, 12, 15, 12, tzinfo=UTC)
S, H = "claude-sonnet-5-5", "claude-haiku-5-5"


def _texts(repo: Repository, kind: str, model: str, n: int, removed: int) -> None:
    violations = [{"where": f"frase{i}", "rule": "numero_assente"} for i in range(removed)]
    for i in range(n):
        repo.save_ai_comment(
            AiCommentRow(
                created_at=NOW - timedelta(days=10, minutes=i),
                kind=kind,
                instrument=f"T{i}",
                snapshot_id=None,
                fingerprint="x" * 64,
                model=model,
                effort="low",
                prompt_version=PROMPT_VERSION,
                mode="blocco",
                status="validated",
                evidence_pack={},
                output={},
                validation={"first": {"statements_checked": 10, "violations": violations}},
                cost_usd=Decimal("0.01"),
            )
        )


def test_new_model_needs_trial_and_bad_one_is_blocked(repo: Repository) -> None:
    _texts(repo, "commento", S, 12, removed=0)
    settings = Settings(database_url="postgresql://x", ai_model_routine=H)

    model, note = comment_model(repo, settings, NOW)
    assert model == S and "non ancora provato" in note
    view = quality_view(repo, settings, NOW)
    task = {t["lavoro"]: t for t in view["lavori"]}
    assert task["commenti"]["esito"] == "da_provare"
    assert task["commenti"]["riferimento"]["model"] == S
    assert task["report"]["esito"] == "primo" and task["notizie"]["esito"] == "primo"
    assert quality_alerts(repo, settings, NOW) == []

    _texts(repo, "prova", H, 10, removed=3)  # 30% di frasi tolte
    model, note = comment_model(repo, settings, NOW)
    assert model == S and "bocciato" in note
    (alert,) = quality_alerts(repo, settings, NOW)
    assert alert.kind == "qualita_ai" and H in alert.text

    # il modello gia' in uso resta approvato e passa senza note
    same = settings.model_copy(update={"ai_model_routine": S})
    assert comment_model(repo, same, NOW) == (S, "")
