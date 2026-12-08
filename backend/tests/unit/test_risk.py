"""Misure di rischio (Fase 4.2, ADR 0021): VaR, ES, EWMA, contributi, Kupiec, Christoffersen."""

from __future__ import annotations

from datetime import date

import numpy as np
import pytest
from scipy.stats import norm

from iip.engines.backtest.data import BacktestData, FxPoint, InstrumentInput
from iip.engines.portfolio.build import run_portfolio
from iip.engines.portfolio.risk import RiskSpec, backtest_var, return_matrix
from iip.engines.risk.measures import (
    christoffersen,
    ewma_cov,
    historical_var_es,
    kupiec_pof,
    normal_var_es,
    risk_contributions,
    rolling_historical_var,
)
from tests.unit.test_backtest import FREE, NOW, bdays, inst, make_bars, random_walk
from tests.unit.test_portfolio import spec


def test_historical_var_es_on_known_losses() -> None:
    r = -np.arange(100) / 100  # perdite 0,00 ... 0,99
    var, es = historical_var_es(r, 0.975)
    assert var == pytest.approx(np.quantile(np.arange(100) / 100, 0.975))
    assert es == pytest.approx(np.mean([x / 100 for x in range(100) if x / 100 >= var]))
    assert es >= var


def test_normal_var_es_closed_form() -> None:
    var, es = normal_var_es(0.0, 0.01, 0.975)
    assert var == pytest.approx(0.01 * norm.ppf(0.975))
    assert es == pytest.approx(0.01 * norm.pdf(norm.ppf(0.975)) / 0.025)
    var_mu, _ = normal_var_es(0.001, 0.01, 0.975)
    assert var_mu == pytest.approx(var - 0.001)


def test_historical_close_to_normal_on_gaussian_data() -> None:
    r = np.random.default_rng(1).normal(0, 0.01, 200_000)
    h, he = historical_var_es(r, 0.975)
    n, ne = normal_var_es(0, 0.01, 0.975)
    assert h == pytest.approx(n, rel=0.02)
    assert he == pytest.approx(ne, rel=0.02)


def test_risk_contributions_sum_to_volatility() -> None:
    cov = np.array([[0.04, 0.01, 0.0], [0.01, 0.09, 0.02], [0.0, 0.02, 0.01]])
    w = np.array([0.5, 0.3, 0.2])
    sigma, rc = risk_contributions(w, cov)
    assert sigma == pytest.approx(np.sqrt(w @ cov @ w))
    assert rc.sum() == pytest.approx(sigma)
    # un titolo a peso zero non contribuisce
    _, rc0 = risk_contributions(np.array([0.5, 0.0, 0.5]), cov)
    assert rc0[1] == 0


def test_ewma_tracks_recent_variance() -> None:
    rng = np.random.default_rng(2)
    calm = rng.normal(0, 0.01, (400, 1))
    storm = rng.normal(0, 0.03, (60, 1))
    m = np.vstack([calm, storm])
    e = float(np.sqrt(ewma_cov(m, 0.94)[0, 0]))
    sample = float(np.std(m, ddof=1))
    assert e > sample  # la EWMA pesa di piu' la tempesta recente
    assert e == pytest.approx(0.03, rel=0.25)


def test_kupiec() -> None:
    _, p_ok = kupiec_pof(250, 6, 0.025)
    _, p_many = kupiec_pof(250, 20, 0.025)
    _, p_none = kupiec_pof(250, 0, 0.025)
    assert p_ok > 0.5 and p_many < 0.001 and p_none < 0.05
    lr, p = kupiec_pof(0, 0, 0.025)
    assert lr == 0 and p == 1


def test_christoffersen_detects_clusters() -> None:
    spread = [i % 40 == 0 for i in range(400)]  # 10 superamenti isolati
    clustered = [200 <= i < 210 for i in range(400)]  # 10 superamenti di fila
    _, p_spread, _, _ = christoffersen(spread, 0.025)
    _, p_clust, _, p_cc = christoffersen(clustered, 0.025)
    assert p_spread > 0.05
    assert p_clust < 0.001 and p_cc < 0.001


def test_rolling_var_uses_only_the_past() -> None:
    r = np.concatenate([np.full(100, 0.001), [-0.5], np.full(10, 0.001)])
    fc = dict(rolling_historical_var(r, 20, 0.975))
    assert fc[100] == pytest.approx(-0.001)  # il crollo del giorno 100 non e' ancora noto
    assert fc[101] > 0.01  # dal giorno dopo entra nella finestra


def test_backtest_var_counts_exceedances() -> None:
    days = bdays(date(2020, 1, 1), 800)
    r = list(np.random.default_rng(3).normal(0, 0.01, 800))
    bt, reason = backtest_var(list(zip(days, r, strict=True)), RiskSpec())
    assert reason is None and bt is not None
    assert bt.days == 550 and bt.expected == pytest.approx(550 * 0.025)
    assert bt.exceedances == sum(1 for _, x, v in bt.series if -x > v)
    assert bt.kupiec_p > 0.01
    short, why = backtest_var(list(zip(days[:200], r[:200], strict=True)), RiskSpec())
    assert short is None and why is not None and "servono" in why


DAYS = bdays(date(2022, 1, 3), 900)


def test_return_matrix_in_eur_with_holidays() -> None:
    usd = InstrumentInput(
        instrument="U",
        currency="USD",
        bars=make_bars("U", DAYS, [100.0 * 1.001**i for i in range(len(DAYS))], currency="USD"),
    )
    eu_days = [d for i, d in enumerate(DAYS) if i % 50 != 7]  # festivita' locali
    eu = inst("E", eu_days, [50.0] * len(eu_days))
    # euro che si rafforza: il titolo USA rende meno in euro
    fx = tuple(FxPoint(d, 1.0 + 0.0005 * i, NOW.replace(year=2021)) for i, d in enumerate(DAYS))
    data = BacktestData(instruments={"U": usd, "E": eu}, fx={"USD": fx}, data_as_of=NOW)
    days, m, _ = return_matrix(data, ["U", "E"], DAYS[-1], 504)
    assert len(days) == 504 and m.shape == (504, 2)
    n = len(DAYS)
    expected = 1.001 * (1 + 0.0005 * (n - 2)) / (1 + 0.0005 * (n - 1)) - 1
    assert m[-1, 0] == pytest.approx(expected, rel=1e-4)  # prezzi arrotondati a 6 decimali
    assert days[-1] == DAYS[-1]
    assert np.allclose(m[:, 1], 0)  # prezzo costante, festivita' = rendimento zero


def test_portfolio_risk_report() -> None:
    walks = {n: random_walk(i + 10, len(DAYS), vol=0.01 * (i + 1)) for i, n in enumerate("ABC")}
    data = BacktestData(instruments={n: inst(n, DAYS, w) for n, w in walks.items()}, data_as_of=NOW)
    res = run_portfolio(
        data, spec(dal=DAYS[0].isoformat(), pesi={"A": 0.3, "B": 0.3, "C": 0.3}, costi=FREE)
    )
    assert res.risk is not None, res.risk_reason
    r = res.risk
    assert r.observations == 504
    assert {m.method for m in r.measures} == {"storico", "normale", "ewma"}
    for m in r.measures:
        assert 0 < m.var < m.es < 0.2
        assert m.var_eur == pytest.approx(m.var * res.summary.final_value_eur)
    assert sum(c.contribution for c in r.contributions) == pytest.approx(1.0)
    assert r.contributions[0].instrument == "C"  # il piu' volatile pesa di piu' nel rischio
    assert r.backtest is not None and r.backtest.window == 250


def test_portfolio_risk_needs_history() -> None:
    short = DAYS[:120]
    data = BacktestData(instruments={"A": inst("A", short, random_walk(1, 120))}, data_as_of=NOW)
    res = run_portfolio(data, spec(dal=short[0].isoformat(), pesi={"A": 1.0}, costi=FREE))
    assert res.risk is None and res.risk_reason is not None and "servono" in res.risk_reason
