"""Consumo dell'API di Claude (ADR 0056)."""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal

import pytest

from iip.engines.ai_usage import UsageRow, budget_state, group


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
