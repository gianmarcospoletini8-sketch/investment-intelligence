"""Mappa dei concetti XBRL verso le voci canoniche della piattaforma.

Ogni voce ha un elenco ordinato di candidati: si usa il primo presente nel periodo.
Un candidato puo' essere la somma di piu' concetti (es. debito a breve = quota corrente
del debito a lungo + prestiti a breve + commercial paper). La voce risultante ricorda
sempre quali concetti l'hanno prodotta, cosi' ogni numero e' verificabile sul deposito.

Convenzione di segno: le uscite (capex, dividendi, imposte, interessi) sono positive,
come nelle tassonomie US-GAAP e IFRS. Un valore negativo viene segnalato, non corretto.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from iip.core.units import UnitKind


class Item(StrEnum):
    # Conto economico (durata)
    REVENUE = "revenue"
    COST_OF_REVENUE = "cost_of_revenue"
    GROSS_PROFIT = "gross_profit"
    OPERATING_INCOME = "operating_income"
    DEPRECIATION_AMORTIZATION = "depreciation_amortization"
    INTEREST_EXPENSE = "interest_expense"
    PRETAX_INCOME = "pretax_income"
    INCOME_TAX = "income_tax"
    NET_INCOME = "net_income"  # attribuibile agli azionisti della capogruppo
    PROFIT_TOTAL = "profit_total"  # utile netto consolidato, incluse le minoranze
    EPS_DILUTED = "eps_diluted"
    SHARES_DILUTED = "shares_diluted"  # media ponderata dell'esercizio
    # Stato patrimoniale (istante)
    CASH = "cash"
    CURRENT_ASSETS = "current_assets"
    TOTAL_ASSETS = "total_assets"
    CURRENT_LIABILITIES = "current_liabilities"
    TOTAL_LIABILITIES = "total_liabilities"
    DEBT_CURRENT = "debt_current"
    DEBT_NONCURRENT = "debt_noncurrent"
    LEASE_LIABILITIES = "lease_liabilities"
    EQUITY_PARENT = "equity_parent"
    EQUITY_TOTAL = "equity_total"  # incluse le minoranze
    MINORITY_INTEREST = "minority_interest"
    SHARES_OUTSTANDING = "shares_outstanding"
    # Rimborsi di capitale del debito a lungo termine per anno (ADR 0071)
    DEBT_DUE_Y1 = "debt_due_year1"
    DEBT_DUE_Y2 = "debt_due_year2"
    DEBT_DUE_Y3 = "debt_due_year3"
    DEBT_DUE_Y4 = "debt_due_year4"
    DEBT_DUE_Y5 = "debt_due_year5"
    DEBT_DUE_LATER = "debt_due_after5"
    # Rendiconto finanziario (durata)
    OPERATING_CASH_FLOW = "operating_cash_flow"
    CAPEX = "capex"
    DIVIDENDS_PAID = "dividends_paid"
    BUYBACKS = "buybacks"
    # pagamenti per acquisire societa', al netto della cassa acquisita (ADR 0070)
    ACQUISITIONS = "acquisitions"
    # costo delle azioni date ai dipendenti, aggiunto al flusso operativo (ADR 0066)
    SHARE_BASED_COMP = "share_based_compensation"
    # Voci derivate (calcolate dalla piattaforma, natura 'derived')
    EBITDA = "ebitda"
    FREE_CASH_FLOW = "free_cash_flow"
    FCF_AFTER_SBC = "fcf_after_sbc"  # flusso di cassa libero meno le stock option
    TOTAL_DEBT = "total_debt"
    NET_DEBT = "net_debt"


class Timing(StrEnum):
    DURATION = "duration"  # valore riferito all'esercizio
    INSTANT = "instant"  # valore alla data di chiusura


@dataclass(frozen=True)
class ItemDef:
    item: Item
    timing: Timing
    unit: UnitKind
    # Ogni candidato e' una tupla di concetti da sommare; in ordine di preferenza.
    candidates: tuple[tuple[str, ...], ...]


def _one(*concepts: str) -> tuple[tuple[str, ...], ...]:
    return tuple((c,) for c in concepts)


D, I_ = Timing.DURATION, Timing.INSTANT
M, PS, SH = UnitKind.MONEY, UnitKind.MONEY_PER_SHARE, UnitKind.SHARES

REPORTED: tuple[ItemDef, ...] = (
    ItemDef(
        Item.REVENUE,
        D,
        M,
        _one(
            "us-gaap:Revenues",
            "us-gaap:RevenueFromContractWithCustomerExcludingAssessedTax",
            "us-gaap:RevenueFromContractWithCustomerIncludingAssessedTax",
            "us-gaap:SalesRevenueNet",
            "ifrs-full:Revenue",
            "ifrs-full:RevenueFromContractsWithCustomers",
        ),
    ),
    ItemDef(
        Item.COST_OF_REVENUE,
        D,
        M,
        _one(
            "us-gaap:CostOfRevenue",
            "us-gaap:CostOfGoodsAndServicesSold",
            "us-gaap:CostOfGoodsSold",
            "ifrs-full:CostOfSales",
        ),
    ),
    ItemDef(Item.GROSS_PROFIT, D, M, _one("us-gaap:GrossProfit", "ifrs-full:GrossProfit")),
    ItemDef(
        Item.OPERATING_INCOME,
        D,
        M,
        _one("us-gaap:OperatingIncomeLoss", "ifrs-full:ProfitLossFromOperatingActivities"),
    ),
    ItemDef(
        Item.DEPRECIATION_AMORTIZATION,
        D,
        M,
        (
            ("us-gaap:DepreciationDepletionAndAmortization",),
            ("us-gaap:DepreciationAndAmortization",),
            ("us-gaap:DepreciationAmortizationAndAccretionNet",),
            ("us-gaap:DepreciationAmortizationAndOther",),
            # Es. Microsoft e Alphabet: ammortamenti materiali e immateriali in due voci.
            ("us-gaap:Depreciation", "us-gaap:AmortizationOfIntangibleAssets"),
            ("ifrs-full:DepreciationAndAmortisationExpense",),
            # Es. ASML: la voce del rendiconto finanziario (rettifica dell'utile).
            ("ifrs-full:AdjustmentsForDepreciationAndAmortisationExpense",),
            (
                "ifrs-full:DepreciationAmortisationAndImpairmentLossReversalOfImpairmentLossRecognisedInProfitOrLoss",
            ),
            # Es. TotalEnergies: rettifica del rendiconto finanziario, svalutazioni incluse.
            (
                "ifrs-full:AdjustmentsForDepreciationAndAmortisationExpenseAndImpairmentLossReversalOfImpairmentLossRecognisedInProfitOrLoss",
            ),
            # Voce propria di TotalEnergies (conto economico), vedi EXTENSIONS.
            (
                "tot:DepreciationAmortisationAndImpairmentLossReversalOfImpairmentLossRecognisedInProfitOrLossTangibleAssetsAndMineralInterests",
            ),
        ),
    ),
    ItemDef(
        Item.INTEREST_EXPENSE,
        D,
        M,
        _one(
            "us-gaap:InterestExpense",
            "us-gaap:InterestExpenseNonoperating",
            "us-gaap:InterestExpenseDebt",
            "us-gaap:InterestAndDebtExpense",
            "ifrs-full:FinanceCosts",
            "ifrs-full:InterestExpense",
        ),
    ),
    ItemDef(
        Item.PRETAX_INCOME,
        D,
        M,
        _one(
            "us-gaap:IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest",
            "us-gaap:IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments",
            "ifrs-full:ProfitLossBeforeTax",
        ),
    ),
    ItemDef(
        Item.INCOME_TAX,
        D,
        M,
        _one("us-gaap:IncomeTaxExpenseBenefit", "ifrs-full:IncomeTaxExpenseContinuingOperations"),
    ),
    ItemDef(
        Item.NET_INCOME,
        D,
        M,
        # Se manca la quota della capogruppo si usa l'utile consolidato (PROFIT_TOTAL,
        # vedi statements._add_derived).
        _one("us-gaap:NetIncomeLoss", "ifrs-full:ProfitLossAttributableToOwnersOfParent"),
    ),
    ItemDef(Item.PROFIT_TOTAL, D, M, _one("us-gaap:ProfitLoss", "ifrs-full:ProfitLoss")),
    ItemDef(
        Item.EPS_DILUTED,
        D,
        PS,
        _one("us-gaap:EarningsPerShareDiluted", "ifrs-full:DilutedEarningsLossPerShare"),
    ),
    ItemDef(
        Item.SHARES_DILUTED,
        D,
        SH,
        _one(
            "us-gaap:WeightedAverageNumberOfDilutedSharesOutstanding",
            "ifrs-full:AdjustedWeightedAverageShares",
        ),
    ),
    ItemDef(
        Item.CASH,
        I_,
        M,
        _one(
            "us-gaap:CashAndCashEquivalentsAtCarryingValue",
            "ifrs-full:CashAndCashEquivalents",
            # Es. Procter & Gamble e Chevron: solo il totale con la cassa vincolata
            # (di solito una piccola parte; il debito netto risulta di poco piu' basso).
            "us-gaap:CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents",
        ),
    ),
    ItemDef(Item.CURRENT_ASSETS, I_, M, _one("us-gaap:AssetsCurrent", "ifrs-full:CurrentAssets")),
    ItemDef(Item.TOTAL_ASSETS, I_, M, _one("us-gaap:Assets", "ifrs-full:Assets")),
    ItemDef(
        Item.CURRENT_LIABILITIES,
        I_,
        M,
        _one("us-gaap:LiabilitiesCurrent", "ifrs-full:CurrentLiabilities"),
    ),
    ItemDef(Item.TOTAL_LIABILITIES, I_, M, _one("us-gaap:Liabilities", "ifrs-full:Liabilities")),
    ItemDef(
        Item.DEBT_CURRENT,
        I_,
        M,
        (
            ("us-gaap:DebtCurrent",),
            (
                "us-gaap:LongTermDebtCurrent",
                "us-gaap:ShortTermBorrowings",
                "us-gaap:CommercialPaper",
            ),
            ("ifrs-full:CurrentBorrowingsAndCurrentPortionOfNoncurrentBorrowings",),
            ("ifrs-full:CurrentPortionOfNoncurrentBorrowings", "ifrs-full:ShorttermBorrowings"),
            ("ifrs-full:CurrentPortionOfLongtermBorrowings", "ifrs-full:ShorttermBorrowings"),
        ),
    ),
    ItemDef(
        Item.DEBT_NONCURRENT,
        I_,
        M,
        _one(
            "us-gaap:LongTermDebtNoncurrent",
            "us-gaap:LongTermDebtAndCapitalLeaseObligations",
            "ifrs-full:NoncurrentPortionOfNoncurrentBorrowings",
            "ifrs-full:LongtermBorrowings",
        ),
    ),
    ItemDef(
        Item.LEASE_LIABILITIES,
        I_,
        M,
        (
            ("ifrs-full:LeaseLiabilities",),
            ("ifrs-full:CurrentLeaseLiabilities", "ifrs-full:NoncurrentLeaseLiabilities"),
            ("us-gaap:OperatingLeaseLiability", "us-gaap:FinanceLeaseLiability"),
        ),
    ),
    ItemDef(
        Item.EQUITY_PARENT,
        I_,
        M,
        _one("us-gaap:StockholdersEquity", "ifrs-full:EquityAttributableToOwnersOfParent"),
    ),
    ItemDef(
        Item.EQUITY_TOTAL,
        I_,
        M,
        _one(
            "us-gaap:StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest",
            "ifrs-full:Equity",
        ),
    ),
    ItemDef(
        Item.MINORITY_INTEREST,
        I_,
        M,
        _one("us-gaap:MinorityInterest", "ifrs-full:NoncontrollingInterests"),
    ),
    ItemDef(
        Item.SHARES_OUTSTANDING,
        I_,
        SH,
        _one("us-gaap:CommonStockSharesOutstanding", "ifrs-full:NumberOfSharesOutstanding"),
    ),
    ItemDef(
        Item.OPERATING_CASH_FLOW,
        D,
        M,
        _one(
            "us-gaap:NetCashProvidedByUsedInOperatingActivities",
            "ifrs-full:CashFlowsFromUsedInOperatingActivities",
        ),
    ),
    ItemDef(
        Item.CAPEX,
        D,
        M,
        _one(
            "us-gaap:PaymentsToAcquirePropertyPlantAndEquipment",
            # Es. Nvidia e Chevron: investimenti totali (impianti e, per Nvidia, beni immateriali).
            "us-gaap:PaymentsToAcquireProductiveAssets",
            "ifrs-full:PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities",
            "ifrs-full:PurchaseOfPropertyPlantAndEquipment",
            # Voce propria di TotalEnergies, vedi EXTENSIONS.
            "tot:PurchaseOfPropertyPlantAndEquipmentAndIntangibleAssets",
        ),
    ),
    ItemDef(
        Item.DIVIDENDS_PAID,
        D,
        M,
        _one(
            "us-gaap:PaymentsOfDividends",
            "us-gaap:PaymentsOfDividendsCommonStock",
            "ifrs-full:DividendsPaidClassifiedAsFinancingActivities",
        ),
    ),
    ItemDef(
        Item.BUYBACKS,
        D,
        M,
        _one(
            "us-gaap:PaymentsForRepurchaseOfCommonStock",
            "ifrs-full:PaymentsToAcquireOrRedeemEntitysShares",
        ),
    ),
    # Scadenze del debito (ADR 0071): solo US-GAAP, nota al bilancio.
    ItemDef(
        Item.DEBT_DUE_Y1,
        I_,
        M,
        _one("us-gaap:LongTermDebtMaturitiesRepaymentsOfPrincipalInNextTwelveMonths"),
    ),
    ItemDef(
        Item.DEBT_DUE_Y2,
        I_,
        M,
        _one("us-gaap:LongTermDebtMaturitiesRepaymentsOfPrincipalInYearTwo"),
    ),
    ItemDef(
        Item.DEBT_DUE_Y3,
        I_,
        M,
        _one("us-gaap:LongTermDebtMaturitiesRepaymentsOfPrincipalInYearThree"),
    ),
    ItemDef(
        Item.DEBT_DUE_Y4,
        I_,
        M,
        _one("us-gaap:LongTermDebtMaturitiesRepaymentsOfPrincipalInYearFour"),
    ),
    ItemDef(
        Item.DEBT_DUE_Y5,
        I_,
        M,
        _one("us-gaap:LongTermDebtMaturitiesRepaymentsOfPrincipalInYearFive"),
    ),
    ItemDef(
        Item.DEBT_DUE_LATER,
        I_,
        M,
        _one("us-gaap:LongTermDebtMaturitiesRepaymentsOfPrincipalAfterYearFive"),
    ),
    ItemDef(
        Item.ACQUISITIONS,
        D,
        M,
        _one(
            "us-gaap:PaymentsToAcquireBusinessesNetOfCashAcquired",
            "ifrs-full:CashFlowsUsedInObtainingControlOfSubsidiariesOrOtherBusinessesClassifiedAsInvestingActivities",
        ),
    ),
    ItemDef(
        Item.SHARE_BASED_COMP,
        D,
        M,
        _one(
            # rettifica non monetaria nel rendiconto finanziario: e' cio' che gonfia il FCF
            "us-gaap:ShareBasedCompensation",
            "us-gaap:AllocatedShareBasedCompensationExpense",
            "ifrs-full:AdjustmentsForSharebasedPayments",
        ),
    ),
)

BY_ITEM = {d.item: d for d in REPORTED}

# Voci proprie delle societa' (estensioni ESEF) usate nella mappa. Regole (ADR 0018):
# 1) si mappa un'estensione solo se la societa' non riporta il concetto standard per quella
#    voce: e' sempre l'ultimo candidato;
# 2) il nome e la posizione nel bilancio devono indicare la stessa grandezza economica, al
#    massimo piu' ampia, e la differenza va scritta qui;
# 3) la voce risultante porta la nota "voce propria della societa'" ed e' verificabile sul
#    deposito (concetto e riferimento restano nella LineValue).
EXTENSIONS: dict[str, str] = {
    "tot:PurchaseOfPropertyPlantAndEquipmentAndIntangibleAssets": (
        "investimenti in impianti e beni immateriali (TotalEnergies): include i beni "
        "immateriali, quindi un po' piu' ampio del capex dei concorrenti"
    ),
    "tot:DepreciationAmortisationAndImpairmentLossReversalOfImpairmentLossRecognisedInProfitOrLossTangibleAssetsAndMineralInterests": (  # noqa: E501
        "ammortamenti e svalutazioni di impianti e diritti minerari (TotalEnergies): "
        "include le svalutazioni"
    ),
}
STANDARD_PREFIXES = ("us-gaap:", "ifrs-full:", "dei:", "srt:")

# Voci che per natura non possono essere negative: un valore negativo e' un'anomalia.
NON_NEGATIVE = frozenset(
    {
        Item.COST_OF_REVENUE,
        Item.DEPRECIATION_AMORTIZATION,
        Item.CASH,
        Item.CURRENT_ASSETS,
        Item.TOTAL_ASSETS,
        Item.CURRENT_LIABILITIES,
        Item.TOTAL_LIABILITIES,
        Item.DEBT_CURRENT,
        Item.DEBT_NONCURRENT,
        Item.LEASE_LIABILITIES,
        Item.SHARES_DILUTED,
        Item.SHARES_OUTSTANDING,
        Item.CAPEX,
        Item.DIVIDENDS_PAID,
        Item.BUYBACKS,
    }
)

ALL_CONCEPTS = frozenset(c for d in REPORTED for cand in d.candidates for c in cand)
