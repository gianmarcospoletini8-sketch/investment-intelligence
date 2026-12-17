"""Confronto affiancato (ADR 0095): indicatori puri."""

from __future__ import annotations

from datetime import date, timedelta

import numpy as np
import pytest

from iip.engines import side_by_side as sbs

START = date(2020, 1, 1)


def _lv(daily: float, n: int = 2200) -> dict[date, float]:
    return {START + timedelta(days=i): 100 * (1 + daily) ** i for i in range(n)}


def test_returns_and_drawdown() -> None:
    lv = _lv(0.0002)
    assert sbs.annual_return(lv, 1) == pytest.approx(1.0002**365 - 1, rel=1e-3)
    assert sbs.annual_return(lv, 5) == pytest.approx(1.0002**365.25 - 1, rel=1e-3)
    assert sbs.annual_return(_lv(0.0002, 400), 3) is None  # storia troppo corta
    assert sbs.max_drawdown(lv) == 0.0
    lv[max(lv)] = lv[max(lv)] * 0.5
    assert sbs.max_drawdown(lv) == pytest.approx(-0.5, abs=1e-3)
    assert sbs.volatility({START: 1.0}) is None


def test_volatility_and_correlation() -> None:
    rng = np.random.default_rng(1)
    a = rng.normal(0, 0.01, 400)
    b = a + rng.normal(0, 0.001, 400)
    la = dict(zip([START + timedelta(days=i) for i in range(401)],
                  100 * np.cumprod(np.concatenate([[1.0], 1 + a])), strict=True))  # fmt: skip
    lb = dict(zip([START + timedelta(days=i) for i in range(401)],
                  100 * np.cumprod(np.concatenate([[1.0], 1 + b])), strict=True))  # fmt: skip
    vol = sbs.volatility(la)
    assert vol == pytest.approx(0.01 * 252**0.5, rel=0.15)
    c = sbs.correlations({"A": la, "B": lb, "C": {START: 1.0}})
    assert c["A"]["A"] == 1.0 and c["A"]["B"] > 0.98 and c["A"]["C"] is None
    m = sbs.metrics(la)
    assert set(m) == {"rendimento_1a", "rendimento_3a", "rendimento_5a", "volatilita_1a",
                      "perdita_massima_5a"} and m["rendimento_5a"] is None  # fmt: skip
