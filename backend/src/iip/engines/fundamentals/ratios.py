"""Indici di bilancio con formula, voci usate e motivo quando non calcolabili.

Un indice non calcolabile resta vuoto con il motivo: non si sostituisce un dato mancante
con zero o con una stima. Gli indici con denominatore non significativo (es. ROE con
patrimonio netto negativo) sono vuoti per scelta, non per errore.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
from decimal import Decimal

from pydantic import BaseModel, ConfigDict

from iip.engines.fundamentals.concepts import Item
from iip.engines.fundamentals.statements import AnnualStatement, FinancialHistory

PLACES = Decimal("0.000001")
# Aliquota effettiva fuori da questo intervallo (es. per crediti d'imposta una tantum)
# non e' usata per il NOPAT: il ROIC resta vuoto con il motivo.
# Fino al 75%: nel petrolio e gas (es. ENI) le imposte sull'estrazione portano l'aliquota
# effettiva oltre il 50% senza che sia un errore; oltre, il dato e' quasi sempre anomalo.
TAX_RATE_RANGE = (Decimal(0), Decimal("0.75"))


class Ratio(BaseModel):
    model_config = ConfigDict(frozen=True)

    name: str
    fiscal_year_end: date
    value: Decimal | None
    formula: str
    inputs: tuple[Item, ...]
    reason: str | None = None  # perche' e' vuoto


class _Calc:
    def __init__(self, cur: AnnualStatement, prev: AnnualStatement | None) -> None:
        self.cur, self.prev = cur, prev
        self.out: list[Ratio] = []

    def add(
        self,
        name: str,
        formula: str,
        inputs: tuple[Item, ...],
        fn: Callable[[], Decimal | str],
    ) -> None:
        missing = [i.value for i in inputs if self.cur.get(i) is None]
        if missing:
            self.out.append(self._empty(name, formula, inputs, "mancano: " + ", ".join(missing)))
            return
        res = fn()
        if isinstance(res, str):
            self.out.append(self._empty(name, formula, inputs, res))
        else:
            self.out.append(
                Ratio(
                    name=name,
                    fiscal_year_end=self.cur.fiscal_year_end,
                    value=res.quantize(PLACES),
                    formula=formula,
                    inputs=inputs,
                )
            )

    def _empty(self, name: str, formula: str, inputs: tuple[Item, ...], why: str) -> Ratio:
        return Ratio(
            name=name,
            fiscal_year_end=self.cur.fiscal_year_end,
            value=None,
            formula=formula,
            inputs=inputs,
            reason=why,
        )

    def v(self, item: Item) -> Decimal:
        x = self.cur.get(item)
        assert x is not None  # controllato in add()
        return x

    def avg(self, item: Item) -> Decimal | str:
        """Media tra inizio e fine esercizio; senza l'anno precedente non si calcola."""
        if self.prev is None or self.prev.get(item) is None:
            return f"manca {item.value} dell'esercizio precedente per la media"
        p = self.prev.get(item)
        assert p is not None
        return (p + self.v(item)) / 2


def _div(num: Decimal, den: Decimal | str, positive: bool = False) -> Decimal | str:
    if isinstance(den, str):
        return den
    if den == 0:
        return "denominatore zero"
    if positive and den < 0:
        return "denominatore negativo: indice non significativo"
    return num / den


def _tax_rate(c: _Calc) -> Decimal | str:
    tax, pretax = c.v(Item.INCOME_TAX), c.v(Item.PRETAX_INCOME)
    if pretax <= 0:
        return "utile ante imposte non positivo: aliquota non significativa"
    rate = tax / pretax
    lo, hi = TAX_RATE_RANGE
    if not lo <= rate <= hi:
        return f"aliquota effettiva {rate:.1%} fuori dall'intervallo {lo:.0%}-{hi:.0%}"
    return rate


def _growth(c: _Calc, item: Item) -> Decimal | str:
    if c.prev is None or c.prev.get(item) is None:
        return f"manca {item.value} dell'esercizio precedente"
    p = c.prev.get(item)
    assert p is not None
    if p <= 0:
        return "valore precedente non positivo: crescita non significativa"
    return c.v(item) / p - 1


def _invested_capital(s: AnnualStatement) -> Decimal | None:
    eq = s.get(Item.EQUITY_TOTAL) or s.get(Item.EQUITY_PARENT)
    nd = s.get(Item.NET_DEBT)
    return eq + nd if eq is not None and nd is not None else None


def _roic(c: _Calc) -> Decimal | str:
    rate = _tax_rate(c)
    if isinstance(rate, str):
        return rate
    nopat = c.v(Item.OPERATING_INCOME) * (1 - rate)
    cur_ic = _invested_capital(c.cur)
    prev_ic = _invested_capital(c.prev) if c.prev else None
    if cur_ic is None:
        return "manca il patrimonio netto per il capitale investito"
    if prev_ic is None:
        return "manca il capitale investito dell'esercizio precedente per la media"
    return _div(nopat, (cur_ic + prev_ic) / 2, positive=True)


def year_ratios(cur: AnnualStatement, prev: AnnualStatement | None) -> list[Ratio]:
    c = _Calc(cur, prev)
    R, OI, NI = Item.REVENUE, Item.OPERATING_INCOME, Item.NET_INCOME
    c.add(
        "gross_margin",
        "gross_profit / revenue",
        (Item.GROSS_PROFIT, R),
        lambda: _div(c.v(Item.GROSS_PROFIT), c.v(R), positive=True),
    )
    c.add(
        "operating_margin",
        "operating_income / revenue",
        (OI, R),
        lambda: _div(c.v(OI), c.v(R), positive=True),
    )
    c.add(
        "ebitda_margin",
        "ebitda / revenue",
        (Item.EBITDA, R),
        lambda: _div(c.v(Item.EBITDA), c.v(R), positive=True),
    )
    c.add(
        "net_margin", "net_income / revenue", (NI, R), lambda: _div(c.v(NI), c.v(R), positive=True)
    )
    c.add(
        "fcf_margin",
        "free_cash_flow / revenue",
        (Item.FREE_CASH_FLOW, R),
        lambda: _div(c.v(Item.FREE_CASH_FLOW), c.v(R), positive=True),
    )
    c.add(
        "fcf_after_sbc_margin",
        "(free_cash_flow - share_based_compensation) / revenue",
        (Item.FCF_AFTER_SBC, R),
        lambda: _div(c.v(Item.FCF_AFTER_SBC), c.v(R), positive=True),
    )
    c.add(
        "sbc_to_revenue",
        "share_based_compensation / revenue",
        (Item.SHARE_BASED_COMP, R),
        lambda: _div(c.v(Item.SHARE_BASED_COMP), c.v(R), positive=True),
    )
    c.add(
        "roe",
        "net_income / media(equity_parent)",
        (NI, Item.EQUITY_PARENT),
        lambda: _div(c.v(NI), c.avg(Item.EQUITY_PARENT), positive=True),
    )
    c.add(
        "roa",
        "net_income / media(total_assets)",
        (NI, Item.TOTAL_ASSETS),
        lambda: _div(c.v(NI), c.avg(Item.TOTAL_ASSETS), positive=True),
    )
    c.add(
        "effective_tax_rate",
        "income_tax / pretax_income",
        (Item.INCOME_TAX, Item.PRETAX_INCOME),
        lambda: _tax_rate(c),
    )
    c.add(
        "roic",
        "operating_income * (1 - aliquota effettiva) / media(patrimonio + debito netto)",
        (OI, Item.INCOME_TAX, Item.PRETAX_INCOME, Item.NET_DEBT),
        lambda: _roic(c),
    )
    c.add(
        "current_ratio",
        "current_assets / current_liabilities",
        (Item.CURRENT_ASSETS, Item.CURRENT_LIABILITIES),
        lambda: _div(c.v(Item.CURRENT_ASSETS), c.v(Item.CURRENT_LIABILITIES), positive=True),
    )
    c.add(
        "debt_to_equity",
        "total_debt / equity_parent",
        (Item.TOTAL_DEBT, Item.EQUITY_PARENT),
        lambda: _div(c.v(Item.TOTAL_DEBT), c.v(Item.EQUITY_PARENT), positive=True),
    )
    c.add(
        "net_debt_to_ebitda",
        "net_debt / ebitda",
        (Item.NET_DEBT, Item.EBITDA),
        lambda: _div(c.v(Item.NET_DEBT), c.v(Item.EBITDA), positive=True),
    )
    c.add(
        "interest_coverage",
        "operating_income / interest_expense",
        (OI, Item.INTEREST_EXPENSE),
        lambda: _div(c.v(OI), c.v(Item.INTEREST_EXPENSE), positive=True),
    )
    c.add(
        "payout_ratio",
        "dividends_paid / net_income",
        (Item.DIVIDENDS_PAID, NI),
        lambda: _div(c.v(Item.DIVIDENDS_PAID), c.v(NI), positive=True),
    )
    c.add("revenue_growth", "revenue / revenue precedente - 1", (R,), lambda: _growth(c, R))
    c.add(
        "eps_growth",
        "eps_diluted / eps_diluted precedente - 1",
        (Item.EPS_DILUTED,),
        lambda: _growth(c, Item.EPS_DILUTED),
    )
    return c.out


def _consecutive(prev: AnnualStatement, cur: AnnualStatement) -> bool:
    """Due esercizi sono consecutivi se distano circa un anno (esercizi di 52/53 settimane)."""
    return 350 <= (cur.fiscal_year_end - prev.fiscal_year_end).days <= 380


def compute_ratios(history: FinancialHistory) -> list[Ratio]:
    out: list[Ratio] = []
    prev: AnnualStatement | None = None
    for cur in history.years:
        out.extend(year_ratios(cur, prev if prev and _consecutive(prev, cur) else None))
        prev = cur
    return out


def cagr(first: Decimal, last: Decimal, years: float) -> Decimal | None:
    """Tasso di crescita annuo composto; None se non significativo (valori non positivi)."""
    if first <= 0 or last <= 0 or years <= 0:
        return None
    return Decimal(str((float(last) / float(first)) ** (1 / years) - 1)).quantize(PLACES)
