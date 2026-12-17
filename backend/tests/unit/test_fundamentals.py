from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal

import pytest

from iip.core.provenance import Nature
from iip.engines.fundamentals.concepts import ALL_CONCEPTS, EXTENSIONS, REPORTED, Item
from iip.engines.fundamentals.ratios import cagr, compute_ratios
from iip.engines.fundamentals.statements import build_history
from tests.unit.engines_helpers import EU, NOW, US, fact, us_year


def ratios_by(history):  # type: ignore[no-untyped-def]
    return {(r.name, r.fiscal_year_end.year): r for r in compute_ratios(history)}


class TestConcepts:
    def test_every_item_has_candidates_with_known_prefix(self) -> None:
        for d in REPORTED:
            assert d.candidates
            for cand in d.candidates:
                for c in cand:
                    assert c.split(":")[0] in {"us-gaap", "ifrs-full"} or c in EXTENSIONS, c

    def test_no_concept_maps_to_two_items(self) -> None:
        seen: dict[str, Item] = {}
        for d in REPORTED:
            for cand in d.candidates:
                for c in cand:
                    assert seen.setdefault(c, d.item) is d.item, c
        assert len(seen) == len(ALL_CONCEPTS)


class TestStatements:
    def test_two_years_with_derived_items(self) -> None:
        h = build_history(us_year(2023) + us_year(2024), US, NOW)
        assert h.currency == "USD"
        assert [y.fiscal_year_end for y in h.years] == [date(2023, 12, 31), date(2024, 12, 31)]
        y = h.years[1]
        assert y.get(Item.REVENUE) == Decimal("1100.0")
        assert y.get(Item.GROSS_PROFIT) == Decimal("440.0")  # derivato: ricavi - costo
        assert y.values[Item.GROSS_PROFIT].nature is Nature.DERIVED
        assert y.values[Item.GROSS_PROFIT].concepts == ("revenue", "cost_of_revenue")
        assert y.get(Item.EBITDA) == Decimal("270.0")
        assert y.get(Item.FREE_CASH_FLOW) == Decimal("172.0")
        assert y.get(Item.TOTAL_DEBT) == Decimal(450)
        assert y.get(Item.NET_DEBT) == Decimal(300)
        assert y.values[Item.REVENUE].nature is Nature.OFFICIAL
        assert y.values[Item.REVENUE].source_refs == ("10-K FY2024",)

    def test_sum_candidate_records_missing_components(self) -> None:
        h = build_history(us_year(2024), US, NOW)
        debt = h.years[0].values[Item.DEBT_CURRENT]
        assert debt.concepts == ("us-gaap:LongTermDebtCurrent",)
        assert debt.nature is Nature.DERIVED
        assert debt.note is not None and "us-gaap:CommercialPaper" in debt.note

    def test_split_depreciation_and_amortization(self) -> None:
        # Come Microsoft e Alphabet: ammortamenti materiali e immateriali in due voci.
        facts = [
            fact("us-gaap:Revenues", 2000, 2024),
            fact("us-gaap:OperatingIncomeLoss", 500, 2024),
            fact("us-gaap:Depreciation", 80, 2024),
            fact("us-gaap:AmortizationOfIntangibleAssets", 20, 2024),
        ]
        y = build_history(facts, US, NOW).years[0]
        assert y.get(Item.DEPRECIATION_AMORTIZATION) == Decimal(100)
        assert y.get(Item.EBITDA) == Decimal(600)

    def test_ifrs_cash_flow_depreciation(self) -> None:
        # Come ASML: solo la rettifica nel rendiconto finanziario.
        facts = [
            fact("ifrs-full:Revenue", 1000, 2024, subject=EU, currency="EUR"),
            fact(
                "ifrs-full:ProfitLossFromOperatingActivities", 300, 2024, subject=EU, currency="EUR"
            ),
            fact(
                "ifrs-full:AdjustmentsForDepreciationAndAmortisationExpense",
                40,
                2024,
                subject=EU,
                currency="EUR",
            ),
        ]
        y = build_history(facts, EU, NOW).years[0]
        assert y.get(Item.EBITDA) == Decimal(340)

    def test_operating_income_estimated_when_not_reported(self) -> None:
        # Come Exxon, Chevron, ConocoPhillips: nessuna riga di utile operativo.
        facts = [
            fact("us-gaap:Revenues", 5000, 2024),
            fact(
                "us-gaap:IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest",
                900,
                2024,
            ),
            fact("us-gaap:InterestAndDebtExpense", 50, 2024),
            fact("us-gaap:DepreciationDepletionAndAmortization", 200, 2024),
        ]
        y = build_history(facts, US, NOW).years[0]
        oi = y.values[Item.OPERATING_INCOME]
        assert oi.value == Decimal(950)
        assert oi.nature is Nature.ESTIMATE
        assert oi.note is not None and "stimato" in oi.note
        assert y.get(Item.EBITDA) == Decimal(1150)

    def test_reported_operating_income_is_not_replaced(self) -> None:
        facts = [
            fact("us-gaap:Revenues", 5000, 2024),
            fact("us-gaap:OperatingIncomeLoss", 700, 2024),
            fact(
                "us-gaap:IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest",
                900,
                2024,
            ),
            fact("us-gaap:InterestExpense", 50, 2024),
        ]
        oi = build_history(facts, US, NOW).years[0].values[Item.OPERATING_INCOME]
        assert oi.value == Decimal(700) and oi.nature is Nature.OFFICIAL

    def test_cash_including_restricted_as_fallback(self) -> None:
        # Come Procter & Gamble: solo il totale con la cassa vincolata.
        facts = [
            fact("us-gaap:Revenues", 5000, 2024),
            fact("us-gaap:DebtCurrent", 100, 2024, instant=True),
            fact("us-gaap:LongTermDebtNoncurrent", 400, 2024, instant=True),
            fact(
                "us-gaap:CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents",
                150,
                2024,
                instant=True,
            ),
        ]
        y = build_history(facts, US, NOW).years[0]
        assert y.get(Item.NET_DEBT) == Decimal(350)

    def test_capex_from_productive_assets(self) -> None:
        # Come Nvidia e Chevron: nessuna voce specifica per gli impianti.
        facts = [
            fact("us-gaap:Revenues", 5000, 2024),
            fact("us-gaap:NetCashProvidedByUsedInOperatingActivities", 900, 2024),
            fact("us-gaap:PaymentsToAcquireProductiveAssets", 300, 2024),
        ]
        y = build_history(facts, US, NOW).years[0]
        assert y.get(Item.FREE_CASH_FLOW) == Decimal(600)

    def test_fcf_after_stock_compensation(self) -> None:
        """ADR 0066: FCF meno le stock option e i relativi indici sui ricavi."""
        facts = [
            fact("us-gaap:Revenues", 5000, 2024),
            fact("us-gaap:NetCashProvidedByUsedInOperatingActivities", 900, 2024),
            fact("us-gaap:PaymentsToAcquireProductiveAssets", 300, 2024),
            fact("us-gaap:ShareBasedCompensation", 250, 2024),
        ]
        hist = build_history(facts, US, NOW)
        y = hist.years[0]
        assert y.get(Item.SHARE_BASED_COMP) == Decimal(250)
        assert y.get(Item.FCF_AFTER_SBC) == Decimal(350)
        r = ratios_by(hist)
        assert r[("sbc_to_revenue", 2024)].value == Decimal("0.05")
        assert r[("fcf_after_sbc_margin", 2024)].value == Decimal("0.07")
        without = build_history(facts[:3], US, NOW)
        assert without.years[0].get(Item.FCF_AFTER_SBC) is None

    def test_candidate_priority(self) -> None:
        facts = us_year(2024) + [
            fact("us-gaap:RevenueFromContractWithCustomerExcludingAssessedTax", 999, 2024)
        ]
        y = build_history(facts, US, NOW).years[0]
        assert y.values[Item.REVENUE].concepts == ("us-gaap:Revenues",)

    def test_as_of_hides_later_restatement(self) -> None:
        restated = fact("us-gaap:Revenues", 1050, 2024, filed=date(2026, 2, 20), ref="10-K/A")
        facts = us_year(2024) + [restated]
        before = build_history(facts, US, datetime(2025, 6, 1, tzinfo=UTC)).years[0]
        after = build_history(facts, US, NOW).years[0]
        assert before.get(Item.REVENUE) == Decimal("1100.0")
        assert after.get(Item.REVENUE) == Decimal(1050)
        assert after.values[Item.REVENUE].source_refs == ("10-K/A",)

    def test_nothing_known_before_filing(self) -> None:
        h = build_history(us_year(2024), US, datetime(2025, 1, 1, tzinfo=UTC))
        assert h.years == () and h.currency is None

    def test_other_currency_excluded_with_warning(self) -> None:
        facts = us_year(2024) + [fact("us-gaap:Assets", 1, 2024, instant=True, currency="EUR")]
        h = build_history(facts, US, NOW)
        assert h.years[0].get(Item.TOTAL_ASSETS) == Decimal(2000)
        assert any("EUR" in w for w in h.warnings)

    def test_scale_applied(self) -> None:
        facts = [
            fact("ifrs-full:Revenue", 5, 2024, subject=EU, currency="EUR", scale=1e6),
            fact("ifrs-full:ProfitLoss", 1, 2024, subject=EU, currency="EUR", scale=1e6),
        ]
        y = build_history(facts, EU, NOW).years[0]
        assert y.currency == "EUR"
        assert y.get(Item.REVENUE) == Decimal(5_000_000)
        assert y.values[Item.NET_INCOME].concepts == ("ifrs-full:ProfitLoss",)

    def test_ifrs_statement(self) -> None:
        f = {"subject": EU, "currency": "EUR"}
        facts = [
            fact("ifrs-full:Revenue", 500, 2024, **f),
            fact("ifrs-full:ProfitLossFromOperatingActivities", 60, 2024, **f),
            fact("ifrs-full:ProfitLossAttributableToOwnersOfParent", 40, 2024, **f),
            fact("ifrs-full:ProfitLoss", 45, 2024, **f),
            fact("ifrs-full:CashAndCashEquivalents", 30, 2024, instant=True, **f),
            fact("ifrs-full:NoncurrentPortionOfNoncurrentBorrowings", 100, 2024, instant=True, **f),
            fact("ifrs-full:CurrentPortionOfNoncurrentBorrowings", 10, 2024, instant=True, **f),
            fact("ifrs-full:ShorttermBorrowings", 5, 2024, instant=True, **f),
            fact("ifrs-full:LeaseLiabilities", 20, 2024, instant=True, **f),
        ]
        y = build_history(facts, EU, NOW).years[0]
        assert y.get(Item.NET_INCOME) == Decimal(40)  # quota della capogruppo
        assert y.get(Item.DEBT_CURRENT) == Decimal(15)
        assert y.get(Item.NET_DEBT) == Decimal(85)  # 100 + 15 - 30, leasing esclusi
        assert y.get(Item.LEASE_LIABILITIES) == Decimal(20)

    def test_quarterly_facts_ignored(self) -> None:
        facts = us_year(2024) + [fact("us-gaap:Revenues", 300, 2024, quarter=True)]
        h = build_history(facts, US, NOW)
        assert len(h.years) == 1 and h.years[0].get(Item.REVENUE) == Decimal("1100.0")

    def test_negative_capex_flagged(self) -> None:
        y = build_history(
            us_year(2024, **{"us-gaap:PaymentsToAcquirePropertyPlantAndEquipment": -70}), US, NOW
        ).years[0]
        assert any("capex negativo" in w for w in y.warnings)

    def test_balance_sheet_check(self) -> None:
        y = build_history(us_year(2024, **{"us-gaap:Assets": 3000}), US, NOW).years[0]
        assert any("attivo diverso" in w for w in y.warnings)
        ok = build_history(us_year(2024), US, NOW).years[0]
        assert not any("attivo diverso" in w for w in ok.warnings)

    def test_conflicting_sources_warned(self) -> None:
        other = fact("us-gaap:Revenues", 1101, 2024).model_copy(
            update={
                "provenance": fact("us-gaap:Revenues", 1, 2024).provenance.model_copy(
                    update={"source_id": "altra_fonte"}
                )
            }
        )
        y = build_history(us_year(2024) + [other], US, NOW).years[0]
        assert any("valori diversi" in w for w in y.warnings)

    def test_other_subjects_ignored(self) -> None:
        h = build_history(us_year(2024), "CIK0000000002", NOW)
        assert h.years == ()


class TestRatios:
    def test_values(self) -> None:
        r = ratios_by(build_history(us_year(2023) + us_year(2024), US, NOW))
        assert r[("gross_margin", 2024)].value == Decimal("0.4")
        assert r[("operating_margin", 2024)].value == Decimal("0.2")
        assert r[("revenue_growth", 2024)].value == Decimal("0.1")
        assert r[("effective_tax_rate", 2024)].value == Decimal("0.2")
        assert r[("roe", 2024)].value == Decimal("0.198")  # 158,4 / 800
        assert r[("net_debt_to_ebitda", 2024)].value == Decimal("1.111111")
        assert r[("interest_coverage", 2024)].value == Decimal(11)
        # ROIC: 220 * 0,8 / media(800 + 300)
        assert r[("roic", 2024)].value == Decimal("0.16")

    def test_first_year_has_no_average_based_ratios(self) -> None:
        r = ratios_by(build_history(us_year(2024), US, NOW))
        assert r[("roe", 2024)].value is None
        assert "precedente" in (r[("roe", 2024)].reason or "")
        assert r[("revenue_growth", 2024)].value is None

    def test_missing_input_reason(self) -> None:
        facts = [f for f in us_year(2024) if f.metric != "us-gaap:InterestExpense"]
        r = ratios_by(build_history(facts, US, NOW))
        assert r[("interest_coverage", 2024)].value is None
        assert r[("interest_coverage", 2024)].reason == "mancano: interest_expense"

    def test_negative_equity_not_meaningful(self) -> None:
        over = {"us-gaap:StockholdersEquity": -100}
        r = ratios_by(build_history(us_year(2023, **over) + us_year(2024, **over), US, NOW))
        assert r[("roe", 2024)].value is None
        assert "negativo" in (r[("roe", 2024)].reason or "")

    def test_gap_year_breaks_growth(self) -> None:
        r = ratios_by(build_history(us_year(2022) + us_year(2024), US, NOW))
        assert r[("revenue_growth", 2024)].value is None

    def test_tax_rate_out_of_range(self) -> None:
        over = {"us-gaap:IncomeTaxExpenseBenefit": -50}
        r = ratios_by(build_history(us_year(2024, **over), US, NOW))
        assert r[("effective_tax_rate", 2024)].value is None
        assert "fuori" in (r[("effective_tax_rate", 2024)].reason or "")
        # petrolio e gas: oltre il 50% e' plausibile (imposte sull'estrazione), non oltre il 75%
        oil = ratios_by(
            build_history(us_year(2024, **{"us-gaap:IncomeTaxExpenseBenefit": 108}), US, NOW)
        )
        assert (oil[("effective_tax_rate", 2024)].value or 0) > Decimal("0.5")
        odd = ratios_by(
            build_history(us_year(2024, **{"us-gaap:IncomeTaxExpenseBenefit": 1000}), US, NOW)
        )
        assert "0%-75%" in (odd[("effective_tax_rate", 2024)].reason or "")

    def test_cagr(self) -> None:
        assert cagr(Decimal(100), Decimal(121), 2) == Decimal("0.1")
        assert cagr(Decimal(-1), Decimal(121), 2) is None
        with pytest.raises(TypeError):
            cagr(None, Decimal(1), 1)  # type: ignore[arg-type]


class TestEuropeanIssuers:
    """ADR 0018: utile ante imposte per identita', utile consolidato come ripiego, voci
    proprie della societa' mappate con nota (es. TotalEnergies)."""

    def _tte_like(self) -> list:  # type: ignore[type-arg]
        kw = {"subject": EU, "currency": "USD"}
        return [
            fact("ifrs-full:Revenue", 1000, 2025, **kw),
            fact("ifrs-full:ProfitLoss", 160, 2025, **kw),
            fact("ifrs-full:IncomeTaxExpenseContinuingOperations", 90, 2025, **kw),
            fact("ifrs-full:InterestExpense", 20, 2025, **kw),
            fact("ifrs-full:CashFlowsFromUsedInOperatingActivities", 300, 2025, **kw),
            fact("tot:PurchaseOfPropertyPlantAndEquipmentAndIntangibleAssets", 120, 2025, **kw),
        ]

    def test_pretax_identity_and_operating_estimate(self) -> None:
        y = build_history(self._tte_like(), EU, NOW).years[0]
        pretax = y.values[Item.PRETAX_INCOME]
        assert pretax.value == Decimal("250")
        assert pretax.nature is Nature.DERIVED and "IAS 1" in (pretax.note or "")
        assert y.get(Item.OPERATING_INCOME) == Decimal("270")  # stima: ante imposte + interessi
        assert y.values[Item.OPERATING_INCOME].nature is Nature.ESTIMATE

    def test_net_income_falls_back_to_consolidated_profit(self) -> None:
        y = build_history(self._tte_like(), EU, NOW).years[0]
        ni = y.values[Item.NET_INCOME]
        assert ni.value == Decimal("160") and "minoranze" in (ni.note or "")
        assert ni.nature is Nature.OFFICIAL

    def test_reported_pretax_is_not_overwritten(self) -> None:
        facts = self._tte_like() + [
            fact("ifrs-full:ProfitLossBeforeTax", 255, 2025, subject=EU, currency="USD")
        ]
        y = build_history(facts, EU, NOW).years[0]
        assert y.get(Item.PRETAX_INCOME) == Decimal("255")

    def test_extension_concept_is_mapped_with_note(self) -> None:
        y = build_history(self._tte_like(), EU, NOW).years[0]
        capex = y.values[Item.CAPEX]
        assert capex.value == Decimal("120")
        assert "voce propria della societa'" in (capex.note or "")
        assert y.get(Item.FREE_CASH_FLOW) == Decimal("180")

    def test_standard_concept_wins_over_extension(self) -> None:
        facts = self._tte_like() + [
            fact(
                "ifrs-full:PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities",
                100,
                2025,
                subject=EU,
                currency="USD",
            )
        ]
        y = build_history(facts, EU, NOW).years[0]
        assert y.get(Item.CAPEX) == Decimal("100") and y.values[Item.CAPEX].note is None

    def test_two_official_sources_disagreeing_are_flagged(self) -> None:
        """ESEF e 20-F SEC salvati sotto lo stesso LEI: se differiscono, avviso."""
        sec = fact(
            "ifrs-full:Revenue", 1001, 2025, subject=EU, currency="USD", filed=date(2026, 4, 1)
        )
        sec = sec.model_copy(
            update={"provenance": sec.provenance.model_copy(update={"source_id": "sec_edgar"})}
        )
        y = build_history(self._tte_like() + [sec], EU, NOW).years[0]
        assert y.get(Item.REVENUE) == Decimal("1001")  # la versione piu' recente
        assert any("valori diversi" in w and "sec_edgar" in w for w in y.warnings)
