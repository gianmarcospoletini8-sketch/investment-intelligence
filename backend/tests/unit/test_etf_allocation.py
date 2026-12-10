from datetime import date

import pytest

from iip.engines.decision.etf_allocation import allocate, cap_weights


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
