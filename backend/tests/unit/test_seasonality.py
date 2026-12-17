import random
from datetime import date

import pytest

from iip.engines import seasonality as se


def levels_from(monthly: dict[tuple[int, int], float]) -> list[tuple[date, float]]:
    out = [(date(2009, 12, 31), 100.0)]
    v = 100.0
    for (y, m), r in sorted(monthly.items()):
        v *= 1 + r
        out.append((date(y, m, 28), v))
    return out


def test_monthly_returns_and_gaps() -> None:
    lv = [(date(2020, 1, 5), 100.0), (date(2020, 1, 31), 110.0), (date(2020, 2, 28), 121.0),
          (date(2020, 4, 30), 130.0)]  # fmt: skip
    rets = se.monthly_returns(lv)
    assert rets == [(2020, 2, pytest.approx(0.1))]  # marzo manca: aprile escluso


def test_holm() -> None:
    assert se.holm([0.01, 0.04, None, 0.03]) == [
        pytest.approx(0.03), pytest.approx(0.06), None, pytest.approx(0.06)
    ]  # fmt: skip


def test_strong_january_effect_detected() -> None:
    rng = random.Random(7)  # noqa: S311 - dati di prova
    monthly = {}
    for y in range(2010, 2030):
        for m in range(1, 13):
            monthly[(y, m)] = (0.08 if m == 1 else 0.0) + rng.gauss(0, 0.02)
    out = se.analyse(levels_from(monthly))
    jan = out["per_mese"][0]
    assert jan["significativo"] and jan["quota_positivi"] == 1.0
    assert "gennaio" in out["verdetto"]
    assert jan["p"] == min(r["p"] for r in out["per_mese"])


def test_no_effect_and_short_history() -> None:
    monthly = {(y, m): ((y + m) % 3 - 1) * 0.01 for y in range(2010, 2013) for m in range(1, 13)}
    out = se.analyse(levels_from(monthly))
    assert "servono almeno" in out["verdetto"]


def test_sell_in_may_pairs() -> None:
    monthly = {}
    for y in range(2010, 2022):
        for m in range(1, 13):
            monthly[(y, m)] = 0.02 if m in (11, 12, 1, 2, 3, 4) else -0.01 + (y % 3) * 0.001
    may = se.sell_in_may(se.monthly_returns(levels_from(monthly)))
    assert len(may["anni"]) == 11  # dal 2011: serve novembre dell'anno prima
    assert may["media_novembre_aprile"] > may["media_maggio_ottobre"] and may["significativo"]
