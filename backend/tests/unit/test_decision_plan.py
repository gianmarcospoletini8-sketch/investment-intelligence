"""Azione e scaglioni di acquisto (ADR 0030)."""

from typing import Any

import pytest

from iip.engines.decision.plan import Action, allowed_actions, buy_plan, tranches_for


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
    t = tranches_for(100.0, 85.0, position_eur=1000.0)
    assert [(x.top, x.bottom, x.share) for x in t] == [
        (100.0, 90.0, 0.30),
        (90.0, 80.0, 0.30),
        (80.0, None, 0.40),
    ]
    assert [x.reached for x in t] == [True, True, False]
    assert t[2].amount_eur == pytest.approx(400.0)


def test_buy_below_entry() -> None:
    p = plan(position_eur=1000.0)
    assert p.action is Action.BUY and p.label == "Compra a scaglioni"
    assert p.reached_share == pytest.approx(0.30) and p.reached_eur == pytest.approx(300.0)
    deep = plan(price=60.0)
    assert deep.reached_share == pytest.approx(1.0)
    assert any("Bear" in r for r in deep.reasons)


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
