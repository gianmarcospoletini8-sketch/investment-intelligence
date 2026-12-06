"""Costruttori di fatti sintetici per i test dei motori (entita' fittizie)."""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal

from iip.core.periods import Period, PeriodType
from iip.core.provenance import Nature, Provenance
from iip.core.units import Unit, UnitKind
from iip.dal.models import Fact

US = "CIK0000000001"
EU = "EXAMPLE0000000000LEI"
NOW = datetime(2026, 12, 6, tzinfo=UTC)

SHARES = {
    "us-gaap:WeightedAverageNumberOfDilutedSharesOutstanding",
    "ifrs-full:AdjustedWeightedAverageShares",
}
PER_SHARE = {"us-gaap:EarningsPerShareDiluted", "ifrs-full:DilutedEarningsLossPerShare"}


def fact(
    concept: str,
    value: float | int | str,
    fy: int,
    *,
    instant: bool = False,
    subject: str = US,
    currency: str = "USD",
    filed: date | None = None,
    scale: float = 1.0,
    ref: str | None = None,
    quarter: bool = False,
) -> Fact:
    end = date(fy, 12, 31)
    if concept in SHARES:
        unit = Unit(kind=UnitKind.SHARES, label="shares")
    elif concept in PER_SHARE:
        unit = Unit(kind=UnitKind.MONEY_PER_SHARE, currency=currency, label=f"{currency}/shares")
    else:
        unit = Unit(kind=UnitKind.MONEY, currency=currency, scale=scale, label=currency)
    if instant:
        period = Period(type=PeriodType.INSTANT, end=end)
    elif quarter:
        period = Period(type=PeriodType.QUARTER, start=date(fy, 10, 1), end=end)
    else:
        period = Period(type=PeriodType.YEAR, start=date(fy, 1, 1), end=end)
    filed = filed or date(fy + 1, 2, 15)
    return Fact(
        subject=subject,
        metric=concept,
        value=Decimal(str(value)),
        unit=unit,
        period=period,
        provenance=Provenance(
            source_id="sec_edgar" if subject.startswith("CIK") else "esef",
            source_ref=ref or f"10-K FY{fy}",
            nature=Nature.OFFICIAL,
            known_at=datetime(filed.year, filed.month, filed.day, tzinfo=UTC),
            retrieved_at=NOW,
        ),
    )


PRETAX = (
    "us-gaap:"
    "IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest"
)


def us_year(fy: int, scale_rev: float = 1.0, subject: str = US, **over: float) -> list[Fact]:
    """Un esercizio completo e coerente di un'azienda USA fittizia (valori in USD)."""
    k = 1 + (fy - 2023) * 0.1
    d = {
        "us-gaap:Revenues": 1000 * k,
        "us-gaap:CostOfRevenue": 600 * k,
        "us-gaap:OperatingIncomeLoss": 200 * k,
        "us-gaap:DepreciationDepletionAndAmortization": 50,
        "us-gaap:InterestExpense": 20,
        PRETAX: 180 * k,
        "us-gaap:IncomeTaxExpenseBenefit": 36 * k,
        "us-gaap:NetIncomeLoss": 144 * k,
        "us-gaap:EarningsPerShareDiluted": 1.44 * k,
        "us-gaap:WeightedAverageNumberOfDilutedSharesOutstanding": 100,
        "us-gaap:NetCashProvidedByUsedInOperatingActivities": 220 * k,
        "us-gaap:PaymentsToAcquirePropertyPlantAndEquipment": 70,
        "us-gaap:PaymentsOfDividends": 40,
    }
    inst = {
        "us-gaap:CashAndCashEquivalentsAtCarryingValue": 150,
        "us-gaap:AssetsCurrent": 500,
        "us-gaap:Assets": 2000,
        "us-gaap:LiabilitiesCurrent": 250,
        "us-gaap:Liabilities": 1200,
        "us-gaap:LongTermDebtNoncurrent": 400,
        "us-gaap:LongTermDebtCurrent": 50,
        "us-gaap:StockholdersEquity": 800,
    }
    d.update({k_: v for k_, v in over.items() if k_ in d})
    inst.update({k_: v for k_, v in over.items() if k_ in inst})
    out = [fact(c, round(v, 6), fy, subject=subject) for c, v in d.items()]
    out += [fact(c, v, fy, instant=True, subject=subject) for c, v in inst.items()]
    return out
