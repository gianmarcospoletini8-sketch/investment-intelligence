"""Qualita' dei bilanci (ADR 0123)."""

from __future__ import annotations

from datetime import date

import pytest

from iip.engines.fundamentals import earnings_quality as eq
from tests.unit.test_allocation import hist, year

BASE = dict(
    revenue=1000, cost_of_revenue=600, net_income=100, operating_cash_flow=150,
    total_assets=2000, current_assets=800, current_liabilities=400, debt_noncurrent=500,
    shares_outstanding=1000, depreciation_amortization=50,
)  # fmt: skip


def test_piotroski_perfect_and_weak() -> None:
    prev = year(2023, **BASE)
    better = {**BASE, "revenue": 1200, "cost_of_revenue": 650, "net_income": 150,
              "operating_cash_flow": 200, "current_assets": 900, "debt_noncurrent": 400,
              "shares_outstanding": 990}  # fmt: skip
    p = eq.piotroski(year(2024, **better), prev)
    assert p["punteggio"] == 9 and p["calcolabili"] == 9 and not p["parziale"]
    worse = {**BASE, "revenue": 900, "net_income": -50, "operating_cash_flow": -10,
             "current_assets": 700, "debt_noncurrent": 700, "shares_outstanding": 1200,
             "cost_of_revenue": 600}  # fmt: skip
    w = eq.piotroski(year(2024, **worse), prev)
    assert w["punteggio"] <= 1


def test_piotroski_partial_when_missing() -> None:
    p = eq.piotroski(year(2024, net_income=10), year(2023, net_income=5))
    assert p["parziale"] and p["calcolabili"] < 7


def test_sloan() -> None:
    cur = year(2024, **{**BASE, "net_income": 300, "operating_cash_flow": 100})
    s = eq.sloan(cur, year(2023, **BASE))
    assert s == pytest.approx(200 / 2000)


def test_beneish_needs_extras_then_computes() -> None:
    prev, cur = year(2023, **BASE), year(2024, **{**BASE, "revenue": 1100})
    b = eq.beneish(cur, prev, {}, {})
    assert b["m_score"] is None and "dsri" in b["mancano"]
    ex = {"crediti": 100.0, "spese_generali": 150.0, "immobilizzazioni": 600.0}
    b = eq.beneish(cur, prev, ex, ex)
    assert b["m_score"] is not None and not b["mancano"]
    i = b["indici"]
    expected = -4.84 + sum(eq.BENEISH_COEF[k] * i[k] for k in i)
    assert b["m_score"] == pytest.approx(expected)
    assert b["sopra_soglia"] == (b["m_score"] > -1.78)


def test_overview_skips_gaps() -> None:
    h = hist(year(2020, **BASE), year(2022, **BASE), year(2023, **BASE))
    out = eq.overview(h, {date(2023, 12, 31): {"crediti": 1.0}})
    assert [r["esercizio"] for r in out["anni"]] == ["2023-12-31"]
    assert out["ultimo"]["piotroski"]["calcolabili"] == 9
