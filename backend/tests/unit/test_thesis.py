"""Tesi rotta: condizioni misurabili delle decisioni del diario (ADR 0053)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from iip.engines.paper.thesis import (
    MAX_CONDITIONS,
    Condition,
    card_values,
    check,
    describe,
    parse,
    value_text,
)

CARD = {
    "upside_to_base": 0.25,
    "quality": {"score": 72.0},
    "risk": {"score": 40.0},
    "facts": {"roic": 0.18, "wacc": 0.08, "debito_netto_ebitda": 1.5, "pe": None},
    "prezzo_quotazione": 90.0,
    "price": 85.0,
}


def test_card_values() -> None:
    v = card_values(CARD, 100.0)
    assert v["rialzo_base"] == 0.25 and v["qualita"] == 72.0 and v["rischio"] == 40.0
    assert v["roic_meno_wacc"] == pytest.approx(0.10)
    assert v["dal_prezzo_decisione"] == pytest.approx(-0.10)  # prezzo di quotazione
    assert v["pe"] is None and v["crescita_ricavi"] is None
    assert all(x is None for x in card_values(None, 100.0).values())
    assert card_values(CARD, None)["dal_prezzo_decisione"] is None


def test_check_statuses() -> None:
    conds = [
        Condition(metric="rialzo_base", op="min", threshold=0.20),  # regge
        Condition(metric="dal_prezzo_decisione", op="min", threshold=-0.05),  # rotta
        Condition(metric="debito_netto_ebitda", op="max", threshold=1.5),  # regge al limite
        Condition(metric="pe", op="max", threshold=25),  # nessun dato
    ]
    res = check(conds, card_values(CARD, 100.0))
    assert [r.status for r in res] == ["regge", "rotta", "regge", "non_misurabile"]
    assert res[0].text == "Rialzo fino al valore Base almeno 20.0%"
    assert describe(conds[2]) == "Debito netto su EBITDA al massimo 1.5"


def test_parse_limits() -> None:
    assert parse(None) == [] and parse([]) == []
    ok = {"metric": "qualita", "op": "min", "threshold": 60}
    assert parse([ok])[0].threshold == 60
    with pytest.raises(ValueError):
        parse([ok] * (MAX_CONDITIONS + 1))
    with pytest.raises(ValidationError):
        parse([{"metric": "qualita", "op": "uguale", "threshold": 60}])


def test_value_text() -> None:
    assert value_text("rialzo_base", 0.123) == "12.3%"
    assert value_text("qualita", 70.0) == "70"
    assert value_text("pe", None) == "n.d."
