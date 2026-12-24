"""Liquidita' delle banche centrali (ADR 0080): liquidita' netta, variazioni, stato."""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from iip.engines.regime import cb_liquidity as cbl

TODAY = date(2026, 12, 17)
WEEKS = [TODAY - timedelta(days=7 * k) for k in range(120, -1, -1)]


def test_liquidity() -> None:
    fed = [(d, 7_000_000.0 + k * 1000) for k, d in enumerate(WEEKS)]  # milioni
    tga = [(d, 800_000.0) for d in WEEKS]
    rrp = [(d, 100.0) for d in WEEKS]  # miliardi
    ecb = [(d, 6_000_000.0 - k * 2000) for k, d in enumerate(WEEKS)]
    spy = [(d, 500.0 + k) for k, d in enumerate(WEEKS)]
    future = [(TODAY + timedelta(days=7), 1e9)]
    out = cbl.liquidity(fed + future, tga, rrp, ecb, spy, TODAY)
    assert out["giorno"] == TODAY.isoformat() and out["fed"] == pytest.approx(7120.0)
    assert out["netta"] == pytest.approx(7120.0 - 800.0 - 100.0)
    assert out["stato"] == "espansione"
    assert out["netta_variazioni"]["13_settimane"] == pytest.approx(6220 / 6207 - 1)
    assert out["bce_variazioni"]["52_settimane"] < 0
    assert out["sp500_variazioni"]["4_settimane"] == pytest.approx(620 / 616 - 1)
    assert out["storico"][-1]["sp500"] == 620.0
    assert len(out["storico"]) == len(WEEKS)
    old = [(date(2003, 1, 1), 700_000.0)]
    long = cbl.liquidity(old + fed, tga, rrp, ecb, spy, TODAY)["storico"]
    assert long[0]["giorno"] == "2003-01-01"  # tutta la storia salvata, non solo 10 anni
    assert long[0]["netta"] is None and long[0]["sp500"] is None
    no_net = cbl.liquidity(fed, [], [], [], [], TODAY)
    assert no_net["stato"] == "non_valutabile" and no_net["netta"] is None
    assert cbl.liquidity([], [], [], [], [], TODAY)["stato"] == "non_valutabile"
