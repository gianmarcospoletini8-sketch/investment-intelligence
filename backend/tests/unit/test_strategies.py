"""Strategie alternative (ADR 0033): momentum, qualita' + momentum, rotazione ETF, nucleo."""

from __future__ import annotations

from datetime import date

import pytest

from iip.engines.decision.simulation import simulate_signal
from iip.engines.decision.strategies import (
    core_satellite,
    etf_rotation,
    from_start,
    momentum,
    stock_momentum,
)


def _dates(n: int) -> list[date]:
    out = []
    y, m = 2015, 1
    for _ in range(n):
        out.append(date(y, m, 28))
        m += 1
        if m == 13:
            y, m = y + 1, 1
    return out


D = _dates(30)


def _path(growth: float) -> dict[date, float]:
    return {d: 100 * (1 + growth) ** i for i, d in enumerate(D)}


def test_momentum_skips_last_month() -> None:
    lv = _path(0.01)
    lv[D[13]] = 1000.0  # salto nell'ultimo mese: escluso dal 12-1
    assert momentum(lv, D, 11) is None
    m = momentum(lv, D, 13)  # da 12 mesi fa a 1 mese fa
    assert m is not None and abs(m - (1.01**11 - 1)) < 1e-9


def test_stock_momentum_picks_strongest_members_quarterly() -> None:
    levels = {f"S{k}": _path(0.001 * k) for k in range(30)}
    members = {d: [f"S{k}" for k in range(30) if k != 29] for d in D}  # S29 fuori indice
    w = stock_momentum(D, members, levels, top=5)
    first = min(w)
    assert first == D[12]  # primo mese con 12 mesi di storia
    assert set(w[first]) == {"S28", "S27", "S26", "S25", "S24"}
    assert abs(sum(w[first].values()) - 1) < 1e-9
    assert all(d == first or d.month in (3, 6, 9, 12) for d in w)


def test_quality_filter_keeps_upper_half() -> None:
    levels = {f"S{k}": _path(0.001 * k) for k in range(10)}
    members = {d: list(levels) for d in D}
    quality = {d: {f"S{k}": float(10 - k) for k in range(10)} for d in D}  # i forti sono scadenti
    w = stock_momentum(D, members, levels, quality, top=3)
    assert set(w[min(w)]) == {"S2", "S3", "S4"}


def test_etf_rotation_goes_to_bonds_when_trend_negative() -> None:
    levels = {"UP": _path(0.02), "FLAT": _path(0.005), "DOWN": _path(-0.01), "IEF": _path(0.001)}
    w = etf_rotation(D, levels, ["UP", "FLAT", "DOWN"], top=3)
    assert w[D[12]] == {"UP": 1 / 3, "FLAT": 1 / 3, "IEF": 1 / 3}


def test_core_satellite_and_start() -> None:
    sat = from_start({D[14]: {"A": 0.5, "B": 0.5}}, D[12:])
    assert sat[D[12]] == {"SPY": 1.0}
    mixed = core_satellite(sat)
    assert mixed[D[12]] == {"SPY": 1.0}
    assert mixed[D[14]] == pytest.approx({"A": 0.15, "B": 0.15, "SPY": 0.7})


def test_delisted_stock_is_cashed_at_last_price() -> None:
    ds = D[:6]
    lv = {"A": {d: 100.0 for d in ds}, "GONE": {d: 100.0 for d in ds[:3]}}
    w = {ds[0]: {"A": 0.5, "GONE": 0.5}}
    r = simulate_signal("x", "x", ds, {}, lv, lv, 10_000.0, core=w, band=0.01)
    # dopo l'uscita la quota e' incassata all'ultimo prezzo, non resta ferma per sempre
    assert r.points[-1].cash_share > 0.4
    assert abs(r.end_value - r.points[2].value) < 10


def test_multifactor_combines_quality_value_and_momentum() -> None:
    from iip.engines.decision.strategies import Factors, multifactor  # noqa: PLC0415

    levels = {f"S{k}": _path(0.001 * k) for k in range(6)}  # S5 il piu' forte
    members = {d: list(levels) for d in D}
    # S0: debole ma ottimo in qualita' e valore; S4: forte ma caro e scadente
    f = {
        "S0": Factors(10.0, 5.0, 0.10),
        "S1": Factors(2.0, 30.0, 0.02),
        "S2": Factors(3.0, 25.0, 0.03),
        "S3": Factors(4.0, 20.0, 0.04),
        "S4": Factors(1.0, -5.0, 0.01),
        "S5": Factors(5.0, 15.0, 0.05),
    }
    w = multifactor(D, members, levels, {d: f for d in D}, top=2)
    assert set(w[min(w)]) == {"S5", "S0"}
