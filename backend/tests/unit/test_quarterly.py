"""Trimestri, semestri, TTM e capitalizzazione as-of (ADR 0013)."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest

from iip.core.periods import Period, PeriodType, classify_duration
from iip.core.provenance import Nature, Provenance
from iip.core.units import Unit, UnitKind
from iip.dal.models import CorporateAction, CorporateActionKind, Fact, PriceAdjustment, PriceBar
from iip.engines.fundamentals.concepts import Item
from iip.engines.fundamentals.quarterly import Granularity, build_quarters
from iip.engines.series.market_cap import market_cap

S = "CIK0000000001"
NOW = datetime(2026, 12, 7, tzinfo=UTC)
REV = "us-gaap:Revenues"
NI = "us-gaap:NetIncomeLoss"
OCF = "us-gaap:NetCashProvidedByUsedInOperatingActivities"
CASH = "us-gaap:CashAndCashEquivalentsAtCarryingValue"
EPS = "us-gaap:EarningsPerShareDiluted"


def _ts(d: date) -> datetime:
    return datetime(d.year, d.month, d.day, tzinfo=UTC)


def f(
    concept: str,
    value: float,
    start: date | None,
    end: date,
    filed: date,
    *,
    unit: str = "USD",
    subject: str = S,
    ref: str | None = None,
) -> Fact:
    if unit == "shares":
        u = Unit(kind=UnitKind.SHARES, label="shares")
    elif unit.endswith("/shares"):
        u = Unit(kind=UnitKind.MONEY_PER_SHARE, currency=unit[:3], label=unit)
    else:
        u = Unit(kind=UnitKind.MONEY, currency=unit, label=unit)
    return Fact(
        subject=subject,
        metric=concept,
        value=Decimal(str(value)),
        unit=u,
        period=Period(type=classify_duration(start, end), start=start, end=end),
        provenance=Provenance(
            source_id="sec_edgar",
            source_ref=ref or f"deposito {filed}",
            nature=Nature.OFFICIAL,
            known_at=_ts(filed),
            retrieved_at=NOW,
        ),
    )


Y0, Y1 = date(2024, 1, 1), date(2025, 1, 1)
E = {1: date(2024, 3, 31), 2: date(2024, 6, 30), 3: date(2024, 9, 30), 4: date(2024, 12, 31)}
FILED = {1: date(2024, 5, 2), 2: date(2024, 8, 2), 3: date(2024, 11, 1), 4: date(2025, 2, 1)}


def us_company() -> list[Fact]:
    """Come un 10-Q/10-K: ricavi trimestrali e progressivi, cassa operativa solo progressiva,
    quarto trimestre mai depositato."""
    out = [
        f(REV, 200, Y0, E[1], FILED[1]),
        f(REV, 250, date(2024, 4, 1), E[2], FILED[2]),
        f(REV, 450, Y0, E[2], FILED[2]),
        f(REV, 270, date(2024, 7, 1), E[3], FILED[3]),
        f(REV, 720, Y0, E[3], FILED[3]),
        f(REV, 1000, Y0, E[4], FILED[4]),
        f(NI, 20, Y0, E[1], FILED[1]),
        f(NI, 50, Y0, E[2], FILED[2]),
        f(NI, 75, Y0, E[3], FILED[3]),
        f(NI, 100, Y0, E[4], FILED[4]),
        f(OCF, 30, Y0, E[1], FILED[1]),
        f(OCF, 70, Y0, E[2], FILED[2]),
        f(OCF, 100, Y0, E[3], FILED[3]),
        f(OCF, 150, Y0, E[4], FILED[4]),
        f(EPS, 0.2, Y0, E[1], FILED[1], unit="USD/shares"),
        f(EPS, 0.3, date(2024, 4, 1), E[2], FILED[2], unit="USD/shares"),
    ]
    out += [f(CASH, 10 * q, None, E[q], FILED[q]) for q in E]
    # esercizio 2025, primo trimestre
    out += [
        f(REV, 300, Y1, date(2025, 3, 31), date(2025, 5, 2)),
        f(NI, 40, Y1, date(2025, 3, 31), date(2025, 5, 2)),
        f(OCF, 45, Y1, date(2025, 3, 31), date(2025, 5, 2)),
        f(CASH, 99, None, date(2025, 3, 31), date(2025, 5, 2)),
    ]
    return out


class TestQuarters:
    def test_q4_rebuilt_from_annual_minus_nine_months(self) -> None:
        h = build_quarters(us_company(), S, NOW)
        q2024 = [p for p in h.periods if p.fiscal_year_start == Y0]
        assert [(p.start, p.end) for p in q2024] == [
            (Y0, E[1]),
            (date(2024, 4, 1), E[2]),
            (date(2024, 7, 1), E[3]),
            (date(2024, 10, 1), E[4]),
        ]
        rev = [p.values[Item.REVENUE].value for p in q2024]
        assert rev == [200, 250, 270, 280]
        q4 = q2024[3].values[Item.REVENUE]
        assert q4.nature is Nature.DERIVED and "differenza" in (q4.note or "")
        assert q2024[1].values[Item.REVENUE].nature is Nature.OFFICIAL  # riportato da solo
        assert [p.values[Item.OPERATING_CASH_FLOW].value for p in q2024] == [30, 40, 30, 50]
        assert [p.values[Item.CASH].value for p in q2024] == [10, 20, 30, 40]

    def test_per_share_values_only_when_reported_for_the_quarter(self) -> None:
        h = build_quarters(us_company(), S, NOW)
        q = [p for p in h.periods if p.fiscal_year_start == Y0]
        assert q[0].values[Item.EPS_DILUTED].value == Decimal("0.2")  # Q1 = progressivo
        assert q[1].values[Item.EPS_DILUTED].value == Decimal("0.3")
        assert Item.EPS_DILUTED not in q[2].values  # mai per differenza
        assert h.ttm is not None and Item.EPS_DILUTED in h.ttm.missing

    def test_ttm_rolls_with_new_quarter(self) -> None:
        h = build_quarters(us_company(), S, NOW)
        assert h.ttm is not None
        assert h.ttm.granularity is Granularity.QUARTER
        assert (h.ttm.start, h.ttm.end) == (date(2024, 4, 1), date(2025, 3, 31))
        assert h.ttm.values[Item.REVENUE].value == 250 + 270 + 280 + 300
        assert h.ttm.values[Item.NET_INCOME].value == 30 + 25 + 25 + 40
        assert h.ttm.values[Item.CASH].value == 99  # voce di stato: ultimo valore
        assert h.ttm.known_at == _ts(date(2025, 5, 2))

    def test_ttm_as_of_before_new_filing_equals_fiscal_year(self) -> None:
        h = build_quarters(us_company(), S, _ts(date(2025, 3, 1)))
        assert h.ttm is not None
        assert (h.ttm.start, h.ttm.end) == (Y0, E[4])
        assert h.ttm.values[Item.REVENUE].value == 1000

    def test_as_of_mid_year_has_no_q4_and_no_ttm(self) -> None:
        h = build_quarters(us_company(), S, _ts(date(2024, 12, 1)))
        assert [p.end for p in h.periods] == [E[1], E[2], E[3]]
        assert h.ttm is None and h.ttm_reason

    def test_european_half_years(self) -> None:
        lei = "EXAMPLE0000000000LEI"
        facts = [
            f("ifrs-full:Revenue", 400, Y0, E[2], date(2024, 9, 10), unit="EUR", subject=lei),
            f("ifrs-full:Revenue", 1000, Y0, E[4], date(2025, 3, 20), unit="EUR", subject=lei),
            f(
                "ifrs-full:Revenue",
                500,
                Y1,
                date(2025, 6, 30),
                date(2025, 9, 10),
                unit="EUR",
                subject=lei,
            ),
        ]
        h = build_quarters(facts, lei, NOW)
        assert [p.type for p in h.periods] == [PeriodType.HALF_YEAR] * 3
        assert [p.values[Item.REVENUE].value for p in h.periods] == [400, 600, 500]
        assert h.ttm is not None and h.ttm.granularity is Granularity.HALF_YEAR
        assert h.ttm.values[Item.REVENUE].value == 1100

    def test_missing_ytd_leaves_item_absent(self) -> None:
        facts = [x for x in us_company() if not (x.metric == OCF and x.period.end == E[3])]
        h = build_quarters(facts, S, NOW)
        q = {p.end: p for p in h.periods}
        assert Item.OPERATING_CASH_FLOW not in q[E[3]].values
        assert Item.OPERATING_CASH_FLOW not in q[E[4]].values
        assert h.ttm is not None and Item.OPERATING_CASH_FLOW in h.ttm.missing


def _bar(
    d: date, close: float, adj: PriceAdjustment = PriceAdjustment.RAW, retrieved: datetime = NOW
) -> PriceBar:
    return PriceBar(
        instrument="X",
        trade_date=d,
        open=None,
        high=None,
        low=None,
        close=Decimal(str(close)),
        volume=None,
        currency="USD",
        adjustment=adj,
        provenance=Provenance(
            source_id="tiingo",
            nature=Nature.OBSERVED,
            known_at=_ts(d + timedelta(days=1)),
            retrieved_at=retrieved,
        ),
    )


class TestMarketCap:
    SHARES = "dei:EntityCommonStockSharesOutstanding"

    def test_shares_times_raw_price_with_later_split(self) -> None:
        facts = [f(self.SHARES, 1000, None, date(2026, 1, 20), date(2026, 2, 1), unit="shares")]
        split = CorporateAction(
            instrument="X",
            ex_date=date(2026, 3, 2),
            kind=CorporateActionKind.SPLIT,
            value=Decimal(2),
            currency=None,
            provenance=Provenance(
                source_id="tiingo",
                nature=Nature.OBSERVED,
                known_at=_ts(date(2026, 3, 2)),
                retrieved_at=NOW,
            ),
        )
        mc = market_cap(facts, [_bar(date(2026, 3, 3), 50)], [split], NOW)
        assert mc.value == 1000 * 2 * 50 and mc.split_factor == 2
        before = market_cap(facts, [_bar(date(2026, 2, 27), 100)], [split], _ts(date(2026, 3, 1)))
        assert before.value == 1000 * 100 and before.split_factor == 1

    def test_shares_not_yet_filed_are_not_used(self) -> None:
        facts = [f(self.SHARES, 1000, None, date(2026, 1, 20), date(2026, 2, 1), unit="shares")]
        mc = market_cap(facts, [_bar(date(2026, 1, 26), 10)], [], _ts(date(2026, 1, 28)))
        assert mc.value is None and "azioni" in (mc.reason or "")

    def test_cover_and_balance_sheet_mismatch_flagged(self) -> None:
        facts = [
            f(self.SHARES, 600, None, date(2026, 1, 20), date(2026, 2, 1), unit="shares"),
            f(
                "us-gaap:CommonStockSharesOutstanding",
                1000,
                None,
                date(2025, 12, 31),
                date(2026, 2, 1),
                unit="shares",
            ),
        ]
        mc = market_cap(facts, [_bar(date(2026, 3, 3), 10)], [], NOW)
        assert mc.value == 6_000 and mc.shares_concept == self.SHARES
        assert any("classi" in w for w in mc.warnings)

    def test_weighted_average_shares_as_declared_fallback(self) -> None:
        # bilanci ESEF senza azioni in circolazione: media ponderata dell'esercizio
        avg = f(
            "ifrs-full:WeightedAverageShares",
            1000,
            date(2025, 1, 1),
            date(2025, 12, 31),
            date(2026, 2, 1),
            unit="shares",
        )
        mc = market_cap([avg], [_bar(date(2026, 3, 3), 10)], [], NOW)
        assert mc.value == 10_000 and mc.shares_concept == "ifrs-full:WeightedAverageShares"
        assert any("media ponderata" in w for w in mc.warnings)
        cover = f(self.SHARES, 900, None, date(2026, 1, 20), date(2026, 2, 1), unit="shares")
        both = market_cap([avg, cover], [_bar(date(2026, 3, 3), 10)], [], NOW)
        assert both.value == 9_000 and not any("media ponderata" in w for w in both.warnings)

    def test_old_split_adjusted_price_refused(self) -> None:
        facts = [f(self.SHARES, 1000, None, date(2026, 1, 20), date(2026, 2, 1), unit="shares")]
        old = _bar(date(2026, 3, 3), 10, PriceAdjustment.SPLIT)
        mc = market_cap(facts, [old], [], NOW)
        assert mc.value is None and "split" in (mc.reason or "")
        fresh = _bar(date(2026, 3, 3), 10, PriceAdjustment.SPLIT, retrieved=_ts(date(2026, 3, 5)))
        assert market_cap(facts, [fresh], [], NOW).value == pytest.approx(10_000)
