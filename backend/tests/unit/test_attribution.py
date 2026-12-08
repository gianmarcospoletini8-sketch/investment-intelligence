"""Rendimento e attribuzione (Fase 4.5, ADR 0024)."""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from pydantic import ValidationError

from iip.engines.backtest.data import BacktestData, FxPoint, InstrumentInput
from iip.engines.portfolio.attribution import _carino, compute_attribution, xirr
from iip.engines.portfolio.build import session_flows, simulate_portfolio
from tests.unit.test_backtest import NOW, inst, make_bars, random_walk
from tests.unit.test_portfolio import DAYS, flat, spec


def _data() -> BacktestData:
    return BacktestData(
        instruments={
            "A": inst("A", DAYS, random_walk(1, len(DAYS))),
            "B": inst("B", DAYS, random_walk(2, len(DAYS), drift=0.001)),
            "C": inst("C", DAYS, random_walk(3, len(DAYS))),
            "D": inst("D", DAYS, random_walk(4, len(DAYS), drift=-0.0005)),
        },
        data_as_of=NOW,
    )


SECTORS = {"A": "X", "B": "Y", "C": "X", "D": "Y"}


def test_xirr_simple_and_degenerate() -> None:
    d0 = date(2024, 1, 1)
    r = xirr([(d0, -100.0), (d0 + timedelta(days=730), 121.0)])
    assert r == pytest.approx(0.10, abs=1e-3)
    assert xirr([(d0, -100.0)]) is None
    assert xirr([(d0, 100.0), (d0 + timedelta(days=10), 50.0)]) is None


def test_carino_links_log_returns() -> None:
    assert _carino(0.1, 0.1) == pytest.approx(1 / 1.1)
    assert _carino(0.2, 0.1) == pytest.approx((0.18232155679395 - 0.09531017980432) / 0.1)


def test_flows_change_nav_not_time_weighted_return() -> None:
    data = BacktestData(instruments={"A": flat("A"), "B": flat("B", 20.0)}, data_as_of=NOW)
    s = spec(pesi={"A": 0.5, "B": 0.5}, versamenti={DAYS[100].isoformat(): 5_000})
    res, sim, _ = simulate_portfolio(data, s)
    assert res.summary.final_value_eur == pytest.approx(15_000, rel=1e-9)
    assert res.summary.annual_return == pytest.approx(0.0, abs=1e-12)
    perf = compute_attribution(data, sim, None, {}).performance
    assert perf.twr_total == pytest.approx(0.0, abs=1e-12)
    assert perf.mwr_annual == pytest.approx(0.0, abs=1e-6)
    assert perf.flows == [(DAYS[100], 5_000)]
    assert any("versamenti o prelievi" in w for w in res.warnings)


def test_money_weighted_differs_when_money_arrives_late() -> None:
    up = [50.0 * (1 + 0.002) ** i for i in range(len(DAYS))]
    data = BacktestData(instruments={"A": inst("A", DAYS, up)}, data_as_of=NOW)
    # meta' del capitale arriva a fine periodo: guadagna poco, l'investitore meno della strategia
    s = spec(pesi={"A": 1.0}, versamenti={DAYS[250].isoformat(): 10_000})
    _, sim, _ = simulate_portfolio(data, s)
    perf = compute_attribution(data, sim, None, {}).performance
    assert perf.twr_annual is not None and perf.mwr_annual is not None
    # quasi tutto investito (l'ordine e' dimensionato alla chiusura prima dell'esecuzione)
    assert perf.twr_total == pytest.approx(up[-1] / up[1] - 1, rel=5e-3)
    assert perf.mwr_annual == pytest.approx(perf.twr_annual, rel=0.05)  # rendimento costante
    # un prelievo dopo il rialzo: stesso TWR, flussi diversi
    s2 = spec(pesi={"A": 1.0}, versamenti={DAYS[250].isoformat(): -5_000})
    _, sim2, _ = simulate_portfolio(data, s2)
    perf2 = compute_attribution(data, sim2, None, {}).performance
    assert perf2.twr_total == pytest.approx(perf.twr_total, rel=5e-3)


def test_withdrawal_beyond_value_rejected() -> None:
    data = BacktestData(instruments={"A": flat("A")}, data_as_of=NOW)
    with pytest.raises(ValueError, match="superiore al patrimonio"):
        simulate_portfolio(data, spec(pesi={"A": 1.0}, versamenti={DAYS[50].isoformat(): -20_000}))


def test_flows_spec_rules() -> None:
    with pytest.raises(ValidationError, match="solo con 'pesi'"):
        spec(quantita={"A": 2}, versamenti={DAYS[5].isoformat(): 100})
    with pytest.raises(ValidationError, match="fuori dal periodo"):
        spec(pesi={"A": 1.0}, versamenti={DAYS[0].isoformat(): 100})
    saturday = date(2024, 1, 6)
    flows = session_flows(
        spec(pesi={"A": 1.0}, versamenti={saturday.isoformat(): 100, "2024-01-08": 50}), DAYS
    )
    assert flows == {date(2024, 1, 8): 150}


def test_brinson_effects_sum_to_active_return() -> None:
    data = _data()
    s = spec(
        pesi={"A": 0.7, "B": 0.3},
        benchmark={"C": 0.5, "D": 0.5},
        ribilanciamento="mensile",
        soglia_scostamento=0.02,
    )
    _, sim, bench = simulate_portfolio(data, s)
    rep = compute_attribution(data, sim, bench, SECTORS)
    b = rep.brinson
    assert b is not None and b.by == "settore"
    active = b.portfolio_return - b.benchmark_return
    assert b.allocation + b.selection + b.interaction == pytest.approx(active, abs=1e-10)
    assert sum(x.total for x in b.segments) == pytest.approx(active, abs=1e-10)
    # senza costi ne' liquidita' il rendimento dei titoli coincide con quello effettivo
    perf = rep.performance
    assert b.portfolio_return == pytest.approx(perf.twr_total, abs=1e-8)
    assert perf.benchmark_twr_total is not None
    assert b.other == pytest.approx(0.0, abs=1e-8)
    assert {"X", "Y"} <= {x.segment for x in b.segments}  # piu' la liquidita' residua
    x = next(seg for seg in b.segments if seg.segment == "X")
    assert x.portfolio_weight > x.benchmark_weight  # sovrappeso sul settore X
    assert rep.factors is None and "non disponibili" in (rep.factors_reason or "")


def test_brinson_by_currency_when_sectors_missing() -> None:
    data = _data()
    s = spec(pesi={"A": 0.6}, benchmark={"C": 1.0})
    _, sim, bench = simulate_portfolio(data, s)
    rep = compute_attribution(data, sim, bench, {"A": "X"})
    assert rep.brinson is not None and rep.brinson.by == "area valutaria"
    assert any("area valutaria" in n for n in rep.notes)
    segs = {x.segment for x in rep.brinson.segments}
    assert segs == {"area EUR", "liquidita'"}


def test_no_benchmark_no_brinson() -> None:
    data = _data()
    _, sim, bench = simulate_portfolio(data, spec(pesi={"A": 1.0}))
    rep = compute_attribution(data, sim, bench, SECTORS)
    assert bench is None and rep.brinson is None
    assert rep.brinson_reason is not None


def test_fx_effect_isolates_currency_move() -> None:
    usd = InstrumentInput(
        instrument="U",
        currency="USD",
        bars=make_bars("U", DAYS, [100.0] * len(DAYS), currency="USD"),
    )
    # il dollaro si rafforza: da 1,25 a 1,00 dollari per euro
    rates = [1.25 - 0.25 * i / (len(DAYS) - 1) for i in range(len(DAYS))]
    known = NOW.replace(year=2024, month=1, day=1)
    fx = tuple(FxPoint(d, r, known) for d, r in zip(DAYS, rates, strict=True))
    data = BacktestData(instruments={"U": usd}, fx={"USD": fx}, data_as_of=NOW)
    _, sim, _ = simulate_portfolio(data, spec(pesi={"U": 1.0}))
    rep = compute_attribution(data, sim, None, {})
    expected = rates[1] / rates[-1] - 1  # dal primo giorno investito
    assert rep.performance.twr_total == pytest.approx(expected, rel=1e-6)
    assert rep.fx.total == pytest.approx(expected, rel=1e-6)
    assert set(rep.fx.by_currency) == {"USD"}


def test_without_flows_money_weighted_equals_time_weighted() -> None:
    up = [50.0 * (1 + 0.001) ** i for i in range(len(DAYS))]
    data = BacktestData(instruments={"A": inst("A", DAYS, up)}, data_as_of=NOW)
    res, sim, _ = simulate_portfolio(data, spec(pesi={"A": 1.0}))
    perf = compute_attribution(data, sim, None, {}).performance
    assert perf.mwr_annual == pytest.approx(perf.twr_annual, rel=1e-6)
    assert res.summary.annual_return == pytest.approx(perf.twr_annual, rel=1e-9)
    assert perf.years == pytest.approx((DAYS[-1] - DAYS[0]).days / 365.25)
