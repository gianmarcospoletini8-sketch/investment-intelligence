"""Indicatori tecnici: esempi pubblicati, confronto indipendente, proprieta' (ADR 0014)."""

from __future__ import annotations

import math
from datetime import date, timedelta

import numpy as np
import pandas as pd
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from iip.dal.models import PriceAdjustment
from iip.engines.series.returns import Ohlcv, ReturnKind, adjusted_ohlcv, build_return_series
from iip.engines.technical import indicators as ind
from iip.engines.technical.analysis import compute
from tests.unit.test_series import NOW, SPLIT, action, bar

# Esempio del foglio di calcolo RSI di StockCharts ChartSchool (chiusure QQQQ, dicembre 2009 -
# febbraio 2010) e valori pubblicati dell'RSI a 14 giorni.
SC_CLOSE = [
    44.34, 44.09, 44.15, 43.61, 44.33, 44.83, 45.10, 45.42, 45.84, 46.08, 45.89, 46.03, 45.61,
    46.28, 46.28, 46.00, 46.03, 46.41, 46.22, 45.64, 46.21, 46.25, 45.71, 46.45, 45.78, 45.35,
    44.03, 44.18, 44.22, 44.57, 43.42, 42.66, 43.13,
]  # fmt: skip
SC_RSI = [
    70.53, 66.32, 66.55, 69.41, 66.36, 57.97, 62.93, 63.26, 56.06, 62.38, 54.71, 50.42, 39.99,
    41.46, 41.87, 45.46, 37.30, 33.08, 37.77,
]  # fmt: skip


def _walk(n: int, seed: int = 1) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    c = 100 * np.cumprod(1 + rng.normal(0.0003, 0.015, n))
    h = c * (1 + np.abs(rng.normal(0, 0.008, n)))
    lo = c * (1 - np.abs(rng.normal(0, 0.008, n)))
    v = rng.integers(1_000, 10_000, n).astype(float)
    return c, h, lo, v


class TestPublishedExamples:
    def test_rsi_matches_stockcharts_example(self) -> None:
        r = ind.rsi(SC_CLOSE, 14)
        assert np.isnan(r[:14]).all()
        # Il foglio StockCharts arrotonda le medie intermedie a due decimali (0,24 e 0,10):
        # gli scarti restano sotto 0,1 punti.
        assert np.max(np.abs(r[14:] - SC_RSI)) < 0.1

    def test_rsi_exact_value_matches_independent_implementation(self) -> None:
        # Stessi dati calcolati senza arrotondamenti con un'implementazione indipendente in q/kdb+
        # (timestored.com): 70,46414 e 66,24962.
        r = ind.rsi(SC_CLOSE, 14)
        assert r[14] == pytest.approx(70.46414, abs=1e-4)
        assert r[15] == pytest.approx(66.24962, abs=1e-4)

    def test_rsi_first_value_by_hand(self) -> None:
        d = np.diff(SC_CLOSE[:15])
        ag, al = d[d > 0].sum() / 14, -d[d < 0].sum() / 14
        assert ind.rsi(SC_CLOSE, 14)[14] == pytest.approx(100 - 100 / (1 + ag / al))

    def test_atr_by_hand(self) -> None:
        h, lo, c = [10, 11, 12, 11], [9, 10, 10, 9], [9.5, 10.5, 11, 9.5]
        tr = ind.true_range(h, lo, c)
        assert list(tr) == [1, 1.5, 2, 2]  # max(H-L, |H-Cprec|, |L-Cprec|)
        a = ind.atr(h, lo, c, 2)
        assert math.isnan(a[0]) and a[1] == pytest.approx(1.25)
        assert a[2] == pytest.approx((1.25 * 1 + 2) / 2)  # media di Wilder, alfa = 1/n

    def test_obv_by_hand(self) -> None:
        assert list(ind.obv([10, 11, 11, 10, 12], [5, 3, 4, 2, 6])) == [0, 3, 3, 1, 7]


class TestIndependentCheck:
    """Confronto con pandas, implementazione indipendente usata solo nei test."""

    c, h, lo, v = _walk(400)

    def _seeded_ewm(self, n: int, alpha: float) -> np.ndarray:
        seed = self.c[:n].mean()
        tail = pd.Series([seed, *self.c[n:]]).ewm(alpha=alpha, adjust=False).mean().to_numpy()
        return np.concatenate([np.full(n - 1, np.nan), tail])

    def test_ema_and_wilder(self) -> None:
        np.testing.assert_allclose(ind.ema(self.c, 12), self._seeded_ewm(12, 2 / 13), rtol=1e-12)
        np.testing.assert_allclose(ind.wilder(self.c, 14), self._seeded_ewm(14, 1 / 14), rtol=1e-12)

    def test_sma_bollinger_volatility(self) -> None:
        s = pd.Series(self.c)
        np.testing.assert_allclose(ind.sma(self.c, 50), s.rolling(50).mean(), rtol=1e-12)
        lower, mid, upper = ind.bollinger(self.c, 20, 2)
        sd = s.rolling(20).std(ddof=0)
        np.testing.assert_allclose(upper, s.rolling(20).mean() + 2 * sd, rtol=1e-12)
        np.testing.assert_allclose(lower, s.rolling(20).mean() - 2 * sd, rtol=1e-12)
        lr = np.log(s).diff()
        expected = lr.rolling(20).std(ddof=1) * math.sqrt(252)
        np.testing.assert_allclose(ind.historical_volatility(self.c, 20), expected, rtol=1e-12)

    def test_macd(self) -> None:
        line, sig, hist = ind.macd(self.c)
        np.testing.assert_allclose(line, ind.ema(self.c, 12) - ind.ema(self.c, 26), rtol=1e-12)
        assert np.isnan(sig[:33]).all() and not np.isnan(sig[33])  # 26 + 9 - 2
        np.testing.assert_allclose(hist, line - sig, rtol=1e-12)

    def test_stochastic(self) -> None:
        k, d = ind.stochastic(self.h, self.lo, self.c, 14, 3, 3)
        hh = pd.Series(self.h).rolling(14).max()
        ll = pd.Series(self.lo).rolling(14).min()
        raw = 100 * (pd.Series(self.c) - ll) / (hh - ll)
        np.testing.assert_allclose(k, raw.rolling(3).mean(), rtol=1e-12)
        np.testing.assert_allclose(d, raw.rolling(3).mean().rolling(3).mean(), rtol=1e-12)


class TestProperties:
    def test_ranges(self) -> None:
        c, h, lo, _ = _walk(600, seed=3)
        for arr in (ind.rsi(c), *ind.stochastic(h, lo, c), *ind.adx(h, lo, c)):
            ok = arr[~np.isnan(arr)]
            assert ok.size and ((ok >= 0) & (ok <= 100)).all()

    def test_constant_series(self) -> None:
        c = np.full(100, 50.0)
        assert ind.rsi(c)[-1] == 50
        assert ind.macd(c)[0][-1] == pytest.approx(0)
        lower, _, upper = ind.bollinger(c)
        assert lower[-1] == upper[-1] == 50

    def test_steady_uptrend_adx(self) -> None:
        c = np.linspace(100, 200, 200)
        pdi, mdi, a = ind.adx(c + 1, c - 1, c, 14)
        assert mdi[-1] == pytest.approx(0) and pdi[-1] > 20 and a[-1] == pytest.approx(100)

    @settings(max_examples=40, deadline=None)
    @given(seed=st.integers(0, 10_000), cut=st.integers(30, 299))
    def test_no_value_depends_on_later_data(self, seed: int, cut: int) -> None:
        c, h, lo, v = _walk(300, seed)
        full = [
            ind.sma(c, 20), ind.ema(c, 12), ind.rsi(c), *ind.macd(c), *ind.bollinger(c),
            ind.atr(h, lo, c), *ind.adx(h, lo, c), *ind.stochastic(h, lo, c), ind.obv(c, v),
            ind.historical_volatility(c, 20), *ind.distance_from_extremes(c, 20),
        ]  # fmt: skip
        k = cut + 1
        part = [
            ind.sma(c[:k], 20), ind.ema(c[:k], 12), ind.rsi(c[:k]), *ind.macd(c[:k]),
            *ind.bollinger(c[:k]), ind.atr(h[:k], lo[:k], c[:k]), *ind.adx(h[:k], lo[:k], c[:k]),
            *ind.stochastic(h[:k], lo[:k], c[:k]), ind.obv(c[:k], v[:k]),
            ind.historical_volatility(c[:k], 20), *ind.distance_from_extremes(c[:k], 20),
        ]  # fmt: skip
        for a, b in zip(full, part, strict=True):
            np.testing.assert_array_equal(a[:k], b)


class TestAdjustedPricesAndReport:
    def test_ohlcv_scaled_by_split(self) -> None:
        bars = [
            bar(date(2026, 3, 2), 100).model_copy(
                update={"high": 104, "low": 98, "open": 99, "volume": 1000}
            ),
            bar(date(2026, 3, 3), 51).model_copy(
                update={"high": 52, "low": 50, "open": 50, "volume": 3000}
            ),
        ]
        s = build_return_series(bars, [action(date(2026, 3, 3), SPLIT, 2)], NOW)
        px = adjusted_ohlcv(s, bars)
        assert px.close == (50.0, 51.0) and px.high[0] == 52 and px.low[0] == 49
        assert px.volume == (2000.0, 3000.0)  # controvalore invariato
        assert px.basis is ReturnKind.PRICE

    def _px(self, n: int, with_hl: bool = True) -> Ohlcv:
        c, h, lo, v = _walk(n, seed=5)
        days = [date(2023, 1, 2) + timedelta(days=i) for i in range(2 * n)]
        days = [d for d in days if d.weekday() < 5][:n]
        none = tuple(None for _ in range(n))
        return Ohlcv(
            dates=tuple(days), open=none,
            high=tuple(h) if with_hl else none, low=tuple(lo) if with_hl else none,
            close=tuple(c), volume=tuple(v), basis=ReturnKind.PRICE,
        )  # fmt: skip

    def test_warmup_and_reasons(self) -> None:
        px = self._px(300, with_hl=False)
        res = compute(px, None, "nessun benchmark")
        rsi = res.get("rsi_14")
        assert rsi.first_valid == px.dates[14] and rsi.stable_from == px.dates[42]
        assert rsi.latest_stable
        assert res.get("sma_200").stable_from == px.dates[199]
        assert res.get("atr_14").reason and res.get("atr_14").latest["atr"] is None
        assert res.get("forza_relativa_52s").reason == "nessun benchmark"
        short = compute(self._px(40), None)
        assert not short.get("macd").latest_stable

    def test_relative_strength_with_benchmark(self) -> None:
        px = self._px(300)
        bench = [x * 1.0 for x in px.close]
        rs = compute(px, bench).get("forza_relativa_52s")
        assert rs.latest["forza_relativa"] == pytest.approx(0)

    def test_dividend_adjusted_source_uses_total_levels(self) -> None:
        a = PriceAdjustment.SPLIT_DIVIDEND
        bars = [bar(date(2026, 3, 2), 50, adj=a), bar(date(2026, 3, 3), 51, adj=a)]
        px = adjusted_ohlcv(build_return_series(bars, [], NOW), bars)
        assert px.basis is ReturnKind.TOTAL and px.close == (50.0, 51.0)
