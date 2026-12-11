from datetime import date

import pytest

from iip.engines.decision.etf_allocation import Variant, allocate, cap_weights


def _months(n: int) -> list[date]:
    out = []
    y, m = 2018, 1
    for _ in range(n):
        out.append(date(y, m, 28))
        m += 1
        if m == 13:
            y, m = y + 1, 1
    return out


def _path(d: list[date], growth: float, wobble: float = 0.02) -> dict[date, float]:
    return {x: 100 * (1 + growth) ** k * (1 + wobble * (-1) ** k) for k, x in enumerate(d)}


def test_cap_weights_redistributes_excess() -> None:
    w = cap_weights({"A": 8.0, "B": 1.0, "C": 1.0})
    assert w["A"] == pytest.approx(0.6)
    assert w["B"] == pytest.approx(0.2) and w["C"] == pytest.approx(0.2)
    assert sum(w.values()) == pytest.approx(1.0)


def test_short_history_uses_first_available() -> None:
    d = _months(5)
    lv = {"B": _path(d, 0.01), "A": _path(d, 0.01)}
    a = allocate(d, lv, ["A", "B"])
    assert a[d[4]].weights == {"A": 1.0}


def test_top3_inverse_vol_and_trend_filter() -> None:
    d = _months(40)
    lv = {
        "UP": _path(d, 0.01, 0.01),
        "UP2": _path(d, 0.008, 0.03),
        "FLAT": _path(d, 0.0, 0.01),
        "DOWN": _path(d, -0.02, 0.01),
    }
    a = allocate(d, lv, ["UP", "UP2", "FLAT", "DOWN"])[d[-1]]
    assert "DOWN" not in a.weights  # punteggio basso e sotto la tendenza
    assert set(a.weights) <= {"UP", "UP2", "FLAT"}
    assert sum(a.weights.values()) <= 1 + 1e-9
    assert max(a.weights.values()) <= 0.6 + 1e-9


def test_no_look_ahead() -> None:
    d = _months(30)
    lv = {"A": _path(d, 0.01), "B": _path(d, 0.005)}
    base = allocate(d, lv, ["A", "B"])
    crash = {"A": {**lv["A"], **{x: 1.0 for x in d[20:]}}, "B": lv["B"]}
    changed = allocate(d, crash, ["A", "B"])
    for x in d[:20]:
        assert base[x].weights == changed[x].weights


def _falling_trend() -> tuple[list[date], dict[str, dict[date, float]]]:
    """A sale a lungo, poi cala negli ultimi mesi (sotto la media a 10 mesi)."""
    d = _months(40)
    a = {x: 100 * 1.02**k if k < 34 else 100 * 1.02**34 * 0.97 ** (k - 34) for k, x in enumerate(d)}
    return d, {"A": a, "B": _path(d, 0.005, 0.01), "C": _path(d, 0.002, 0.01)}


def test_variant_without_filter_keeps_falling_etf() -> None:
    d, lv = _falling_trend()
    full = allocate(d, lv, ["A", "B", "C"])[d[-1]]
    free = allocate(d, lv, ["A", "B", "C"], Variant.NO_FILTER)[d[-1]]
    assert "A" not in full.weights  # sotto la tendenza: liquidita'
    assert "A" in free.weights
    assert sum(free.weights.values()) == pytest.approx(1.0)


def test_variant_strength_picks_two_strongest_equal_weight() -> None:
    d = _months(30)
    lv = {
        "UP": _path(d, 0.02, 0.05),
        "UP2": _path(d, 0.01, 0.05),
        "FLAT": _path(d, 0.0, 0.001),
    }
    a = allocate(d, lv, ["FLAT", "UP", "UP2"], Variant.STRENGTH)[d[-1]]
    assert a.weights == {"UP": 0.5, "UP2": 0.5}


def test_variants_no_look_ahead() -> None:
    d = _months(30)
    lv = {"A": _path(d, 0.01), "B": _path(d, 0.005), "C": _path(d, 0.0)}
    crash = {**lv, "A": {**lv["A"], **{x: 1.0 for x in d[20:]}}}
    for v in Variant:
        base, changed = allocate(d, lv, ["A", "B", "C"], v), allocate(d, crash, ["A", "B", "C"], v)
        for x in d[:20]:
            assert base[x].weights == changed[x].weights
