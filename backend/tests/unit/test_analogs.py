"""Analoghi storici (ADR 0127)."""

from __future__ import annotations

import math
import random

import pytest

from iip.engines import analogs as an


def _series(values: list[float], start_year: int = 2000) -> list[an.MonthEnd]:
    return [(start_year + i // 12, i % 12 + 1, v) for i, v in enumerate(values)]


def _walk(n: int, seed: int, drift: float = 0.005) -> list[float]:
    rng = random.Random(seed)  # noqa: S311
    v, out = 100.0, []
    for _ in range(n):
        v *= math.exp(drift + rng.gauss(0, 0.04))
        out.append(v)
    return out


def test_finds_planted_shape_without_lookahead() -> None:
    bubble = [100 * 1.06**i for i in range(24)]
    crash = [bubble[-1] * 0.93**i for i in range(1, 13)]
    old = _walk(60, 1) + bubble + crash + _walk(40, 2)
    now = _walk(100, 3) + [50 * 1.06**i for i in range(24)]
    uni = {"OLD": _series(old, 1990), "NOW": _series(now, 2016)}
    out = an.find("NOW", uni, window=24, horizon=12, top=3)
    first = out["analoghi"][0]
    assert first["id"] == "OLD" and first["correlazione"] > 0.99
    assert first["rendimento_dopo"] == pytest.approx(0.93**12 - 1, rel=1e-6)
    assert len(first["percorso"]) == 36
    # le finestre di NOW stesso non possono finire negli ultimi 12 mesi
    for r in out["analoghi"]:
        if r["id"] == "NOW":
            assert r["al"] <= "2025-04"


def test_pick_limits_overlap_and_per_instrument() -> None:
    ws = [an.Window("A", e, 0.99 - e / 1000, 0.1) for e in range(30, 60)]
    ws.append(an.Window("B", 40, 0.95, 0.0))
    got = an.pick(ws, 24, 10, 0.7)
    a = [w for w in got if w.instrument == "A"]
    assert len(a) == 2 and abs(a[0].end - a[1].end) >= 24
    assert any(w.instrument == "B" for w in got)


def test_compare_detects_difference() -> None:
    base = [0.01 * (i % 21 - 10) for i in range(400)]
    res = an.compare([-0.5, -0.45, -0.6, -0.55, -0.4], base)
    assert res["valutabile"] and res["p_a_caso"] < 0.01 and res["p_mann_whitney"] < 0.01
    assert not an.compare([0.1], base)["valutabile"]


def test_short_series_rejected() -> None:
    with pytest.raises(ValueError):
        an.find("X", {"X": _series([1.0] * 10)})
