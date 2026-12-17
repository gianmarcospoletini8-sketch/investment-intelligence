"""Consumo dell'API di Claude (ADR 0056)."""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal

import pytest

from iip.engines.ai_usage import (
    UsageRow,
    budget_state,
    cheaper_model,
    group,
    monthly_review,
    routine_model,
)


def _r(day: int, feature: str, model: str, mode: str, cost: str, **kw: int) -> UsageRow:
    return UsageRow(created_at=datetime(2026, 12, day, tzinfo=UTC), feature=feature,
                    model=model, mode=mode, cost_usd=Decimal(cost), **kw)  # fmt: skip


def test_group_by_feature_and_model() -> None:
    rows = [
        _r(1, "commento", "sonnet", "blocco", "0.02", input_tokens=100, cache_read_tokens=300),
        _r(2, "commento", "sonnet", "blocco", "0.04", input_tokens=100, cache_read_tokens=300),
        _r(3, "notizie", "haiku", "subito", "0.10", input_tokens=500),
    ]
    feats = group(rows, "feature")
    assert [b.key for b in feats] == ["notizie", "commento"]  # costo decrescente
    c = feats[1]
    assert c.label == "Commenti alle schede" and c.calls == 2
    assert c.cost_per_call_usd == pytest.approx(0.03)
    assert c.cache_share == pytest.approx(0.75) and c.batch_share == 1.0
    assert feats[0].cache_share == 0.0
    assert {b.key for b in group(rows, "model")} == {"sonnet", "haiku"}
    assert [b.key for b in group(rows, "month")] == ["2026-12"]
    assert group([], "feature") == []


def test_budget_state() -> None:
    s = budget_state(Decimal("8"), 16.0, date(2026, 12, 10))
    assert s.share == 0.5 and s.level == "ok"
    assert s.projected_usd == pytest.approx(8 / 10 * 31)
    assert budget_state(Decimal("13"), 16.0, date(2026, 12, 20)).level == "attenzione"
    assert budget_state(Decimal("16"), 16.0, date(2026, 12, 20)).level == "superato"
    assert budget_state(Decimal("1"), 0.0, date(2026, 12, 20)).share is None


def test_cheaper_model_and_routine_model() -> None:
    assert cheaper_model("claude-opus-5-5") == "claude-sonnet-5-5"
    assert cheaper_model("claude-sonnet-5-5") == "claude-haiku-5-5"
    assert cheaper_model("claude-haiku-5-5") == "claude-haiku-5-5"
    assert cheaper_model("altro") == "altro"
    assert routine_model("claude-sonnet-5-5", Decimal("12"), 16.0) == ("claude-sonnet-5-5", False)
    assert routine_model("claude-sonnet-5-5", Decimal("12.8"), 16.0) == ("claude-haiku-5-5", True)
    assert routine_model("claude-haiku-5-5", Decimal("15"), 16.0) == ("claude-haiku-5-5", False)
    # soglia 1 o piu' = spenta finche' non si supera il limite; limite 0 = mai
    assert routine_model("claude-sonnet-5-5", Decimal("15.9"), 16.0, 1.0)[1] is False
    assert routine_model("claude-sonnet-5-5", Decimal("5"), 0.0)[1] is False


def test_monthly_review_lines_and_advice() -> None:
    prev = [_r(1, "commento", "sonnet", "blocco", "1.00")]
    rows = [_r(d, "commento", "sonnet", "subito", "0.50", input_tokens=1000) for d in range(1, 7)]
    rows += [_r(2, "notizie", "haiku", "blocco", "0.20", input_tokens=10, cache_read_tokens=90)]
    rev = monthly_review("2026-11", rows, prev, 16.0)
    assert rev.total_usd == pytest.approx(3.2) and rev.calls == 7
    assert rev.prev_total_usd == pytest.approx(1.0)
    c = rev.lines[0]
    assert c.key == "commento" and c.prev_cost_usd == 1.0 and c.change == pytest.approx(2.0)
    text = " ".join(rev.advice)
    assert "subito" in text and "cache" in text and "salito" in text
    assert "margine" in text  # 20% del limite
    assert not any("Classificazione" in a for a in rev.advice)  # 1 sola chiamata


def test_monthly_review_near_cap_and_empty() -> None:
    rows = [_r(d, "analisi", "opus", "subito", "3.00", cache_read_tokens=500) for d in range(1, 6)]
    rev = monthly_review("2026-11", rows, [], 16.0)
    assert rev.lines[0].change is None
    assert any("limite" in a and "94%" in a for a in rev.advice)
    empty = monthly_review("2026-11", [], [], 16.0)
    assert empty.calls == 0 and empty.advice == [] and empty.lines == []
