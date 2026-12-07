"""Statistiche con intervalli, regressioni a fattori, fonte French, punteggi (ADR 0015)."""

from __future__ import annotations

import io
import math
import zipfile
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import numpy as np
import pytest

from iip.core.periods import PeriodType
from iip.dal.adapters import french
from iip.dal.contracts import ProviderError
from iip.engines.market import RateConvention, annual_effective
from iip.engines.quant.factors import (
    ScoreRow,
    cross_sectional_scores,
    factor_regression,
    newey_west_lags,
    ols_newey_west,
)
from iip.engines.quant.stats import (
    annual_return,
    lo_sharpe_se,
    max_drawdown,
    return_stats,
    sharpe,
    stationary_bootstrap_indices,
)

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
NOW = datetime(2026, 12, 7, tzinfo=UTC)


def _days(n: int) -> list[date]:
    out, d = [], date(2022, 1, 3)
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


class TestStats:
    def test_annual_return_geometric(self) -> None:
        r = np.full(252, (1.10) ** (1 / 252) - 1)
        assert annual_return(r) == pytest.approx(0.10)

    def test_sharpe_known_value(self) -> None:
        r = np.array([0.01, -0.01] * 100) + 0.001
        rf = np.full(200, 0.0005)
        sd = np.std(r, ddof=1)
        assert sharpe(r, rf) == pytest.approx(0.0005 / sd * math.sqrt(252))

    def test_drawdown_by_hand(self) -> None:
        d = _days(5)
        dd = max_drawdown(d, np.array([0.10, -0.20, 0.05, 0.30, 0.0]))
        assert dd.depth == pytest.approx(1.1 * 0.8 / 1.1 - 1)
        assert dd.peak == d[0] and dd.trough == d[1] and dd.recovery == d[3]

    def test_drawdown_not_recovered(self) -> None:
        d = _days(3)
        dd = max_drawdown(d, np.array([0.1, -0.5, 0.1]))
        assert dd.recovery is None and dd.days_to_recover is None

    def test_lo_iid_case_equals_sqrt_252_scaling(self) -> None:
        rng = np.random.default_rng(0)
        r = rng.normal(0.0005, 0.01, 5000)
        rf = np.zeros(5000)
        sr_a, se_a = lo_sharpe_se(r, rf, lags=0)
        sr_d = np.mean(r) / np.std(r, ddof=1)
        assert sr_a == pytest.approx(sr_d * math.sqrt(252))
        assert se_a == pytest.approx(math.sqrt(252) * math.sqrt((1 + sr_d**2 / 2) / 5000))

    def test_lo_positive_autocorrelation_shrinks_annual_sharpe(self) -> None:
        rng = np.random.default_rng(1)
        e = rng.normal(0, 0.01, 4000)
        r = np.empty(4000)
        r[0] = e[0]
        for t in range(1, 4000):
            r[t] = 0.3 * r[t - 1] + e[t]
        r += 0.0004
        rf = np.zeros(4000)
        sr_corr, _ = lo_sharpe_se(r, rf)
        sr_iid, _ = lo_sharpe_se(r, rf, lags=0)
        assert sr_corr < sr_iid  # Lo: l'autocorrelazione positiva gonfia lo Sharpe annuo ingenuo

    def test_bootstrap_indices_are_blocks(self) -> None:
        rng = np.random.default_rng(3)
        idx = stationary_bootstrap_indices(100, 10, 50, rng)
        steps = np.diff(idx, axis=1)
        continued = np.mean((steps == 1) | (steps == -99))
        assert 0.85 < continued < 0.95  # probabilita' di continuare il blocco = 1 - 1/10

    def test_return_stats_reproducible_and_ci_contains_estimate(self) -> None:
        rng = np.random.default_rng(7)
        r = rng.normal(0.0004, 0.012, 800)
        d = _days(800)
        a = return_stats(d, r, np.full(800, 0.0001), "test", samples=300)
        b = return_stats(d, r, np.full(800, 0.0001), "test", samples=300)
        assert a == b
        for e in (a.annual_return, a.annual_volatility, a.sharpe, a.sortino, a.sharpe_lo):
            assert e.low is not None and e.high is not None and e.low <= e.value <= e.high
        assert a.annual_volatility.value == pytest.approx(0.012 * math.sqrt(252), rel=0.1)
        assert 0 < a.jarque_bera_p <= 1

    def test_return_stats_without_rf_and_short_history(self) -> None:
        rng = np.random.default_rng(8)
        s = return_stats(_days(100), rng.normal(0, 0.01, 100), samples=100)
        assert "zero" in s.risk_free_used and len(s.warnings) == 2
        with pytest.raises(ValueError, match="almeno"):
            return_stats(_days(10), [0.0] * 10)

    def test_tbill_discount_conversion(self) -> None:
        # Sconto 5% su 91 giorni: prezzo 0,98736; rendimento effettivo annuo circa 5,22%.
        eff = annual_effective(5.0, RateConvention.DISCOUNT_3M)
        assert eff == pytest.approx((1 / (1 - 0.05 * 91 / 360)) ** (365 / 91) - 1)
        assert 0.052 < eff < 0.0525


class TestFactorRegression:
    def test_recovers_known_betas(self) -> None:
        rng = np.random.default_rng(11)
        t = 240
        f = {n: rng.normal(0, 0.04, t) for n in ("Mkt-RF", "SMB", "HML")}
        y = 0.002 + 1.2 * f["Mkt-RF"] - 0.3 * f["SMB"] + 0.5 * f["HML"] + rng.normal(0, 0.01, t)
        reg = factor_regression(y, f, "ff3")
        betas = {b.name: b.value for b in reg.betas}
        assert betas["Mkt-RF"] == pytest.approx(1.2, abs=0.05)
        assert betas["SMB"] == pytest.approx(-0.3, abs=0.05)
        assert betas["HML"] == pytest.approx(0.5, abs=0.05)
        assert reg.alpha_monthly.value == pytest.approx(0.002, abs=0.0015)
        assert reg.r_squared > 0.9 and reg.newey_west_lags == newey_west_lags(240) == 4
        assert reg.alpha_annual == pytest.approx((1 + reg.alpha_monthly.value) ** 12 - 1)

    def test_zero_lags_equals_white_hc0(self) -> None:
        rng = np.random.default_rng(12)
        x = rng.normal(0, 1, (100, 2))
        y = 0.5 + x @ np.array([1.0, -2.0]) + rng.normal(0, 1, 100) * (1 + np.abs(x[:, 0]))
        beta, se, _ = ols_newey_west(y, x, 0)
        xx = np.column_stack([np.ones(100), x])
        e = y - xx @ beta
        inv = np.linalg.inv(xx.T @ xx)
        hc0 = inv @ (xx.T * e**2) @ xx @ inv
        np.testing.assert_allclose(se, np.sqrt(np.diag(hc0)), rtol=1e-10)

    def test_too_few_months(self) -> None:
        with pytest.raises(ValueError, match="mesi"):
            factor_regression([0.01] * 12, {"Mkt-RF": [0.01] * 12}, "capm")

    def test_few_months_warning(self) -> None:
        rng = np.random.default_rng(13)
        m = rng.normal(0, 0.04, 30)
        reg = factor_regression(m + rng.normal(0, 0.01, 30), {"Mkt-RF": m}, "capm")
        assert reg.warnings


class TestFrench:
    def _clock(self) -> datetime:
        return NOW

    def test_parse_monthly_section_only(self) -> None:
        text = (FIXTURES / "french_5f_example.csv").read_text()
        res = french.parse_csv(text, "US", "F-F_Research_Data_5_Factors_2x3_CSV.zip", self._clock)
        months = {f.period.end for f in res.facts}
        assert months == {date(2026, 6, 30), date(2026, 7, 31), date(2026, 8, 31)}
        assert res.missing == 1 and len(res.quarantined) == 1  # -99.99 e "abc"
        f = next(x for x in res.facts if x.metric == "Mkt-RF" and x.period.end.month == 6)
        assert str(f.value) == "2.10" and f.subject == "FF:US"
        assert f.period.type is PeriodType.MONTH and f.period.start == date(2026, 6, 1)
        assert f.provenance.known_at == datetime(2026, 8, 29, tzinfo=UTC)
        assert f.provenance.known_at_is_estimated

    def test_recent_months_held_back_until_published(self) -> None:
        text = (FIXTURES / "french_5f_example.csv").read_text()
        early = datetime(2026, 9, 15, tzinfo=UTC)
        res = french.parse_csv(text, "US", "x.zip", lambda: early)
        assert {f.period.end for f in res.facts} == {date(2026, 6, 30)}

    def test_momentum_alias_and_zip(self) -> None:
        text = (FIXTURES / "french_mom_example.csv").read_text()
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("F-F_Momentum_Factor.CSV", text)
        res = french.parse_zip(buf.getvalue(), "US", "F-F_Momentum_Factor_CSV.zip", self._clock)
        assert {f.metric for f in res.facts} == {"Mom"} and len(res.facts) == 2

    def test_bad_input(self) -> None:
        with pytest.raises(ProviderError):
            french.parse_csv("nessuna tabella\n", "US", "x.zip", self._clock)
        with pytest.raises(ProviderError):
            french.parse_zip(b"non e' uno zip", "US", "x.zip", self._clock)


class TestScores:
    def test_sector_and_universe_pools(self) -> None:
        rows = [ScoreRow(id=f"T{i}", group="Tech", raw={"a": float(i), "b": 1.0}) for i in range(6)]
        rows += [ScoreRow(id="B1", group="Banche", raw={"a": 100.0, "b": None})]
        out = {r.id: r for r in cross_sectional_scores(rows, {"a": 0.5, "b": 0.5})}
        assert out["T0"].compared_with.startswith("settore Tech")
        assert out["B1"].compared_with.startswith("intero universo")
        assert out["T5"].z["a"] is not None and out["T5"].z["a"] > out["T0"].z["a"]  # type: ignore[operator]
        assert out["T0"].z["b"] == 0.0  # tutti uguali: nessuna differenza
        assert out["B1"].composite is None and out["B1"].missing == ["b"]  # meta' peso mancante

    def test_winsorized(self) -> None:
        rows = [ScoreRow(id=str(i), group=None, raw={"a": float(i)}) for i in range(99)]
        rows.append(ScoreRow(id="x", group=None, raw={"a": 1e9}))
        out = {r.id: r for r in cross_sectional_scores(rows, {"a": 1.0})}
        assert out["x"].z["a"] is not None and out["x"].z["a"] < 3  # valore estremo tagliato
