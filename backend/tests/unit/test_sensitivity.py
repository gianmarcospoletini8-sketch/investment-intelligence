"""Sensibilita' a tassi, petrolio e dollaro (ADR 0062)."""

from __future__ import annotations

from datetime import date, timedelta

import numpy as np
import pytest

from iip.engines.portfolio.sensitivity import sensitivity, weekly_changes


def test_recovers_known_sensitivities() -> None:
    rng = np.random.default_rng(7)
    n = 156
    mkt = rng.normal(0, 0.02, n)
    oil = rng.normal(0, 0.05, n)
    dy = rng.normal(0, 0.1, n)
    usd = rng.normal(0, 0.01, n)
    y = 1.2 * mkt + 0.4 * oil - 0.05 * dy + 0.0 * usd + rng.normal(0, 0.003, n)
    regs = {"mercato": list(mkt), "petrolio": list(oil), "tassi": list(dy), "dollaro": list(usd)}
    out = sensitivity("XOM", list(y), regs)
    got = {s.factor: s for s in out.items}
    assert out.weeks == n and out.r2 is not None and out.r2 > 0.9
    assert got["mercato"].beta == pytest.approx(1.2, abs=0.05)
    assert got["petrolio"].beta == pytest.approx(0.4, abs=0.03) and got["petrolio"].reliable
    assert got["petrolio"].move == pytest.approx(got["petrolio"].beta * 0.20)
    assert got["tassi"].beta == pytest.approx(-0.05, abs=0.01)
    assert not got["dollaro"].reliable


def test_missing_weeks_and_changes() -> None:
    y = [0.01] * 60
    regs = {"mercato": [None] * 5 + [0.01, 0.02] * 26 + [None] * 3, "dollaro": [None] * 60}
    out = sensitivity("A", y, regs)
    assert out.missing == ["dollaro"] and out.weeks == 52
    short = sensitivity("A", y, {"mercato": [None] * 10 + [0.01] * 50, "tassi": [0.1] * 60})
    assert short.missing == ["mercato"] and short.reason == "variabili senza variazioni nel periodo"
    start = date(2026, 1, 2)
    weeks = [start + timedelta(days=7 * i) for i in range(3)]
    series = [(start, 100.0), (start + timedelta(days=7), 110.0)]
    rel = weekly_changes(weeks, series, relative=True)
    assert rel[0] is None and rel[1] == pytest.approx(0.10) and rel[2] == pytest.approx(0.0)
    late = weekly_changes(weeks + [start + timedelta(days=40)], series, relative=False)
    assert late[-1] is None  # ultimo livello troppo vecchio
