from __future__ import annotations

import numpy as np
import pytest

from iip.core.provenance import Nature
from iip.engines.fundamentals.statements import build_history
from iip.engines.valuation.bridge import base_from_statement, reference_metrics
from iip.engines.valuation.dcf import DcfAssumptions, DcfBase, linear_path, run_dcf
from iip.engines.valuation.inputs import Input, assumption
from iip.engines.valuation.scenarios import (
    Scenario,
    ScenarioName,
    implied_growth,
    run_scenarios,
    sensitivity,
)
from iip.engines.valuation.wacc import WaccInputs, beta_from_returns, compute_wacc
from tests.unit.engines_helpers import NOW, US, us_year


def obs(v: float, src: str = "test") -> Input:
    return Input(value=v, nature=Nature.OBSERVED, source=src)


BASE = DcfBase(currency="USD", revenue=obs(100), net_debt=obs(20), shares=obs(10))


def simple(**over: object) -> DcfAssumptions:
    data: dict[str, object] = dict(
        revenue_growth=(0.1,),
        ebit_margin=(0.2,),
        tax_rate=0.25,
        sales_to_capital=2.0,
        wacc=0.10,
        terminal_growth=0.02,
        mid_year=False,
    )
    data.update(over)
    return DcfAssumptions.model_validate(data)


class TestInputs:
    def test_assumption_is_labelled(self) -> None:
        a = assumption(0.05, "premio storico")
        assert a.nature is Nature.ASSUMPTION and a.source == "ipotesi"

    def test_source_required(self) -> None:
        with pytest.raises(ValueError, match="source"):
            Input(value=1, nature=Nature.OBSERVED, source=" ")

    def test_non_finite_rejected(self) -> None:
        with pytest.raises(ValueError):
            Input(value=float("nan"), nature=Nature.OBSERVED, source="x")


class TestWacc:
    def inputs(self, **over: Input) -> WaccInputs:
        d = dict(
            risk_free=obs(0.04, "fred:DGS10"),
            equity_risk_premium=assumption(0.05, "premio storico"),
            beta=obs(1.2),
            pre_tax_cost_of_debt=obs(0.05),
            tax_rate=obs(0.25),
            market_cap=obs(800),
            debt=obs(200),
        )
        d.update(over)
        return WaccInputs(**d)

    def test_formula(self) -> None:
        r = compute_wacc(self.inputs())
        assert r.cost_of_equity == pytest.approx(0.10)
        assert r.after_tax_cost_of_debt == pytest.approx(0.0375)
        assert r.weight_equity == pytest.approx(0.8)
        assert r.wacc == pytest.approx(0.0875)
        assert any("valore contabile" in w for w in r.warnings)

    def test_country_risk(self) -> None:
        r = compute_wacc(self.inputs(country_risk_premium=assumption(0.01, "Italia")))
        assert r.cost_of_equity == pytest.approx(0.11)

    def test_warnings_and_errors(self) -> None:
        r = compute_wacc(self.inputs(beta=obs(4.0)))
        assert any("beta" in w for w in r.warnings)
        with pytest.raises(ValueError, match="capitalizzazione"):
            compute_wacc(self.inputs(market_cap=obs(0)))
        with pytest.raises(ValueError, match="aliquota"):
            compute_wacc(self.inputs(tax_rate=obs(1.0)))


class TestBeta:
    def test_recovers_known_beta(self) -> None:
        rng = np.random.default_rng(0)
        x = rng.normal(0, 0.04, 120)
        y = 0.001 + 1.5 * x + rng.normal(0, 0.01, 120)
        b = beta_from_returns(y.tolist(), x.tolist())
        assert b.raw == pytest.approx(1.5, abs=0.05)
        assert b.adjusted == pytest.approx(2 / 3 * b.raw + 1 / 3)
        assert b.r_squared > 0.9 and b.observations == 120 and b.std_error > 0

    def test_validation(self) -> None:
        with pytest.raises(ValueError, match="almeno"):
            beta_from_returns([0.01] * 10, [0.02] * 10)
        with pytest.raises(ValueError, match="lunghezza"):
            beta_from_returns([0.01] * 30, [0.02] * 31)
        with pytest.raises(ValueError, match="costanti"):
            beta_from_returns([0.01 * i for i in range(30)], [0.02] * 30)


class TestDcf:
    def test_hand_computed(self) -> None:
        r = run_dcf(BASE, simple())
        p = r.projections[0]
        assert (p.revenue, p.ebit, p.nopat) == pytest.approx((110, 22, 16.5))
        assert p.reinvestment == pytest.approx(5) and p.fcff == pytest.approx(11.5)
        assert r.pv_explicit == pytest.approx(11.5 / 1.1)
        # FCFF anno 2 = 110*1,02*0,2*0,75*(1-0,02/0,10) = 13,464; TV = 13,464/0,08
        assert r.terminal_value == pytest.approx(168.3)
        assert r.pv_terminal == pytest.approx(168.3 / 1.1)
        assert r.equity_value == pytest.approx(r.enterprise_value - 20)
        assert r.value_per_share == pytest.approx(r.equity_value / 10)
        assert any("valore terminale pesa" in w for w in r.warnings)

    def test_mid_year_raises_value(self) -> None:
        assert (
            run_dcf(BASE, simple(mid_year=True)).pv_explicit > run_dcf(BASE, simple()).pv_explicit
        )

    def test_roic_equal_wacc_makes_growth_neutral(self) -> None:
        r = run_dcf(BASE, simple())
        nopat_next = 110 * 1.02 * 0.2 * 0.75
        assert r.terminal_value == pytest.approx(nopat_next / 0.10)

    def test_claims_subtracted(self) -> None:
        b = BASE.model_copy(update={"minority_interest": obs(5), "other_claims": obs(7)})
        assert run_dcf(b, simple()).equity_value == pytest.approx(
            run_dcf(BASE, simple()).equity_value - 12
        )

    @pytest.mark.parametrize(
        ("over", "msg"),
        [
            ({"terminal_growth": 0.098}, "crescita terminale"),
            ({"ebit_margin": (0.2, 0.2)}, "stessa lunghezza"),
            ({"sales_to_capital": 0}, "sales_to_capital"),
            ({"terminal_roic": 0.01}, "ROIC"),
            ({"revenue_growth": ()}, "orizzonte"),
        ],
    )
    def test_invalid_assumptions(self, over: dict[str, object], msg: str) -> None:
        with pytest.raises(ValueError, match=msg):
            simple(**over)

    def test_base_validation(self) -> None:
        with pytest.raises(ValueError, match="ricavi"):
            DcfBase(currency="USD", revenue=obs(0), net_debt=obs(0), shares=obs(1))

    def test_growth_warning_and_losses(self) -> None:
        r = run_dcf(BASE, simple(terminal_growth=0.05, ebit_margin=(-0.1,)))
        assert any("oltre" in w for w in r.warnings)
        assert r.projections[0].nopat == pytest.approx(-11)  # nessuno scudo fiscale

    def test_linear_path(self) -> None:
        assert linear_path(0.10, 0.02, 5) == pytest.approx([0.10, 0.08, 0.06, 0.04, 0.02])
        assert linear_path(0.1, 0.03, 1) == [0.03]


def scen(name: ScenarioName, g: float, m: float, p: float | None = None) -> Scenario:
    return Scenario(
        name=name,
        assumptions=simple(
            revenue_growth=tuple(linear_path(g, 0.03, 5)),
            ebit_margin=tuple(linear_path(m, m, 5)),
            rationale=name.value,
        ),
        probability=p,
    )


class TestScenarios:
    def three(self, probs: tuple[float | None, ...] = (None, None, None)) -> list[Scenario]:
        return [
            scen(ScenarioName.BEAR, 0.0, 0.12, probs[0]),
            scen(ScenarioName.BASE, 0.06, 0.18, probs[1]),
            scen(ScenarioName.BULL, 0.12, 0.24, probs[2]),
        ]

    def test_ordered_with_upside_and_expected_value(self) -> None:
        r = run_scenarios(BASE, self.three((0.25, 0.5, 0.25)), price=obs(15, "tiingo close"))
        v = r.per_share()
        assert v[ScenarioName.BEAR] < v[ScenarioName.BASE] < v[ScenarioName.BULL]
        assert r.upside[ScenarioName.BASE] == pytest.approx(v[ScenarioName.BASE] / 15 - 1)
        expected = (
            0.25 * v[ScenarioName.BEAR] + 0.5 * v[ScenarioName.BASE] + 0.25 * v[ScenarioName.BULL]
        )
        assert r.expected_value_per_share == pytest.approx(expected)
        assert not any("ordinati" in w for w in r.warnings)

    def test_requires_all_three(self) -> None:
        with pytest.raises(ValueError, match="bear, base e bull"):
            run_scenarios(BASE, self.three()[:2])

    def test_probabilities_validated(self) -> None:
        with pytest.raises(ValueError, match="sommare"):
            run_scenarios(BASE, self.three((0.5, 0.5, 0.5)))
        with pytest.raises(ValueError, match="tutti"):
            run_scenarios(BASE, self.three((0.5, None, None)))

    def test_misordered_warns(self) -> None:
        s = self.three()
        s[0], s[2] = (
            s[2].model_copy(update={"name": ScenarioName.BEAR}),
            s[0].model_copy(update={"name": ScenarioName.BULL}),
        )
        assert any("ordinati" in w for w in run_scenarios(BASE, s).warnings)

    def test_sensitivity_grid(self) -> None:
        grid = sensitivity(BASE, simple(), [0.08, 0.10], [0.02, 0.078])
        assert grid[0][1] is None  # crescita troppo vicina al WACC
        assert grid[1][0] == pytest.approx(run_dcf(BASE, simple()).value_per_share)
        assert grid[0][0] is not None and grid[0][0] > grid[1][0]

    def test_implied_growth_roundtrip(self) -> None:
        a = simple(revenue_growth=(0.05,) * 5, ebit_margin=(0.25,) * 5)
        price = run_dcf(BASE, a).value_per_share
        g = implied_growth(BASE, a, price)
        assert g == pytest.approx(0.05, abs=1e-4)
        assert implied_growth(BASE, a, price * 1000) is None


class TestBridge:
    def test_base_from_statement_traceable(self) -> None:
        h = build_history(us_year(2023) + us_year(2024), US, NOW)
        b = base_from_statement(h.years[-1])
        assert b.revenue.value == pytest.approx(1100)
        assert b.net_debt.value == pytest.approx(300)
        assert b.shares.value == pytest.approx(100)
        assert b.net_debt.nature is Nature.DERIVED
        assert "10-K FY2024" in b.revenue.source
        assert b.other_claims is None

    def test_missing_items(self) -> None:
        facts = [f for f in us_year(2024) if "Cash" not in f.metric]
        h = build_history(facts, US, NOW)
        with pytest.raises(ValueError, match="net_debt"):
            base_from_statement(h.years[-1])
        with pytest.raises(ValueError, match="leasing"):
            base_from_statement(
                build_history(us_year(2024), US, NOW).years[-1], include_leases=True
            )

    def test_reference_metrics(self) -> None:
        h = build_history(us_year(2022) + us_year(2023) + us_year(2024), US, NOW)
        m = reference_metrics(h)
        assert m.years_used == 3
        assert m.ebit_margin == pytest.approx(0.2)
        assert m.tax_rate == pytest.approx(0.2)
        assert m.revenue_cagr is not None and 0.09 < m.revenue_cagr < 0.11
