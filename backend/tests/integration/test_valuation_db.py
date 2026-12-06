"""Valutazione completa sul database: prezzi, tassi, cambi, beta, registrazione del calcolo."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import numpy as np
import pytest
from sqlalchemy import text

from iip.analysis.valuation import ValuationRequest, run_valuation
from iip.core.periods import Period, PeriodType
from iip.core.provenance import Nature, Provenance
from iip.core.units import Unit, UnitKind
from iip.dal.adapters import ecb_fx, fred
from iip.dal.models import Fact, PriceAdjustment, PriceBar
from iip.db.repository import Repository
from iip.engines.valuation.scenarios import ScenarioName
from tests.integration.conftest import URL  # noqa: F401
from tests.unit.engines_helpers import US, us_year

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not URL, reason="IIP_TEST_DATABASE_URL non impostata"),
]

AS_OF = datetime(2025, 12, 31, 23, 0, tzinfo=UTC)


def _prov(source: str, d: date) -> Provenance:
    t = datetime(d.year, d.month, d.day, 22, tzinfo=UTC)
    return Provenance(source_id=source, nature=Nature.OBSERVED, known_at=t, retrieved_at=t)


def _bars(instrument: str, closes: list[tuple[date, float]], ccy: str = "USD") -> list[PriceBar]:
    return [
        PriceBar(
            instrument=instrument,
            trade_date=d,
            open=None,
            high=None,
            low=None,
            close=Decimal(str(round(c, 4))),
            volume=None,
            currency=ccy,
            adjustment=PriceAdjustment.RAW,
            provenance=_prov("tiingo", d),
        )
        for d, c in closes
    ]


def _series() -> tuple[list[tuple[date, float]], list[tuple[date, float]]]:
    rng = np.random.default_rng(7)
    days = [date(2023, 12, 1) + timedelta(days=i) for i in range(760)]
    days = [d for d in days if d.weekday() < 5 and d <= AS_OF.date()]
    m_ret = rng.normal(0.0004, 0.01, len(days))
    s_ret = 1.3 * m_ret + rng.normal(0, 0.004, len(days))
    m = 400 * np.cumprod(1 + m_ret)
    s = 15 * np.cumprod(1 + s_ret)
    return list(zip(days, s.tolist(), strict=True)), list(zip(days, m.tolist(), strict=True))


def _rate(subject: str, metric: str, value: str, d: date, source: str, unit: Unit) -> Fact:
    t = datetime(d.year, d.month, d.day, 23, tzinfo=UTC)
    return Fact(
        subject=subject,
        metric=metric,
        value=Decimal(value),
        unit=unit,
        period=Period(type=PeriodType.DAY, start=d, end=d),
        provenance=Provenance(
            source_id=source, source_ref=metric, nature=Nature.OFFICIAL, known_at=t, retrieved_at=t
        ),
    )


@pytest.fixture
def loaded(repo: Repository) -> Repository:
    repo.upsert_source(fred.INFO)
    repo.upsert_source(ecb_fx.INFO)
    repo.add_facts(us_year(2022) + us_year(2023) + us_year(2024))
    stock, market = _series()
    repo.add_bars(_bars("EXMPL", stock), "single_source")
    repo.add_bars(_bars("BENCH", market), "single_source")
    pct = Unit(kind=UnitKind.PERCENT, label="Percent")
    repo.add_facts([_rate("FRED:DGS10", "DGS10", "4.00", date(2025, 12, 30), "fred", pct)])
    return repo


def _req(**over: object) -> ValuationRequest:
    data: dict[str, object] = dict(
        subject=US, instrument="EXMPL", benchmark="BENCH", as_of=AS_OF, price_sources=("tiingo",)
    )
    data.update(over)
    return ValuationRequest.model_validate(data)


def test_full_valuation(loaded: Repository) -> None:
    r = run_valuation(loaded, _req(), lambda: AS_OF)
    assert r.currency == "USD" and r.fiscal_year_end == "2024-12-31"
    assert r.inputs["tasso_privo_di_rischio"].value == pytest.approx(0.0404)
    beta = r.inputs["beta"]
    assert beta.nature is Nature.DERIVED and 1.0 < beta.value < 1.4  # Blume su ~1,3
    last_day = _series()[0][-1][0]
    assert r.inputs["prezzo"].source == f"tiingo chiusura {last_day} (USD)"
    assert r.wacc.inputs.equity_risk_premium.nature is Nature.ASSUMPTION
    v = r.scenarios.per_share()
    assert v[ScenarioName.BEAR] < v[ScenarioName.BASE] < v[ScenarioName.BULL]
    assert r.scenarios.expected_value_per_share is not None
    assert len(r.sensitivity.grid) == 5 and len(r.sensitivity.grid[0]) == 4
    assert r.calc_run_id is not None
    row = loaded.s.execute(
        text("SELECT model_name, status, input_hash FROM calc_run WHERE id = :i"),
        {"i": r.calc_run_id},
    ).one()
    assert row.model_name == "dcf_fcff" and row.status == "ok" and len(row.input_hash) == 64


def test_as_of_excludes_later_data(loaded: Repository) -> None:
    early = datetime(2025, 6, 30, 23, tzinfo=UTC)
    with pytest.raises(ValueError, match="DGS10"):
        run_valuation(loaded, _req(as_of=early), lambda: early)


def test_missing_benchmark_uses_labelled_assumption(loaded: Repository) -> None:
    r = run_valuation(loaded, _req(benchmark=None), lambda: AS_OF)
    assert r.inputs["beta"].nature is Nature.ASSUMPTION and r.inputs["beta"].value == 1.0
    assert any("beta non stimato" in w for w in r.warnings)


def test_price_in_other_currency_converted(loaded: Repository) -> None:
    stock, _ = _series()
    eur = [(d, c / 1.1) for d, c in stock[-5:]]
    loaded.add_bars(_bars("EXMPL.DE", eur, ccy="EUR"), "single_source")
    fx = Unit(kind=UnitKind.FX_RATE, currency="USD", label="USD per 1 EUR")
    loaded.add_facts(
        [_rate("FX:EUR/USD", "ecb_reference_rate", "1.10", date(2025, 12, 30), "ecb_exr", fx)]
    )
    r = run_valuation(loaded, _req(instrument="EXMPL.DE", benchmark=None), lambda: AS_OF)
    assert r.inputs["prezzo"].nature is Nature.DERIVED
    assert r.inputs["prezzo"].value == pytest.approx(stock[-1][1], rel=1e-3)
    assert "cambio_EUR_USD" in r.inputs


def test_missing_price(loaded: Repository) -> None:
    with pytest.raises(ValueError, match="nessun prezzo"):
        run_valuation(loaded, _req(instrument="NONE"), lambda: AS_OF)
