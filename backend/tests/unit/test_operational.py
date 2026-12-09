"""Dimensione della posizione e checklist prima di un acquisto (ADR 0026)."""

from __future__ import annotations

import pytest

from iip.engines.decision.operational import (
    Answers,
    CheckInput,
    CheckState,
    SizingRules,
    effective_entry,
    plausible_drop,
    position_size,
    run_checklist,
)

RULES = SizingRules()


def test_plausible_drop_floor_and_missing() -> None:
    assert plausible_drop(-0.40)[0] == pytest.approx(0.40)
    assert plausible_drop(-0.10)[0] == 0.25
    assert plausible_drop(0.05)[0] == 0.25  # mai un anno in perdita
    d, why = plausible_drop(None)
    assert d == 0.50 and "storia" in why


def test_size_example_from_design() -> None:
    s = position_size(RULES, -0.40, price_eur=100.0)
    assert s.weight == pytest.approx(0.05)
    assert s.amount_eur == pytest.approx(500.0)
    assert s.shares == 5
    assert s.risk_amount_eur == pytest.approx(200.0)  # 2% di 10.000
    assert s.limited_by == []


def test_size_caps() -> None:
    # calo minimo 25% -> 8%, sotto il tetto del 10%
    assert position_size(RULES, -0.05, 50.0).weight == pytest.approx(0.08)
    # rischio 3% -> 12%, tagliato al 10% per titolo
    s = position_size(SizingRules(risk_per_position=0.03), -0.05, 50.0)
    assert s.weight == pytest.approx(0.10) and "titolo" in s.limited_by[0]
    # gia' 6% nel titolo -> resta il 4%
    assert position_size(RULES, -0.40, 50.0, already_stock_eur=600).weight == pytest.approx(0.04)
    # settore gia' al 28% -> resta il 2%
    s = position_size(RULES, -0.40, 50.0, already_sector_eur=2800)
    assert s.weight == pytest.approx(0.02) and "settore" in s.limited_by[-1]
    full = position_size(RULES, -0.40, 50.0, already_sector_eur=3500)
    assert full.weight == 0 and full.amount_eur == 0 and full.notes


def test_size_without_price_or_too_expensive() -> None:
    assert position_size(RULES, -0.40, None).shares is None
    s = position_size(RULES, -0.40, 900.0)
    assert s.shares == 0 and "neanche un'azione" in s.notes[0]


def test_effective_entry() -> None:
    assert effective_entry(90.0, 80.0) == (90.0, "tuo")
    assert effective_entry(None, 80.0) == (80.0, "calcolato")
    assert effective_entry(None, None) == (None, None)


def _input(**kw: object) -> CheckInput:
    sizing = position_size(RULES, -0.40, 100.0)
    base: dict[str, object] = {
        "id": "AAA",
        "sector": "Tecnologia",
        "judgment": "Qualita' a prezzo interessante",
        "evaluable": True,
        "price": 75.0,
        "currency": "USD",
        "computed_entry": 80.0,
        "personal_entry": None,
        "base_value": 100.0,
        "quality_level": "alta",
        "confidence_level": "media",
        "days_since_price": 1,
        "momentum_12_1": 0.05,
        "sizing": sizing,
        "amount_eur": sizing.amount_eur,
    }
    base.update(kw)
    return CheckInput.model_validate(base)


FULL = Answers(
    tesi="Margini stabili e prezzo sotto il valore prudente.",
    uscita="Se il ROIC scende sotto il WACC per due anni",
    capisco_azienda=True,
    reggo_calo=True,
    non_fretta=True,
    letto_contro=True,
)


def _state(res: object, key: str) -> CheckState:
    return next(i.state for i in res.items if i.key == key)  # type: ignore[attr-defined]


def test_checklist_all_ok() -> None:
    res = run_checklist(_input(), FULL)
    assert res.outcome == "pronto", [i for i in res.items if i.state != "ok"]
    assert res.entry_source == "calcolato"


def test_checklist_manual_missing() -> None:
    res = run_checklist(_input(), Answers(tesi="corta"))
    assert res.outcome == "non_pronto"
    assert _state(res, "tesi") == CheckState.TODO
    assert _state(res, "reggo_calo") == CheckState.TODO
    assert "40%" in next(i.label for i in res.items if i.key == "reggo_calo")


def test_checklist_price_states() -> None:
    # sopra l'ingresso ma sotto il Base: attenzione
    res = run_checklist(_input(price=90.0), FULL)
    assert _state(res, "prezzo") == CheckState.WARN and res.outcome == "con_riserve"
    # sopra il Base: no
    assert _state(run_checklist(_input(price=110.0), FULL), "prezzo") == CheckState.NO
    # il tuo prezzo di ingresso vince su quello calcolato
    res = run_checklist(_input(price=90.0, personal_entry=95.0), FULL)
    assert _state(res, "prezzo") == CheckState.OK and res.entry_source == "tuo"
    # nessun prezzo di ingresso
    res = run_checklist(_input(computed_entry=None), FULL)
    assert _state(res, "prezzo") == CheckState.NO


def test_checklist_amount_and_caps() -> None:
    assert _state(run_checklist(_input(amount_eur=700.0), FULL), "importo") == CheckState.WARN
    assert _state(run_checklist(_input(amount_eur=900.0), FULL), "importo") == CheckState.NO
    res = run_checklist(_input(already_stock_eur=800.0), FULL)
    assert _state(res, "tetto_titolo") == CheckState.NO
    res = run_checklist(_input(already_sector_eur=2700.0), FULL)
    assert _state(res, "tetto_settore") == CheckState.NO


def test_checklist_warnings() -> None:
    res = run_checklist(
        _input(quality_level="bassa", confidence_level="bassa", days_since_price=12,
               momentum_12_1=-0.45),
        FULL,
    )  # fmt: skip
    for key in ("qualita", "confidenza", "dati", "andamento"):
        assert _state(res, key) == CheckState.WARN, key
    assert res.outcome == "con_riserve"
    not_eval = run_checklist(_input(evaluable=False, judgment="Non valutabile"), FULL)
    assert _state(not_eval, "valutabile") == CheckState.NO
    assert all(i.key != "andamento" for i in run_checklist(_input(momentum_12_1=None), FULL).items)
