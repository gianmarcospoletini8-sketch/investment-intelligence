"""Impatto di uno scenario espresso come shock (ADR 0063)."""

from __future__ import annotations

import pytest

from iip.engines.portfolio.scenario import Shocks, clip, impact
from iip.engines.portfolio.sensitivity import InstrumentSensitivity, Sensitivity


def _s(factor: str, beta: float, se: float = 0.01, reliable: bool = True) -> Sensitivity:
    return Sensitivity(factor=factor, beta=beta, std_error=se, t=beta / se, reliable=reliable,
                       shock=0.1, move=beta * 0.1)  # fmt: skip


SENS = [
    InstrumentSensitivity(
        instrument="XOM", weeks=150, r2=0.5, items=[_s("mercato", 0.8), _s("petrolio", 0.4)]
    ),  # fmt: skip
    InstrumentSensitivity(
        instrument="AAPL",
        weeks=150,
        r2=0.6,
        items=[_s("mercato", 1.2), _s("petrolio", -0.05, 0.05, False)],
    ),  # fmt: skip
    InstrumentSensitivity(instrument="NEW", weeks=10, r2=None, items=[], reason="pochi dati"),
]


def test_impact_by_stock_and_portfolio() -> None:
    shocks = Shocks(mercato_pct=-10, petrolio_pct=50, tassi_pb=100)
    res = impact(shocks, SENS, {"XOM": 1000.0, "AAPL": 3000.0})
    by = {m.instrument: m for m in res.moves}
    assert by["XOM"].move == pytest.approx(0.8 * -0.10 + 0.4 * 0.5)
    assert by["XOM"].missing == ["tassi"] and by["XOM"].used == ["mercato", "petrolio"]
    assert by["AAPL"].weak == ["petrolio"]
    assert by["NEW"].move is None
    assert res.portfolio_move == pytest.approx(
        0.25 * by["XOM"].move + 0.75 * (by["AAPL"].move or 0)
    )
    assert res.covered_weight == pytest.approx(1.0) and res.portfolio_band is not None
    alone = impact(shocks, SENS)
    assert alone.portfolio_move is None and alone.covered_weight == 0.0
    assert impact(Shocks(), SENS).notes == ["nessuno shock indicato"]


def test_clip() -> None:
    s, notes = clip(Shocks(mercato_pct=-90, petrolio_pct=50))
    assert s.mercato_pct == -60 and s.petrolio_pct == 50 and len(notes) == 1
    assert s.by_factor() == {"mercato": -0.6, "petrolio": 0.5}
