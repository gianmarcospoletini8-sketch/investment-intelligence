"""Prove di stress ed esposizioni (Fase 4.3, ADR 0022)."""

from __future__ import annotations

from datetime import date, timedelta

import numpy as np
import pytest

from iip.engines.backtest.data import BacktestData, FxPoint, InstrumentInput
from iip.engines.portfolio.spec import PortfolioSpec
from iip.engines.portfolio.stress import (
    StressSpec,
    compute_stress,
    concentration,
    factor_exposure,
    fx_scenario,
    historical_scenario,
    market_scenario,
    monthly_from_daily,
    rates_scenario,
    weekly_returns,
)
from tests.unit.test_backtest import NOW, bdays, inst, make_bars, random_walk


def test_weekly_returns_compound_by_iso_week() -> None:
    days = bdays(date(2024, 1, 1), 10)  # due settimane piene, lun-ven
    daily = np.array([[0.01], [0.01], [0.0], [0.0], [0.0], [-0.02], [0.0], [0.0], [0.0], [0.0]])
    ends, w = weekly_returns(days, daily)
    assert ends == [date(2024, 1, 5), date(2024, 1, 12)]
    assert w[0, 0] == pytest.approx(1.01**2 - 1)
    assert w[1, 0] == pytest.approx(-0.02)


def _lv(start: date, values: list[float]) -> tuple[list[date], list[float]]:
    days = bdays(start, len(values))
    return days, values


def test_historical_scenario_with_partial_coverage() -> None:
    a_days = bdays(date(2020, 1, 1), 80)
    a_vals = [100.0] * len(a_days)
    for i, d in enumerate(a_days):
        if d >= date(2020, 3, 23):
            a_vals[i] = 70.0
    b_days = bdays(date(2021, 1, 4), 50)  # quotato dopo la crisi
    levels = {"A": (a_days, a_vals), "B": (b_days, [10.0] * 50)}
    s = historical_scenario(
        {"A": 0.5, "B": 0.4},
        levels,
        {"A": (a_days, a_vals)},
        {"A": 1.0},
        "Pandemia 2020",
        date(2020, 2, 19),
        date(2020, 3, 23),
        10_000,
    )
    assert s.impact == pytest.approx(0.5 * -0.30)
    assert s.impact_eur == pytest.approx(-1_500)
    assert s.coverage == pytest.approx(0.5 / 0.9)
    assert s.benchmark_move == pytest.approx(-0.30)
    assert "B" in s.notes[0] and "parziale" in s.notes[0]
    none = historical_scenario(
        {"B": 1.0},
        levels,
        {},
        {},
        "Crisi finanziaria 2008",
        date(2007, 10, 9),
        date(2009, 3, 9),
        10_000,
    )
    assert none.impact is None and none.reason and "B (prezzi dal 2021-01-04)" in none.reason


def test_fx_scenario_translation_only() -> None:
    s = fx_scenario({"U": 0.6, "E": 0.3}, {"U": "USD", "E": "EUR"}, 0.10, 1_000)
    assert s.impact == pytest.approx(0.6 * (1 / 1.1 - 1))
    down = fx_scenario({"U": 0.6, "E": 0.3}, {"U": "USD", "E": "EUR"}, -0.10, 1_000)
    assert down.impact == pytest.approx(0.6 * (1 / 0.9 - 1))
    assert next(r for r in s.rows if r.instrument == "E").contribution == 0


def test_market_scenario_uses_beta_to_benchmark() -> None:
    rng = np.random.default_rng(3)
    bench = rng.normal(0, 0.02, 100)
    ends = [date(2024, 1, 5) + timedelta(weeks=i) for i in range(100)]
    weekly = {"A": 2 * bench, "B": 0.5 * bench + rng.normal(0, 0.001, 100)}
    s = market_scenario({"A": 0.3, "B": 0.6}, ends, weekly, bench, -0.2, 1_000, "100% SPY")
    a = next(r for r in s.rows if r.instrument == "A")
    assert a.sensitivity == pytest.approx(2.0)
    assert a.move == pytest.approx(-0.4)
    assert s.impact == pytest.approx(0.3 * -0.4 + 0.6 * 0.5 * -0.2, abs=0.005)
    assert "beta del portafoglio" in s.notes[0]
    no_bench = market_scenario({"A": 1.0}, ends, weekly, None, -0.2, 1_000, None)
    assert no_bench.impact is None and no_bench.reason


def test_rates_scenario_regression_on_yield_changes() -> None:
    n = 120
    ends = [date(2023, 1, 6) + timedelta(weeks=i) for i in range(n)]
    rng = np.random.default_rng(4)
    dy = rng.normal(0, 0.1, n)  # punti percentuali
    levels = 3 + np.cumsum(dy)
    yields = {"USD": [(d, float(v)) for d, v in zip(ends, levels, strict=True)]}
    changes = np.concatenate([[0.0], np.diff(levels)])
    weekly = {"U": -0.05 * changes, "E": rng.normal(0, 0.01, n)}
    s = rates_scenario(
        {"U": 0.5, "E": 0.5},
        {"U": "USD", "E": "EUR"},
        ends,
        weekly,
        yields,
        {"USD": "Treasury 10 anni"},
        100,
        1_000,
    )
    u = next(r for r in s.rows if r.instrument == "U")
    assert u.sensitivity == pytest.approx(-0.05, abs=1e-9)
    assert u.move == pytest.approx(-0.05)
    assert s.impact == pytest.approx(0.5 * -0.05)
    assert s.coverage == pytest.approx(0.5)
    assert any("E (nessun tasso per EUR)" in x for x in s.notes)


def test_concentration() -> None:
    c = concentration({"A": 0.25, "B": 0.25, "C": 0.25, "D": 0.15}, 0.2)
    assert c.positions == 4
    shares = np.array([0.25, 0.25, 0.25, 0.15]) / 0.9
    assert c.herfindahl == pytest.approx(float((shares**2).sum()))
    assert c.effective_positions == pytest.approx(1 / c.herfindahl)
    assert c.top3_share == pytest.approx(0.75)
    assert [k for k, _ in c.over_limit] == ["A", "B", "C"]


def _monthly_daily(months: list[float], start: date) -> tuple[list[date], list[float]]:
    """Rendimento di ogni mese tutto sull'ultima seduta; il primo mese serve da avvio."""
    days = bdays(start, 23 * (len(months) + 2))
    out = [0.0] * len(days)
    by_month: dict[tuple[int, int], int] = {}
    for i, d in enumerate(days):
        by_month[(d.year, d.month)] = i
    keys = sorted(by_month)[1 : len(months) + 1]
    for k, r in zip(keys, months, strict=True):
        out[by_month[k]] = r
    return days, out


def test_monthly_from_daily_complete_months_only() -> None:
    days, daily = _monthly_daily([0.02, -0.01, 0.03], date(2024, 1, 15))
    m = monthly_from_daily(days, daily, date(2024, 4, 30))
    assert [d for d, _ in m] == [date(2024, 2, 29), date(2024, 3, 31), date(2024, 4, 30)]
    assert [r for _, r in m] == pytest.approx([0.02, -0.01, 0.03])


def test_factor_exposure_recovers_betas() -> None:
    rng = np.random.default_rng(5)
    t = 60
    names = ("Mkt-RF", "SMB", "HML", "RMW", "CMA", "Mom")
    f = {n: rng.normal(0, 0.04, t) for n in names}
    rf = 0.002
    target = rf + 1.2 * f["Mkt-RF"] + 0.3 * f["SMB"] + rng.normal(0, 0.002, t)
    days, daily = _monthly_daily(list(target), date(2019, 12, 2))
    months = [d for d, _ in monthly_from_daily(days, daily, days[-1])][:t]
    table = {d: {**{n: float(f[n][i]) for n in names}, "RF": rf} for i, d in enumerate(months)}
    fx = [(d, 1.1) for d in bdays(date(2019, 11, 1), 2000)]
    exp, reason = factor_exposure(days, daily, days[-1], fx, table, "US")
    assert exp is not None, reason
    betas = {c.name: c.value for c in exp.regression.betas}
    assert betas["Mkt-RF"] == pytest.approx(1.2, abs=0.03)
    assert betas["SMB"] == pytest.approx(0.3, abs=0.03)
    assert exp.regression.months == t


def test_compute_stress_end_to_end() -> None:
    days = bdays(date(2019, 1, 2), 1500)
    bench = random_walk(7, len(days), vol=0.01)
    a = [x * 1.0 for x in bench]
    u_closes = random_walk(8, len(days), vol=0.012)
    usd = InstrumentInput(
        instrument="U", currency="USD", bars=make_bars("U", days, u_closes, currency="USD")
    )
    fx = tuple(FxPoint(d, 1.1, NOW.replace(year=2018)) for d in days)
    data = BacktestData(
        instruments={"A": inst("A", days, a), "U": usd, "BM": inst("BM", days, bench)},
        fx={"USD": fx},
        data_as_of=NOW,
    )
    end = days[-1]
    steps = np.random.default_rng(9).normal(0, 0.03, len(days))
    yields = {"EUR": [(d, 2.0 + float(x)) for d, x in zip(days, np.cumsum(steps), strict=True)]}
    rep, reason = compute_stress(
        data,
        {"A": 0.5, "U": 0.4},
        10_000,
        end,
        StressSpec(),
        bench_weights={"BM": 1.0},
        yields=yields,
        yield_labels={"EUR": "BCE 10 anni"},
    )
    assert rep is not None, reason
    by = {s.name: s for s in rep.scenarios}
    assert by["Crisi finanziaria 2008"].impact is None
    covid = by["Pandemia 2020"]
    assert covid.impact is not None and covid.coverage == pytest.approx(1.0)
    # A replica il benchmark: nella crisi si muove come lui
    a_row = next(r for r in covid.rows if r.instrument == "A")
    assert a_row.move == pytest.approx(covid.benchmark_move, abs=1e-6)
    market = next(s for s in rep.scenarios if s.kind == "mercato")
    a_mkt = next(r for r in market.rows if r.instrument == "A")
    assert a_mkt.sensitivity == pytest.approx(1.0, abs=1e-4)
    assert {s.kind for s in rep.scenarios} == {"storico", "mercato", "cambio", "tassi"}
    rates = next(s for s in rep.scenarios if s.kind == "tassi")
    assert rates.coverage == pytest.approx(0.5 / 0.9)  # U in dollari senza tasso USD
    assert rep.concentration.positions == 2
    assert rep.factors is None and rep.factors_reason


def test_stress_block_in_portfolio_spec() -> None:
    s = PortfolioSpec.model_validate(
        {
            "nome": "x",
            "dal": "2022-01-03",
            "pesi": {"A": 0.5},
            "stress": {
                "mercato": -0.3,
                "scenari": [{"nome": "mio", "dal": "2023-03-01", "al": "2023-03-20"}],
            },
        }
    )
    assert s.stress.mercato == -0.3
    assert s.stress.historical()[-1][0] == "mio"
    with pytest.raises(ValueError):
        PortfolioSpec.model_validate(
            {"nome": "x", "dal": "2022-01-03", "pesi": {"A": 0.5}, "stress": {"cambio": 0}}
        )
