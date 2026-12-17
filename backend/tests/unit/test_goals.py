"""PAC sullo storico e simulatore di obiettivi (ADR 0040)."""

from __future__ import annotations

from datetime import date, timedelta

import numpy as np
import pytest

from iip.engines.goals.montecarlo import GoalSpec, simulate_goal
from iip.engines.goals.pac import PacSpec, rolling_pac, simulate_pac

NO_COSTS = {"tax_rate": 0.0, "stamp_duty": 0.0}


def flat_levels(start: date, days: int, daily: float = 0.0) -> list[tuple[date, float]]:
    out, lv, d = [], 100.0, start
    for _ in range(days):
        if d.weekday() < 5:
            out.append((d, lv))
            lv *= 1 + daily
        d += timedelta(days=1)
    return out


def test_pac_flat_market_returns_what_was_paid() -> None:
    lv = flat_levels(date(2020, 1, 1), 400)
    out = simulate_pac(
        lv, PacSpec(amount_eur=100, **NO_COSTS), date(2020, 1, 1), date(2020, 12, 31)
    )
    assert out.payments == 12 and out.invested_eur == 1200
    assert out.value_eur == pytest.approx(1200) and out.irr == pytest.approx(0, abs=1e-6)
    assert out.lump_value_eur == pytest.approx(1200)


def test_pac_buys_first_session_from_chosen_day_and_pays_fees() -> None:
    lv = flat_levels(date(2021, 1, 1), 200)  # 1 gennaio 2021 venerdi'
    out = simulate_pac(lv, PacSpec(amount_eur=100, fee_eur=2, day_of_month=2, **NO_COSTS),
                       date(2021, 1, 1), date(2021, 3, 31))  # fmt: skip
    assert out.payments == 3 and out.fees_eur == 6 and out.value_eur == pytest.approx(294)
    assert out.curve[0].invested == 0  # 1/1: nessun acquisto, si compra lunedi' 4/1


def test_rising_market_lump_sum_beats_pac_and_tax_applies() -> None:
    lv = flat_levels(date(2020, 1, 1), 800, daily=0.0005)
    spec = PacSpec(amount_eur=100)
    out = simulate_pac(lv, spec, date(2020, 1, 1), date(2021, 12, 31))
    assert out.lump_net_value_eur > out.net_value_eur > out.invested_eur
    assert out.tax_eur == pytest.approx((out.value_eur - out.invested_eur) * 0.26)
    assert out.stamp_eur > 0 and out.irr is not None and out.irr > 0
    roll = rolling_pac(lv, spec, 1)
    assert roll["prove"] and roll["quota_sopra_versato"] == 1.0


def test_pac_needs_history() -> None:
    with pytest.raises(ValueError):
        simulate_pac([], PacSpec(amount_eur=1), date(2020, 1, 1), date(2020, 2, 1))


def _spec(**kw: float) -> GoalSpec:
    base = {"years": 10, "target_eur": 30_000, "monthly_eur": 200, "simulations": 2000,
            "inflation": 0.0, "annual_costs": 0.0, "stamp_duty": 0.0, "tax_rate": 0.0}  # fmt: skip
    return GoalSpec(**(base | kw))


def test_goal_zero_returns_is_deterministic() -> None:
    r = [0.0] * 60
    out = simulate_goal(r, _spec(target_eur=24_000))
    assert out.probability == 1.0 and out.final_real_percentiles[50] == pytest.approx(24_000)
    miss = simulate_goal(r, _spec(target_eur=30_000))
    assert miss.probability == 0.0 and miss.shortfall_median_eur == pytest.approx(6000)
    assert miss.monthly_for_80 == pytest.approx(250, abs=1.0)


def test_goal_inflation_tax_and_prudent_variant() -> None:
    rng = np.random.default_rng(1)
    r = list(rng.normal(0.012, 0.04, 120))  # circa 15% annuo: storia "troppo bella"
    hist = simulate_goal(r, _spec())
    prud = simulate_goal(r, _spec(prudent_return=0.03), "prudente")
    assert prud.mean_annual_return == pytest.approx(0.03, abs=1e-9)
    assert prud.probability < hist.probability
    taxed = simulate_goal(r, _spec(tax_rate=0.26, inflation=0.02))
    assert taxed.final_real_percentiles[50] < hist.final_real_percentiles[50]
    assert len(hist.path_real_percentiles) == 10
    with pytest.raises(ValueError, match="almeno 24"):
        simulate_goal(r[:10], _spec())


def test_rule_pac_buys_more_after_drops_with_same_savings() -> None:
    from datetime import date, timedelta

    from iip.engines.goals.pac import PacSpec, multiplier, simulate_pac

    start = date(2020, 1, 1)
    days = [start + timedelta(days=k) for k in range(0, 3 * 365)]

    # sale per un anno, crolla del 30% e torna su
    def lv(k: int) -> float:
        if k < 365:
            return 100 + k * 0.05
        if k < 450:
            return 118.25 * (1 - 0.30 * (k - 365) / 85)
        return 82.8 + (k - 450) * 0.08

    levels = [(d, lv(k)) for k, d in enumerate(days)]
    assert multiplier(levels, 300) == 0.5  # vicino ai massimi
    assert multiplier(levels, 449) == 2.0  # -30% dal massimo
    fixed = simulate_pac(levels, PacSpec(amount_eur=100, tax_rate=0), days[0], days[-1])
    ruled = simulate_pac(
        levels, PacSpec(amount_eur=100, tax_rate=0, rule="cali"), days[0], days[-1]
    )
    assert ruled.invested_eur == fixed.invested_eur  # stessi versamenti
    assert ruled.boosted > 0 and ruled.reduced > 0
    assert ruled.cash_left_eur >= 0
    assert ruled.net_value_eur > fixed.net_value_eur  # qui comprare nei cali conviene
