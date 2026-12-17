"""Consumo AI sul database (ADR 0056): righe dalle tabelle dei testi, limite e avviso."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from iip.analysis.ai_usage import budget_alerts, month_review_alerts, usage_view
from iip.config import Settings
from iip.db.repository import Repository
from iip.db.schema import AiCommentRow
from tests.integration.conftest import URL  # noqa: F401

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not URL, reason="IIP_TEST_DATABASE_URL non impostata"),
]

NOW = datetime(2026, 12, 15, 12, tzinfo=UTC)


def _comment(repo: Repository, t: datetime, kind: str, model: str, mode: str, cost: str) -> None:
    repo.save_ai_comment(
        AiCommentRow(
            created_at=t,
            kind=kind,
            instrument="REPORT",
            snapshot_id=None,
            fingerprint="x" * 64,
            model=model,
            effort="low",
            prompt_version="1",
            mode=mode,
            status="validated",
            evidence_pack={},
            output={},
            validation={},
            input_tokens=1000,
            output_tokens=200,
            cache_read_tokens=3000,
            cache_write_tokens=0,
            cost_usd=Decimal(cost),
        )  # fmt: skip
    )


def test_usage_view_and_budget_alert(repo: Repository) -> None:
    _comment(repo, NOW - timedelta(days=2), "commento", "claude-sonnet-5-5", "blocco", "4.00")
    _comment(repo, NOW - timedelta(days=1), "report", "claude-sonnet-5-5", "blocco", "2.00")
    _comment(repo, NOW - timedelta(days=1), "avvocato", "claude-opus-5-5", "subito", "7.00")
    _comment(repo, NOW - timedelta(days=40), "commento", "claude-sonnet-5-5", "blocco", "1.00")
    settings = Settings(database_url="postgresql://x", ai_monthly_budget_usd=16.0)

    out = usage_view(repo, settings, NOW)
    assert out["limite"]["spent_usd"] == pytest.approx(13.0)
    assert out["limite"]["level"] == "attenzione"  # 81%
    feats = {b["key"]: b for b in out["mese"]["per_funzione"]}
    assert set(feats) == {"commento", "report", "avvocato"}
    assert feats["avvocato"]["label"] == "Avvocato del diavolo"
    assert out["mese"]["per_funzione"][0]["key"] == "avvocato"  # il piu' costoso prima
    assert out["mese"]["totale"]["cache_share"] == pytest.approx(0.75)
    assert [m["key"] for m in out["per_mese"]] == ["2026-11", "2026-12"]

    red = out["riduzione"]
    assert red["attiva"] is True and red["da_usd"] == pytest.approx(12.8)
    assert {m["lavoro"]: m["ora"] for m in red["modelli"]} == {
        "commenti": "claude-haiku-5-5",
        "report": "claude-haiku-5-5",
    }

    alerts = budget_alerts(repo, settings, NOW)
    assert len(alerts) == 1 and alerts[0].key == "consumo_ai:2026-12"
    assert alerts[0].data["ridotto"] is True and "piu' economico" in alerts[0].text
    off = settings.model_copy(update={"ai_downgrade_share": 1.0})
    assert usage_view(repo, off, NOW)["riduzione"]["attiva"] is False
    roomy = settings.model_copy(update={"ai_monthly_budget_usd": 50.0})
    assert budget_alerts(repo, roomy, NOW) == []


def test_month_review_alert(repo: Repository) -> None:
    _comment(repo, datetime(2026, 11, 10, tzinfo=UTC), "commento", "claude-sonnet-5-5",
             "blocco", "3.00")  # fmt: skip
    _comment(repo, datetime(2026, 10, 10, tzinfo=UTC), "commento", "claude-sonnet-5-5",
             "blocco", "2.00")  # fmt: skip
    settings = Settings(database_url="postgresql://x", ai_monthly_budget_usd=16.0)
    early = datetime(2026, 12, 2, 9, tzinfo=UTC)
    (a,) = month_review_alerts(repo, settings, early)
    assert a.key == "consumo_ai_mese:2026-11" and a.kind == "consumo_ai_mese"
    assert "3.00 $" in a.text and "mese prima 2.00 $" in a.text
    assert month_review_alerts(repo, settings, datetime(2026, 12, 15, tzinfo=UTC)) == []
    view = usage_view(repo, settings, early, months=1)
    assert view["mese_scorso"]["month"] == "2026-11"
    assert view["mese_scorso"]["total_usd"] == pytest.approx(3.0)
    assert view["mese_scorso"]["prev_total_usd"] == pytest.approx(2.0)
    assert view["per_mese"] == []  # solo il mese in corso, vuoto
