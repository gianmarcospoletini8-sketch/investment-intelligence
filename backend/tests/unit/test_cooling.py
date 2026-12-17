"""Periodo di riflessione (ADR 0060)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from iip.engines.paper.cooling import off_plan_reasons, wait_state


def test_off_plan_reasons() -> None:
    assert off_plan_reasons(None) == ["nessuna scheda decisionale per questo titolo"]
    assert off_plan_reasons({"judgment": "non_valutabile"}) == ["la scheda non e' valutabile"]
    assert off_plan_reasons({"piano": {"action": "compra"}}) == []
    assert off_plan_reasons({"piano": {"action": "verifica", "label": "Verifica"}}) == [
        "il piano della scheda dice: Verifica"
    ]
    assert off_plan_reasons({}) == ["il piano della scheda dice: nessuna azione"]


def test_wait_state() -> None:
    t = datetime(2026, 12, 1, 10, tzinfo=UTC)
    s = wait_state(t, t + timedelta(hours=12))
    assert not s["pronto"] and s["ore_mancanti"] == 36.0
    assert wait_state(t, t + timedelta(hours=48))["pronto"]
