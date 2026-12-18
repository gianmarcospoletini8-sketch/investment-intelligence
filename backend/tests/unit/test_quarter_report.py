"""Ultimo trimestre contro l'anno prima (ADR 0129)."""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal

from iip.ai import results_ai
from iip.core.periods import PeriodType
from iip.core.provenance import Nature
from iip.core.units import UnitKind
from iip.engines.fundamentals import quarter_report as qr
from iip.engines.fundamentals.concepts import Item
from iip.engines.fundamentals.quarterly import QuarterlyHistory, SubPeriod
from iip.engines.fundamentals.statements import LineValue

T = datetime(2026, 11, 1, tzinfo=UTC)


def _lv(item: Item, v: float, kind: UnitKind = UnitKind.MONEY) -> LineValue:
    return LineValue(item=item, value=Decimal(str(v)), unit=kind, currency="USD",
                     nature=Nature.OFFICIAL, concepts=("x",), source_refs=("10-Q 1",),
                     known_at=T)  # fmt: skip


def _q(end: date, rev: float, op: float, ni: float, eps: float) -> SubPeriod:
    start = date(end.year, end.month - 2, 1)
    vals = {
        Item.REVENUE: _lv(Item.REVENUE, rev),
        Item.OPERATING_INCOME: _lv(Item.OPERATING_INCOME, op),
        Item.NET_INCOME: _lv(Item.NET_INCOME, ni),
        Item.EPS_DILUTED: _lv(Item.EPS_DILUTED, eps, UnitKind.MONEY_PER_SHARE),
        Item.OPERATING_CASH_FLOW: _lv(Item.OPERATING_CASH_FLOW, 30e9),
        Item.CAPEX: _lv(Item.CAPEX, -5e9),
    }
    return SubPeriod(start=start, end=end, fiscal_year_start=date(end.year, 1, 1),
                     type=PeriodType.QUARTER, currency="USD", values=vals)  # fmt: skip


def test_report_vs_prior_year_and_ai_numbers() -> None:
    periods = (
        _q(date(2025, 9, 30), 100e9, 30e9, 20e9, 1.30),
        _q(date(2026, 6, 30), 105e9, 31e9, 21e9, 1.35),
        _q(date(2026, 9, 30), 110e9, 35e9, 25e9, 1.62),
    )
    rep = qr.report(QuarterlyHistory(subject="S", as_of=T, currency="USD", periods=periods))
    assert rep is not None and rep["anno_prima"]["al"] == "2025-09-30"
    rows = {r["voce"]: r for r in rep["voci"]}
    assert rows["ricavi"]["ora"] == "110,00 mld USD" and rows["ricavi"]["variazione"] == "10,0%"
    assert rows["utile_netto"]["variazione"] == "25,0%"
    assert rows["eps_diluito"]["ora"] == "1,62 USD"
    assert rows["flusso_libero"]["ora"] == "25,00 mld USD"
    assert rows["margine_operativo"]["variazione"] == "1,8 punti"
    facts = qr.ai_facts("AAA", rep)
    raw = {"sintesi": "Ricavi a 110,00 mld USD (+10,0%).", "positivi": [], "negativi": []}
    assert results_ai.parse(raw, facts)[1] == []
    bad = {"sintesi": "Ricavi su del 12%.", "positivi": [], "negativi": []}
    assert results_ai.parse(bad, facts)[1] == ["12"]


def test_negative_base_has_no_growth_and_empty_history() -> None:
    periods = (
        _q(date(2025, 9, 30), 100e9, -5e9, -2e9, -0.1),
        _q(date(2026, 9, 30), 110e9, 5e9, 3e9, 0.2),
    )
    rep = qr.report(QuarterlyHistory(subject="S", as_of=T, currency="USD", periods=periods))
    assert rep is not None
    rows = {r["voce"]: r for r in rep["voci"]}
    assert rows["utile_netto"]["variazione"] is None
    assert qr.report(QuarterlyHistory(subject="S", as_of=T, currency="USD")) is None
    assert qr.it_number(1234567.891, 2) == "1.234.567,89"
