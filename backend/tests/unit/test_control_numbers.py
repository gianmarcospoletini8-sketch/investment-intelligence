"""Numeri di controllo (ADR 0089): i calcoli confrontati con valori noti dei bilanci ufficiali.

Valori in milioni di dollari presi dai 10-K depositati alla SEC (conto economico e
rendiconto finanziario consolidati); i margini e l'aliquota attesi sono quelli che le
societa' stesse riportano nel documento, arrotondati al decimo di punto. Se un cambio al
codice dei bilanci o degli indici sposta questi numeri, il test lo dice subito.
"""

from __future__ import annotations

from decimal import Decimal

import pytest

from iip.engines.fundamentals.concepts import Item
from iip.engines.fundamentals.ratios import cagr, year_ratios
from iip.engines.fundamentals.statements import AnnualStatement, build_history
from tests.unit.engines_helpers import NOW, PRETAX, US, fact

# Apple, 10-K per l'esercizio chiuso il 30 settembre 2023
APPLE_FY2023 = {
    "us-gaap:RevenueFromContractWithCustomerExcludingAssessedTax": 383_285,
    "us-gaap:CostOfGoodsAndServicesSold": 214_137,
    "us-gaap:OperatingIncomeLoss": 114_301,
    PRETAX: 113_736,
    "us-gaap:IncomeTaxExpenseBenefit": 16_741,
    "us-gaap:NetIncomeLoss": 96_995,
    "us-gaap:DepreciationDepletionAndAmortization": 11_519,
    "us-gaap:ShareBasedCompensation": 10_833,
    "us-gaap:NetCashProvidedByUsedInOperatingActivities": 110_543,
    "us-gaap:PaymentsToAcquirePropertyPlantAndEquipment": 10_959,
}
# Microsoft, 10-K per l'esercizio chiuso il 30 giugno 2024
MICROSOFT_FY2024 = {
    "us-gaap:RevenueFromContractWithCustomerExcludingAssessedTax": 245_122,
    "us-gaap:CostOfRevenue": 74_114,
    "us-gaap:OperatingIncomeLoss": 109_433,
    PRETAX: 107_787,
    "us-gaap:IncomeTaxExpenseBenefit": 19_651,
    "us-gaap:NetIncomeLoss": 88_136,
    "us-gaap:NetCashProvidedByUsedInOperatingActivities": 118_548,
    "us-gaap:PaymentsToAcquirePropertyPlantAndEquipment": 44_477,
}


def _year(values: dict[str, int], fy: int) -> AnnualStatement:
    return build_history([fact(c, v, fy) for c, v in values.items()], US, NOW).years[0]


def _ratios(y: AnnualStatement) -> dict[str, float]:
    return {r.name: float(r.value) for r in year_ratios(y, None) if r.value is not None}


def test_apple_fy2023() -> None:
    y = _year(APPLE_FY2023, 2023)
    assert y.get(Item.GROSS_PROFIT) == Decimal(169_148)  # riportato: 169.148
    assert y.get(Item.FREE_CASH_FLOW) == Decimal(99_584)  # 110.543 - 10.959
    assert y.get(Item.EBITDA) == Decimal(125_820)  # 114.301 + 11.519
    assert y.get(Item.FCF_AFTER_SBC) == Decimal(88_751)  # 99.584 - 10.833
    r = _ratios(y)
    assert round(r["gross_margin"], 3) == 0.441  # 44,1% nel 10-K
    assert round(r["operating_margin"], 3) == 0.298
    assert round(r["net_margin"], 3) == 0.253
    assert round(r["effective_tax_rate"], 3) == 0.147  # 14,7% nel 10-K


def test_microsoft_fy2024() -> None:
    y = _year(MICROSOFT_FY2024, 2024)
    assert y.get(Item.GROSS_PROFIT) == Decimal(171_008)  # riportato: 171.008
    assert y.get(Item.FREE_CASH_FLOW) == Decimal(74_071)  # 118.548 - 44.477
    r = _ratios(y)
    assert round(r["gross_margin"], 3) == 0.698  # 69,8%
    assert round(r["operating_margin"], 3) == 0.446  # 44,6%
    assert round(r["effective_tax_rate"], 2) == 0.18  # 18% nel 10-K


def test_cagr_known_value() -> None:
    # da 100 a 200 in 10 anni: 2^(1/10) - 1 = 7,177%
    got = cagr(Decimal(100), Decimal(200), 10)
    assert got is not None and float(got) == pytest.approx(0.071773, abs=1e-6)


def test_gordon_textbook() -> None:
    # esempio classico: dividendo 2, costo del capitale 10%, crescita 5% -> 2,10 / 0,05 = 42
    from iip.engines.valuation.ddm import gordon

    assert gordon(2.0, 0.10, 0.05).value_per_share == pytest.approx(42.0)
