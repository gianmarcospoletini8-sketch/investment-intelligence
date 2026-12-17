"""Liquidita' del titolo (ADR 0061)."""

from __future__ import annotations

import math
from datetime import date, timedelta

import pytest

from iip.engines.liquidity import Bar, liquidity, spread_estimate


def _bars(n: int, spread: float = 0.0, volume: float | None = 10_000) -> list[Bar]:
    """Prezzo fermo a 50; chiusura alternata sul denaro e sulla lettera."""
    out = []
    for i in range(n):
        c = 50 * (1 + spread / 2) if i % 2 else 50 * (1 - spread / 2)
        out.append(Bar(day=date(2026, 1, 1) + timedelta(days=i), high=50 * (1 + spread / 2),
                       low=50 * (1 - spread / 2), close=c, volume=volume))  # fmt: skip
    return out


def test_liquidity_days_and_levels() -> None:
    r = liquidity(_bars(80), 1.0, 50_000)
    assert r.sessions == 60 and r.adv_eur == pytest.approx(500_000)
    assert r.days_to_sell == pytest.approx(1.0) and r.level == "alta"
    assert liquidity(_bars(80), 1.0, 200_000).level == "media"
    assert liquidity(_bars(80), 0.5, 200_000).level == "bassa"  # 8 giorni
    none = liquidity(_bars(80, volume=None), 1.0, 50_000)
    assert none.adv_eur is None and none.level == "non_misurabile" and none.notes
    nofx = liquidity(_bars(80), None, 50_000)
    assert nofx.days_to_sell is None and "cambio" in nofx.notes[0]


def test_spread_estimate() -> None:
    s, pairs = spread_estimate(_bars(60, spread=0.0))
    assert s == 0.0 and pairs == 59
    wide, _ = spread_estimate(_bars(60, spread=0.02))
    assert wide is not None and 0.005 < wide < 0.03
    assert spread_estimate(_bars(10))[0] is None
    r = liquidity(_bars(80, spread=0.02), 1.0, 1_000)
    assert r.level == "media" and any("spread" in n for n in r.notes)
    assert not math.isnan(r.spread or 0)
