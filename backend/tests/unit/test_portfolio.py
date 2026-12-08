"""Portafogli modello (Fase 4.1, ADR 0019): pesi, quantita', soglia, cambio, benchmark."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pytest
from pydantic import ValidationError

from iip.engines.backtest.data import BacktestData, FxPoint, InstrumentInput
from iip.engines.backtest.engine import Rebalance, rebalance_dates
from iip.engines.backtest.study import StudySpec
from iip.engines.portfolio.build import run_portfolio
from iip.engines.portfolio.spec import PortfolioSpec
from tests.unit.test_backtest import FREE, NOW, bdays, inst, make_bars, random_walk

DAYS = bdays(date(2024, 1, 2), 300)


def spec(**kw: object) -> PortfolioSpec:
    base: dict[str, object] = {
        "nome": "prova",
        "dal": DAYS[0].isoformat(),
        "capitale_iniziale_eur": 10_000,
        "costi": FREE.model_dump(),
    }
    base.update(kw)
    return PortfolioSpec.model_validate(base)


def flat(name: str, price: float = 50.0, days: list[date] = DAYS) -> InstrumentInput:
    return inst(name, days, [price] * len(days))


def test_spec_needs_exactly_one_description() -> None:
    with pytest.raises(ValidationError, match="uno solo"):
        spec()
    with pytest.raises(ValidationError, match="uno solo"):
        spec(pesi={"A": 0.5}, quantita={"A": 3})
    with pytest.raises(ValidationError, match="oltre 1"):
        spec(pesi={"A": 0.7, "B": 0.4})
    with pytest.raises(ValidationError, match="tra 0"):
        spec(pesi={"A": 0.0})
    with pytest.raises(ValidationError, match="positivi"):
        spec(quantita={"A": -1})
    assert spec(quantita={"A": 2}).rebalance is Rebalance.NONE


def test_backtest_rejects_no_rebalance() -> None:
    with pytest.raises(ValidationError, match="nessuno"):
        StudySpec.model_validate(
            {
                "nome": "x",
                "strategia": "momentum",
                "dal": "2024-01-02",
                "ribilanciamento": "nessuno",
            }
        )
    assert rebalance_dates(DAYS, Rebalance.NONE) == []


def test_weights_flat_prices_keep_value_and_cash() -> None:
    data = BacktestData(instruments={"A": flat("A"), "B": flat("B", 20.0)}, data_as_of=NOW)
    res = run_portfolio(data, spec(pesi={"A": 0.6, "B": 0.3}))
    assert res.summary.final_value_eur == pytest.approx(10_000, rel=1e-9)
    by = {h.instrument: h for h in res.holdings}
    assert by["A"].weight == pytest.approx(0.6, abs=1e-9)
    assert by["B"].weight == pytest.approx(0.3, abs=1e-9)
    assert by["A"].quantity == pytest.approx(6_000 / 50)
    assert by["B"].quantity == pytest.approx(3_000 / 20)
    assert res.cash_weight == pytest.approx(0.1, abs=1e-9)
    assert res.confidence is not None and 0 < res.confidence <= 1
    assert res.mode == "pesi"
    # niente scostamenti: nessun ribilanciamento oltre il primo
    assert len(res.rebalances) == 1
    assert res.skipped_within_band >= 3


def _diverging() -> BacktestData:
    up = [50.0 * (1 + 0.004) ** i for i in range(len(DAYS))]  # circa +230% in 300 sedute
    return BacktestData(instruments={"A": inst("A", DAYS, up), "B": flat("B")}, data_as_of=NOW)


def test_drift_threshold_controls_rebalancing() -> None:
    wide = run_portfolio(_diverging(), spec(pesi={"A": 0.5, "B": 0.5}, soglia_scostamento=0.5))
    assert len(wide.rebalances) == 1  # mai fuori dalla banda di 50 punti
    narrow = run_portfolio(_diverging(), spec(pesi={"A": 0.5, "B": 0.5}, soglia_scostamento=0.05))
    assert len(narrow.rebalances) > 1
    a_wide = next(h for h in wide.holdings if h.instrument == "A").weight
    a_narrow = next(h for h in narrow.holdings if h.instrument == "A").weight
    assert a_wide > 0.65
    assert abs(a_narrow - 0.5) < abs(a_wide - 0.5)


def test_no_rebalance_buy_and_hold() -> None:
    res = run_portfolio(_diverging(), spec(pesi={"A": 0.5, "B": 0.5}, ribilanciamento="nessuno"))
    assert len(res.rebalances) == 1
    assert res.skipped_within_band == 0


def test_quantities_set_capital_and_are_kept() -> None:
    data = BacktestData(instruments={"A": flat("A"), "B": flat("B", 20.0)}, data_as_of=NOW)
    res = run_portfolio(data, spec(quantita={"A": 10, "B": 25}))
    assert res.mode == "quantita"
    assert res.initial_capital_eur == pytest.approx(10 * 50 + 25 * 20)
    by = {h.instrument: h for h in res.holdings}
    assert by["A"].quantity == pytest.approx(10)
    assert by["B"].quantity == pytest.approx(25)
    assert any("quantita' comprate" in w for w in res.warnings)


def test_usd_holding_valued_in_eur() -> None:
    usd = InstrumentInput(
        instrument="U",
        currency="USD",
        bars=make_bars("U", DAYS, [100.0] * len(DAYS), currency="USD"),
    )
    fx = tuple(FxPoint(d, 1.25, NOW.replace(year=2024, month=1, day=1)) for d in DAYS)
    data = BacktestData(instruments={"U": usd}, fx={"USD": fx}, data_as_of=NOW)
    res = run_portfolio(data, spec(pesi={"U": 1.0}))
    h = res.holdings[0]
    assert h.eur_per_unit == pytest.approx(0.8)
    assert h.value_eur == pytest.approx(10_000)
    assert h.value_local == pytest.approx(12_500)
    assert h.quantity == pytest.approx(125)


def test_late_listing_stays_in_cash_then_bought() -> None:
    late = DAYS[100:]
    data = BacktestData(
        instruments={"A": flat("A"), "L": inst("L", late, [10.0] * len(late))}, data_as_of=NOW
    )
    res = run_portfolio(
        data, spec(pesi={"A": 0.5, "L": 0.5}, ribilanciamento="mensile", soglia_scostamento=0.05)
    )
    assert any(w.startswith("L: non negoziabile") for w in res.warnings)
    by = {h.instrument: h for h in res.holdings}
    assert by["L"].weight == pytest.approx(0.5, abs=0.01)


def test_benchmark_on_same_capital() -> None:
    walk = random_walk(3, len(DAYS))
    data = BacktestData(instruments={"A": flat("A"), "S": inst("S", DAYS, walk)}, data_as_of=NOW)
    res = run_portfolio(data, spec(pesi={"A": 1.0}, benchmark={"S": 1.0}))
    assert res.benchmark is not None
    assert res.benchmark_nav[0][1] == pytest.approx(10_000)
    # ordine dimensionato alla chiusura della decisione, eseguito alla seduta dopo: se il
    # prezzo sale la spesa si riduce alla liquidita', se scende resta liquidita'
    amount = min(10_000 * walk[1] / walk[0], 10_000)
    expected = amount * walk[-1] / walk[1] + (10_000 - amount)
    assert res.benchmark_nav[-1][1] == pytest.approx(expected, rel=1e-6)
    assert res.excess_return_annual == pytest.approx(
        res.summary.annual_return - res.benchmark.annual_return  # type: ignore[operator]
    )


def test_unknown_instrument_rejected() -> None:
    data = BacktestData(instruments={"A": flat("A")}, data_as_of=NOW)
    with pytest.raises(ValueError, match="senza dati"):
        run_portfolio(data, spec(pesi={"A": 0.5, "Z": 0.5}))


def test_example_file_is_valid() -> None:
    path = Path(__file__).parents[3] / "config" / "portafoglio_esempio.json"
    spec = PortfolioSpec.model_validate_json(path.read_text())
    wl = json.loads((path.parent / "watchlist.json").read_text())
    ids = {i["id"] for i in wl["instruments"]}
    assert set(spec.holdings) <= ids and set(spec.benchmark or {}) <= ids
