"""Scadenze del debito (ADR 0071)."""

from __future__ import annotations

import pytest

from iip.engines.fundamentals import debt_maturity as dm
from tests.unit.test_allocation import hist, year


def test_schedule_levels() -> None:
    h = hist(
        year(2023, debt_due_year1=10),
        year(2024, debt_due_year1=100, debt_due_year2=50, debt_due_year3=300, debt_due_year4=20,
             debt_due_year5=30, debt_due_after5=500, cash=60, free_cash_flow=50,
             interest_expense=40, total_debt=1000),
    )  # fmt: skip
    s = dm.schedule(h)
    assert s["esercizio"] == "2024-12-31" and s["totale"] == 1000
    assert s["prossimi_due_anni"] == 150 and s["livello"] == "medio"  # 150 <= 60 + 2*50
    assert s["muri"] == ["terzo anno"] and s["costo_medio_debito"] == pytest.approx(0.04)
    assert s["anni_di_flusso_per_due_anni"] == pytest.approx(1.8)
    assert s["scadenze"][0] == {"quando": "entro 12 mesi", "importo": 100.0}


def test_low_high_and_missing() -> None:
    low = dm.schedule(hist(year(2024, debt_due_year1=10, cash=100)))
    assert low["livello"] == "basso" and low["note"] == [
        "flusso di cassa libero non disponibile: considerato zero"
    ]
    high = dm.schedule(hist(year(2024, debt_due_year1=500, cash=10, free_cash_flow=-5)))
    assert high["livello"] == "alto" and high["anni_di_flusso_per_due_anni"] is None
    assert dm.schedule(hist(year(2024, cash=1)))["livello"] == "non_valutabile"
