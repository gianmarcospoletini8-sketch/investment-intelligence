"""Pagella dell'allocazione del capitale (ADR 0070)."""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal

import pytest

from iip.core.provenance import Nature
from iip.core.units import UnitKind
from iip.engines.fundamentals import allocation as al
from iip.engines.fundamentals.concepts import Item
from iip.engines.fundamentals.statements import AnnualStatement, FinancialHistory, LineValue

T = datetime(2025, 3, 1, tzinfo=UTC)


def year(y: int, **vals: float) -> AnnualStatement:
    values = {
        Item(k): LineValue(
            item=Item(k), value=Decimal(str(v)), unit=UnitKind.MONEY, currency="USD",
            nature=Nature.OFFICIAL, concepts=(), source_refs=(), known_at=T,
        )
        for k, v in vals.items()
    }  # fmt: skip
    return AnnualStatement(
        subject="S", fiscal_year_end=date(y, 12, 31), period_start=None, currency="USD",
        values=values,
    )  # fmt: skip


def hist(*years: AnnualStatement) -> FinancialHistory:
    return FinancialHistory(subject="S", as_of=T, currency="USD", years=years)


def good(y: int, k: float) -> AnnualStatement:
    return year(
        y, operating_income=100 * k, income_tax=20 * k, pretax_income=100 * k,
        equity_total=400 + 100 * k, net_debt=100, total_debt=200, cash=100,
        operating_cash_flow=120, capex=30, acquisitions=10, dividends_paid=30, buybacks=40,
        share_based_compensation=5, shares_diluted=1000 * (0.97 ** (y - 2020)),
    )  # fmt: skip


def test_scorecard_good() -> None:
    s = al.scorecard(hist(*[good(2020 + i, 1 + 0.2 * i) for i in range(5)]))
    assert s["esercizi"] == 4 and s["dal"] == "2020-12-31"
    assert s["flusso_libero"] == pytest.approx(4 * 90)
    assert s["impieghi"]["riacquisti"] == pytest.approx(160)
    assert s["quote"]["investimenti"] == pytest.approx(120 / 440)
    # NOPAT +64 (80*0.8) su capitale +80: 80%
    assert s["rendimento_capitale_aggiunto"] == pytest.approx(0.8)
    assert s["azioni_variazione_annua"] == pytest.approx(-0.03)
    assert s["distribuito_su_flusso_libero"] == pytest.approx(280 / 360)
    assert s["voti"] == {"reinvestimento": "A", "azioni": "A", "finanziamento": "A"}
    assert s["voto"] == "A" and s["debito_variazione"] == 0


def test_scorecard_poor_and_missing() -> None:
    bad = [
        year(2020 + i, operating_cash_flow=50, capex=60, dividends_paid=20, buybacks=0,
             shares_diluted=1000 * 1.05**i, total_debt=100 + 50 * i)
        for i in range(4)
    ]  # fmt: skip
    s = al.scorecard(hist(*bad))
    assert s["voti"]["finanziamento"] == "D" and s["voti"]["azioni"] == "D"
    assert s["voti"]["reinvestimento"] == "n.d." and s["nota_rendimento"]
    assert s["impieghi"]["acquisizioni"] is None and s["voto"] == "D"
    assert al.scorecard(hist(good(2020, 1)))["voto"] == "n.d."


def test_grade() -> None:
    assert al.grade(0.12, (0.15, 0.10, 0.05), True) == "B"
    assert al.grade(0.005, (-0.02, 0.0, 0.01), False) == "C"
    assert al.grade(None, (1, 2, 3), True) == "n.d."
