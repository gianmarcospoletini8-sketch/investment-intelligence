"""Azione e scaglioni di acquisto (ADR 0030)."""

from datetime import date
from typing import Any

import pytest

from iip.engines.decision.plan import (
    Action,
    allowed_actions,
    buy_plan,
    shares_for,
    step_for,
    tranches_for,
)


def plan(**kw: Any) -> Any:
    x: dict[str, Any] = {
        "price": 75.0,
        "entry": 80.0,
        "bear": 70.0,
        "base": 100.0,
        "bull": 130.0,
        "quality": "alta",
        "confidence": "media",
        "evaluable": True,
        "currency": "USD",
    }
    x.update(kw)
    return buy_plan(**x)


def test_tranches_bands_and_reached() -> None:
    t = tranches_for(100.0, 85.0, position_eur=1000.0, step=0.10, bear=75.0)
    assert [(x.top, x.bottom, x.share) for x in t] == [
        (100.0, 90.0, 0.25),
        (90.0, 80.0, 0.25),
        (80.0, 70.0, 0.25),
        (pytest.approx(70.0), None, 0.25),
    ]
    assert [x.reached for x in t] == [True, True, False, False]
    assert [x.below_bear for x in t] == [False, False, False, True]
    assert t[3].amount_eur == pytest.approx(250.0)


@pytest.mark.parametrize(
    ("vol", "step"),
    [(0.21, 0.07), (0.06, 0.05), (0.60, 0.15), (None, 0.10), (float("nan"), 0.10)],
)
def test_step_follows_volatility(vol: float | None, step: float) -> None:
    assert step_for(vol)[0] == pytest.approx(step)


def test_shares_follow_quality() -> None:
    assert shares_for("alta")[0] == (0.35, 0.25, 0.20, 0.20)
    assert shares_for("bassa")[0] == (0.15, 0.20, 0.30, 0.35)
    assert shares_for(None)[0] == (0.25, 0.25, 0.25, 0.25)
    for q in ("alta", "media", "bassa"):
        assert sum(shares_for(q)[0]) == pytest.approx(1.0)


def test_buy_below_entry() -> None:
    p = plan(position_eur=1000.0, volatility=0.30)  # passo 10%
    assert p.action is Action.BUY and p.label == "Compra a scaglioni"
    assert p.reached_share == pytest.approx(0.35) and p.reached_eur == pytest.approx(350.0)
    assert p.step == pytest.approx(0.10) and p.wait_until is None
    deep = plan(price=50.0, volatility=0.30)
    assert deep.reached_share == pytest.approx(1.0)
    assert any("Bear" in r for r in deep.reasons)


def test_time_between_buys() -> None:
    p = plan(last_buy=date(2026, 12, 1), today=date(2026, 12, 10))
    assert p.action is Action.BUY and p.wait_until == date(2026, 12, 22)
    assert any("non prima del 2026-12-22" in r for r in p.reasons)
    assert plan(last_buy=date(2026, 11, 1), today=date(2026, 12, 10)).wait_until is None


@pytest.mark.parametrize(
    ("kw", "action"),
    [
        ({"quality": "bassa"}, Action.WATCH),
        ({"confidence": "bassa"}, Action.WATCH),
        ({"price": 87.0}, Action.WATCH),  # entro il 10% sopra l'ingresso
        ({"price": 89.0}, Action.NO),
        ({"evaluable": False}, Action.NA),
        ({"entry": None}, Action.NA),
        ({"price": 140.0}, Action.NO),  # sopra il Bull ma non in portafoglio
        ({"price": 140.0, "held_eur": 500.0}, Action.SELL),
        ({"price": 110.0, "held_eur": 500.0, "quality": "bassa"}, Action.SELL),
        ({"price": 110.0, "held_eur": 500.0}, Action.NO),
    ],
)
def test_actions(kw: dict[str, Any], action: Action) -> None:
    p = plan(**kw)
    assert p.action is action, p.reasons
    assert p.reasons
    if action is not Action.BUY:
        assert p.reached_share == 0


def test_allowed_actions() -> None:
    assert set(allowed_actions(Action.BUY)) == {Action.BUY, Action.WATCH, Action.NO, Action.NA}
    assert set(allowed_actions(Action.NO)) == {Action.NO, Action.NA}
    assert Action.SELL not in allowed_actions(Action.BUY)
    assert Action.SELL in allowed_actions(Action.SELL)
