"""Fondo di emergenza (ADR 0064)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from iip.engines.goals.emergency import EmergencyInput, Work, plan


def test_base_and_factors() -> None:
    p = plan(EmergencyInput(monthly_expenses_eur=2000, liquid_eur=10_000))
    assert p.months == 3 and p.target_eur == 6000
    assert p.investable_eur == 4000 and p.gap_eur == 0
    q = plan(EmergencyInput(monthly_expenses_eur=2000, work=Work.SELF, single_income=True,
                            dependents=5, homeowner=True, car=True, liquid_eur=5000,
                            monthly_saving_eur=500))  # fmt: skip
    # 3 + 3 autonomo + 1 reddito + 3 a carico (massimo) + 1 casa (l'auto non si somma) = 11
    assert q.months == 11 and len(q.reasons) == 5
    assert q.gap_eur == 17_000 and q.months_to_fill == pytest.approx(34)
    capped = plan(EmergencyInput(monthly_expenses_eur=1000, work=Work.FIXED_TERM,
                                 dependents=3, single_income=True, homeowner=True,
                                 extra_months=6))  # fmt: skip
    assert capped.months == 12 and capped.reasons[-1] == "limitato a 12 mesi"
    car = plan(EmergencyInput(monthly_expenses_eur=1000, car=True, extra_months=-1))
    assert car.months == 3 and car.months_to_fill is None


def test_input_checks() -> None:
    with pytest.raises(ValidationError):
        EmergencyInput(monthly_expenses_eur=0)
    with pytest.raises(ValidationError):
        EmergencyInput(monthly_expenses_eur=1000, work="boh")
