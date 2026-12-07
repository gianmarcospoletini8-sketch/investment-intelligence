from __future__ import annotations

import math
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest

from iip.core.periods import FRANKFURT
from iip.core.provenance import Nature, Provenance
from iip.dal.adapters import ecb_yc
from iip.dal.contracts import ProviderError
from iip.dal.models import CorporateAction, CorporateActionKind, PriceAdjustment, PriceBar
from iip.engines.fundamentals.statements import build_history
from iip.engines.market import (
    RateConvention,
    aligned_weekly_returns,
    annual_effective,
    convert,
    split_adjusted_closes,
)
from iip.engines.valuation.bridge import ReferenceMetrics, reference_metrics
from iip.engines.valuation.dcf import run_dcf
from iip.engines.valuation.defaults import default_scenarios
from iip.engines.valuation.scenarios import ScenarioName, run_scenarios
from tests.unit.engines_helpers import NOW, US, us_year
from tests.unit.test_valuation import BASE

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
PROV = Provenance(source_id="tiingo", nature=Nature.OBSERVED, known_at=NOW, retrieved_at=NOW)


def bar(d: date, close: float, adj: PriceAdjustment = PriceAdjustment.RAW) -> PriceBar:
    return PriceBar(
        instrument="X",
        trade_date=d,
        open=None,
        high=None,
        low=None,
        close=Decimal(str(close)),
        volume=None,
        currency="USD",
        adjustment=adj,
        provenance=PROV,
    )


class TestEcbYieldCurve:
    def test_parse(self) -> None:
        text = (FIXTURES / "ecb_yc_example.csv").read_text()
        res = ecb_yc.parse_csv(text, "10Y", lambda: NOW)
        assert [f.value for f in res.facts] == [Decimal("2.6512345"), Decimal("2.6634567")]
        assert res.missing == 1 and len(res.quarantined) == 1
        f = res.facts[0]
        assert f.subject == "ECB:YC_AAA" and f.metric == "spot_10Y"
        assert f.provenance.known_at == datetime(2026, 12, 2, 12, 0, tzinfo=FRANKFURT)
        assert f.provenance.known_at_is_estimated

    def test_not_yet_published_quarantined(self) -> None:
        text = (FIXTURES / "ecb_yc_example.csv").read_text()
        res = ecb_yc.parse_csv(text, "10Y", lambda: datetime(2026, 12, 3, 9, tzinfo=UTC))
        assert len(res.facts) == 1  # la curva del 3/12 non era ancora pubblicata

    def test_errors(self) -> None:
        with pytest.raises(ProviderError):
            ecb_yc.parse_csv("A,B\n1,2\n", "10Y")
        with pytest.raises(ValueError, match="scadenza"):
            ecb_yc.metric_for("10 anni")


class TestRates:
    def test_conventions(self) -> None:
        assert annual_effective(3.0, RateConvention.ANNUAL) == pytest.approx(0.03)
        assert annual_effective(3.0, RateConvention.CONTINUOUS) == pytest.approx(math.e**0.03 - 1)
        assert annual_effective(4.0, RateConvention.SEMIANNUAL_BOND_EQUIVALENT) == pytest.approx(
            0.0404
        )

    def test_convert(self) -> None:
        rates = {"USD": 1.10, "GBP": 0.85}
        assert convert(110, "USD", "EUR", rates) == pytest.approx(100)
        assert convert(100, "EUR", "GBP", rates) == pytest.approx(85)
        assert convert(110, "USD", "GBP", rates) == pytest.approx(85)
        assert convert(5, "USD", "USD", {}) == 5
        with pytest.raises(ValueError, match="CHF"):
            convert(1, "CHF", "EUR", rates)


class TestSplits:
    def test_raw_prices_adjusted_before_split(self) -> None:
        split = CorporateAction(
            instrument="X",
            ex_date=date(2026, 1, 3),
            kind=CorporateActionKind.SPLIT,
            value=Decimal(4),
            currency=None,
            provenance=PROV,
        )
        bars = [bar(date(2026, 1, 2), 400), bar(date(2026, 1, 3), 101)]
        assert split_adjusted_closes(bars, [split]) == [
            (date(2026, 1, 2), 100.0),
            (date(2026, 1, 3), 101.0),
        ]

    def test_adjusted_used_as_is_unknown_refused(self) -> None:
        assert split_adjusted_closes([bar(date(2026, 1, 2), 5, PriceAdjustment.SPLIT)], []) == [
            (date(2026, 1, 2), 5.0)
        ]
        with pytest.raises(ValueError, match="sconosciuta"):
            split_adjusted_closes([bar(date(2026, 1, 2), 5, PriceAdjustment.UNKNOWN)], [])
        mixed = [bar(date(2026, 1, 2), 5), bar(date(2026, 1, 5), 5, PriceAdjustment.SPLIT)]
        with pytest.raises(ValueError, match="diverse"):
            split_adjusted_closes(mixed, [])
        assert split_adjusted_closes([], []) == []


class TestWeeklyReturns:
    def test_aligned_and_gaps_skipped(self) -> None:
        mondays = [date(2026, 1, 5) + timedelta(weeks=i) for i in range(5)]
        stock = [(d, 100.0 + i) for i, d in enumerate(mondays)]
        market = [(d, 50.0) for i, d in enumerate(mondays) if i != 2]  # settimana 3 mancante
        rs, rm = aligned_weekly_returns(stock, market)
        assert len(rs) == len(rm) == 2  # (1->2) e (4->5); le coppie con il buco saltano
        assert rs[0] == pytest.approx(101 / 100 - 1)

    def test_last_close_of_week(self) -> None:
        days = [date(2026, 1, 5) + timedelta(days=i) for i in range(12)]
        s = [(d, float(i)) for i, d in enumerate(days, start=1)]
        rs, _ = aligned_weekly_returns(s, s)
        assert rs == [pytest.approx(12 / 7 - 1)]


class TestDefaultScenarios:
    def ref(self) -> ReferenceMetrics:
        return reference_metrics(
            build_history(us_year(2022) + us_year(2023) + us_year(2024), US, NOW)
        )

    def test_rules(self) -> None:
        sc = {s.name: s for s in default_scenarios(self.ref(), 0.09, 0.04, 0.2)}
        base = sc[ScenarioName.BASE].assumptions
        assert base.terminal_growth == pytest.approx(0.025)  # min(rf, 2,5%)
        assert base.revenue_growth[-1] == pytest.approx(0.025)
        ref = self.ref()
        assert ref.latest_revenue_growth is not None and ref.latest_ebit_margin == 0.2
        g0 = (ref.revenue_cagr + ref.latest_revenue_growth) / 2  # storica e ultimo anno
        assert len(base.revenue_growth) == 10
        assert base.revenue_growth[:3] == pytest.approx((g0,) * 3)  # poi rallenta
        assert base.revenue_growth[3] < g0
        assert base.ebit_margin == pytest.approx((0.2,) * 10)
        assert sc[ScenarioName.BEAR].assumptions.wacc == pytest.approx(0.10)
        assert sc[ScenarioName.BULL].assumptions.ebit_margin[0] == pytest.approx(0.23)
        assert "mediana storica" in base.rationale
        # ROIC mediano: NOPAT / media del capitale investito (servono due esercizi).
        assert self.ref().roic == pytest.approx(0.1527, rel=1e-3)
        assert base.terminal_roic == pytest.approx(0.09 + 0.5 * (self.ref().roic - 0.09))
        assert sum(s.probability or 0 for s in sc.values()) == pytest.approx(1)
        v = run_scenarios(BASE, list(sc.values())).per_share()
        assert v[ScenarioName.BEAR] < v[ScenarioName.BASE] < v[ScenarioName.BULL]

    def test_low_rate_and_clamps(self) -> None:
        ref = self.ref().model_copy(update={"revenue_cagr": 0.9, "sales_to_capital": None})
        sc = {s.name: s for s in default_scenarios(ref, 0.09, 0.01, 0.2)}
        base = sc[ScenarioName.BASE].assumptions
        assert base.terminal_growth == pytest.approx(0.01)
        assert base.revenue_growth[0] == pytest.approx(0.25)
        assert base.sales_to_capital == 1.5 and "ipotesi" in base.rationale
        assert run_dcf(BASE, base).value_per_share > 0

    def test_terminal_roic_keeps_part_of_the_edge(self) -> None:
        from iip.engines.valuation.defaults import terminal_roic

        ref = self.ref().model_copy(update={"roic": 0.49})
        sc = {s.name: s.assumptions for s in default_scenarios(ref, 0.09, 0.04, 0.2)}
        assert sc[ScenarioName.BEAR].terminal_roic == pytest.approx(0.10)  # = WACC Bear
        assert sc[ScenarioName.BASE].terminal_roic == pytest.approx(0.09 + 0.5 * 0.40)
        assert sc[ScenarioName.BULL].terminal_roic == pytest.approx(0.085 + 0.75 * 0.405)
        assert "ROIC terminale 29,0%" in sc[ScenarioName.BASE].rationale.replace(".", ",")
        # Tetto, ROIC sotto il WACC, storico mancante.
        assert terminal_roic(2.0, 0.09, 0.75) == pytest.approx(0.5)
        assert terminal_roic(0.05, 0.09, 0.5) == pytest.approx(0.09)
        assert terminal_roic(None, 0.09, 0.5) == pytest.approx(0.09)
        # Un vantaggio duraturo vale di piu' della crescita senza rendimento extra.
        no_edge = default_scenarios(ref.model_copy(update={"roic": None}), 0.09, 0.04, 0.2)
        v_edge = run_dcf(BASE, sc[ScenarioName.BASE]).value_per_share
        assert v_edge > run_dcf(BASE, no_edge[1].assumptions).value_per_share

    def test_recent_years_weigh_more(self) -> None:
        from iip.engines.valuation.defaults import growth_path

        ref = self.ref().model_copy(
            update={
                "revenue_cagr": 0.05,
                "latest_revenue_growth": 0.15,
                "ebit_margin": 0.30,
                "latest_ebit_margin": 0.34,
            }
        )
        base = default_scenarios(ref, 0.09, 0.04, 0.2)[1].assumptions
        assert base.revenue_growth[0] == pytest.approx(0.10)
        assert base.ebit_margin[0] == pytest.approx(0.32)
        assert "ultimo anno 15,0%" in base.rationale.replace(".", ",")
        assert growth_path(0.10, 0.02) == pytest.approx(
            [0.10, 0.10, 0.10, 0.0886, 0.0771, 0.0657, 0.0543, 0.0429, 0.0314, 0.02], abs=1e-4
        )
        # Senza l'ultimo anno si usa solo lo storico.
        only = ref.model_copy(update={"latest_revenue_growth": None, "latest_ebit_margin": None})
        b2 = default_scenarios(only, 0.09, 0.04, 0.2)[1].assumptions
        assert b2.revenue_growth[0] == pytest.approx(0.05) and b2.ebit_margin[0] == 0.30

    def test_requires_history(self) -> None:
        with pytest.raises(ValueError, match="margine"):
            default_scenarios(self.ref().model_copy(update={"ebit_margin": None}), 0.09, 0.04, 0.2)
        with pytest.raises(ValueError, match="due esercizi"):
            default_scenarios(self.ref().model_copy(update={"revenue_cagr": None}), 0.09, 0.04, 0.2)
