"""Costruzione del portafoglio (Fase 4.4, ADR 0023): Ledoit-Wolf, metodi, vincoli, proposte."""

from __future__ import annotations

from datetime import date

import numpy as np
import pytest

from iip.engines.backtest.costs import CostModel
from iip.engines.backtest.data import BacktestData, FxPoint, InstrumentInput
from iip.engines.backtest.engine import Rebalance, SimConfig
from iip.engines.construction.covariance import ledoit_wolf
from iip.engines.construction.optimize import (
    Constraints,
    equal_weight,
    inverse_volatility,
    max_sharpe,
    min_variance,
    risk_parity,
    risk_shares,
)
from iip.engines.portfolio.construction import ConstructionSpec, compute_construction
from tests.unit.test_backtest import FREE, NOW, bdays, inst, make_bars, random_walk, run


def _cons(
    n: int, cap: float = 1.0, groups: list[tuple[list[int], float]] | None = None
) -> Constraints:
    return Constraints(caps=np.full(n, cap), groups=groups or [])


def test_ledoit_wolf_shrinks_noisy_estimates() -> None:
    rng = np.random.default_rng(1)
    x = rng.normal(0, 0.01, (30, 20))  # pochi giorni, molti titoli
    cov, delta = ledoit_wolf(x)
    sample = np.cov(x, rowvar=False, ddof=0)
    assert 0 < delta <= 1
    assert np.allclose(cov, cov.T)
    assert np.linalg.eigvalsh(cov).min() > 0
    assert np.linalg.cond(cov) < np.linalg.cond(sample)
    # con molti dati il restringimento quasi sparisce
    _, d_big = ledoit_wolf(rng.normal(0, 0.01, (20_000, 3)) * np.array([1, 2, 3]))
    assert d_big < 0.01


def test_min_variance_two_assets_closed_form() -> None:
    s1, s2, rho = 0.2, 0.3, 0.3
    cov = np.array([[s1**2, rho * s1 * s2], [rho * s1 * s2, s2**2]])
    w = min_variance(cov, _cons(2))
    w1 = (s2**2 - rho * s1 * s2) / (s1**2 + s2**2 - 2 * rho * s1 * s2)
    assert w[0] == pytest.approx(w1, abs=1e-5)


def test_inverse_volatility_and_equal_weight() -> None:
    cov = np.diag([0.01, 0.04, 0.09])
    w = inverse_volatility(cov, _cons(3))
    assert w == pytest.approx(np.array([1, 0.5, 1 / 3]) / (1 + 0.5 + 1 / 3), abs=1e-9)
    assert equal_weight(_cons(4)) == pytest.approx(np.full(4, 0.25))


def test_risk_parity_equal_shares() -> None:
    rng = np.random.default_rng(2)
    a = rng.normal(size=(5, 5))
    cov = a @ a.T / 100 + np.diag([0.01, 0.02, 0.03, 0.04, 0.05])
    w = risk_parity(cov, _cons(5))
    assert risk_shares(w, cov) == pytest.approx(np.full(5, 0.2), abs=1e-4)
    capped = risk_parity(cov, _cons(5, cap=0.22))
    assert capped.max() <= 0.22 + 1e-6 and capped.sum() == pytest.approx(1)


def test_constraints_caps_groups_and_infeasible() -> None:
    cov = np.diag([0.01, 0.01, 0.09, 0.09])  # varianza minima vorrebbe 50% sui primi due
    cons = _cons(4, cap=0.4, groups=[([0, 1], 0.6)])
    w = min_variance(cov, cons)
    assert w.max() <= 0.4 + 1e-6
    assert w[0] + w[1] <= 0.6 + 1e-6
    with pytest.raises(ValueError, match="troppo stretti"):
        _cons(4, cap=0.2).check()
    with pytest.raises(ValueError, match="settore"):
        _cons(4, cap=0.5, groups=[([0, 1], 0.3), ([2, 3], 0.3)]).check()


def test_max_sharpe_tangency_uncorrelated() -> None:
    cov = np.diag([0.04, 0.09])
    mu = np.array([0.08, 0.10])
    w = max_sharpe(cov, mu, 0.02, _cons(2))
    raw = np.linalg.solve(cov, mu - 0.02)
    assert w == pytest.approx(raw / raw.sum(), abs=1e-4)
    with pytest.raises(ValueError, match="privo di rischio"):
        max_sharpe(cov, np.array([0.01, 0.01]), 0.02, _cons(2))


DAYS = bdays(date(2023, 1, 2), 700)


def _data() -> BacktestData:
    vols = {"A": 0.008, "B": 0.012, "C": 0.016, "D": 0.02, "E": 0.01, "F": 0.014}
    insts: dict[str, InstrumentInput] = {}
    for i, (k, v) in enumerate(vols.items()):
        closes = random_walk(30 + i, len(DAYS), vol=v)
        if k == "F":
            insts[k] = InstrumentInput(
                instrument=k, currency="USD", bars=make_bars(k, DAYS, closes, currency="USD")
            )
        else:
            insts[k] = inst(k, DAYS, closes)
    fx = tuple(FxPoint(d, 1.1, NOW.replace(year=2022)) for d in DAYS)
    return BacktestData(instruments=insts, fx={"USD": fx}, data_as_of=NOW)


def test_compute_construction_proposals() -> None:
    data = _data()
    current = {"A": 0.15, "B": 0.15, "C": 0.15, "D": 0.15, "E": 0.15, "F": 0.15}
    sectors = {"A": "x", "B": "x", "C": "y", "D": "y", "E": "z", "F": "z"}
    spec = ConstructionSpec(limite_titolo=0.25, limite_settore=0.30, campioni=40)
    model = CostModel(capital_gains_tax=0.26)
    rep, reason = compute_construction(
        data,
        current,
        0.10,
        10_000,
        DAYS[-1],
        spec,
        sectors,
        model,
        gains={k: (1_500.0, 300.0) for k in current},
    )
    assert rep is not None, reason
    by = {p.method: p for p in rep.proposals}
    assert set(by) == {
        "attuale",
        "pesi_uguali",
        "inverso_volatilita",
        "varianza_minima",
        "parita_rischio",
    }
    # tre settori: il 30% non basta per investire tutto, si usa un terzo
    assert rep.sector_limit == pytest.approx(1 / 3)
    assert any("settori" in n for n in rep.notes)
    assert any("liquidita' di oggi" in n for n in rep.notes)
    for m in ("pesi_uguali", "varianza_minima", "parita_rischio"):
        p = by[m]
        w = {x.instrument: x.weight for x in p.weights}
        # stessa liquidita' di oggi (10%): si divide solo il 90% investito
        assert p.cash == pytest.approx(0.10)
        assert sum(w.values()) == pytest.approx(0.9, abs=1e-6)
        assert max(w.values()) <= 0.25 * 0.9 + 1e-6
        for s in "xyz":
            assert sum(v for k, v in w.items() if sectors[k] == s) <= 0.9 / 3 + 1e-4
        if m != "pesi_uguali":
            assert all(
                x.low is not None and x.high is not None and x.low <= x.high for x in p.weights
            )
        assert p.turnover is not None and p.trading_cost_eur is not None
    # i pesi attuali sono gia' uguali: nessun passaggio; la minima varianza invece opera
    assert by["pesi_uguali"].turnover == pytest.approx(0, abs=1e-9)
    assert (by["varianza_minima"].trading_cost_eur or 0) > 0
    assert by["varianza_minima"].volatility_annual <= by["pesi_uguali"].volatility_annual + 1e-9
    # la minima varianza pesa di piu' il titolo meno volatile
    mv = {x.instrument: x.weight for x in by["varianza_minima"].weights}
    assert mv["A"] >= mv["D"]
    assert by["attuale"].turnover is None
    # vendite in guadagno: imposta stimata quando un peso scende
    assert by["varianza_minima"].tax_eur is not None


def test_construction_adds_max_sharpe_with_declared_returns() -> None:
    data = _data()
    current = dict.fromkeys("ABCDEF", 1 / 6)
    mu = {"A": 0.05, "B": 0.06, "C": 0.07, "D": 0.09, "E": 0.05, "F": 0.08}
    spec = ConstructionSpec(rendimenti_attesi=mu, campioni=0, limite_titolo=0.4)
    rep, _ = compute_construction(data, current, 0.0, 10_000, DAYS[-1], spec, {}, FREE)
    assert rep is not None
    ms = next(p for p in rep.proposals if p.method == "massimo_sharpe")
    assert ms.expected_return is not None and ms.sharpe is not None
    others = [p.sharpe for p in rep.proposals if p.method != "massimo_sharpe" and p.sharpe]
    assert ms.sharpe >= max(others) - 1e-6


def test_spec_rejects_unknown_method() -> None:
    with pytest.raises(ValueError, match="metodi sconosciuti"):
        ConstructionSpec(metodi=["magia"])


@pytest.mark.parametrize("strategy", ["varianza_minima", "parita_rischio", "inverso_volatilita"])
def test_covariance_strategies_in_backtest(strategy: str) -> None:
    data = _data()
    cfg = SimConfig(
        start=DAYS[300],
        end=DAYS[-1],
        rebalance=Rebalance.QUARTERLY,
        capital_eur=10_000,
        costs=FREE,
    )
    sim, _ = run(data, strategy, {"giorni": 250, "peso_massimo": 0.3}, list("ABCDEF"), cfg)
    assert any(r.turnover > 0 for r in sim.rebalances)  # type: ignore[attr-defined]
