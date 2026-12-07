"""Dal bilancio normalizzato agli input del DCF, con origine dichiarata.

Fornisce anche valori storici di riferimento (margine, aliquota, ricavi su capitale) per
costruire gli scenari: sono dati 'derived' dal bilancio, non previsioni.
"""

from __future__ import annotations

from collections.abc import Sequence
from statistics import median

from pydantic import BaseModel, ConfigDict

from iip.engines.fundamentals.concepts import Item
from iip.engines.fundamentals.statements import AnnualStatement, FinancialHistory, LineValue
from iip.engines.valuation.dcf import DcfBase
from iip.engines.valuation.inputs import Input


def _input(lv: LineValue, fy: str) -> Input:
    refs = ", ".join(lv.source_refs)
    return Input(
        value=float(lv.value),
        nature=lv.nature,
        source=f"bilancio {fy} ({refs})",
        note=f"{lv.item.value} da {', '.join(lv.concepts)}" + (f"; {lv.note}" if lv.note else ""),
    )


def base_from_statement(
    stmt: AnnualStatement,
    shares: Input | None = None,
    include_leases: bool = False,
) -> DcfBase:
    """Ricavi, debito netto, minoranze e azioni diluite dall'ultimo bilancio.

    ``shares`` permette di usare un numero di azioni piu' recente del bilancio.
    Con ``include_leases`` i debiti per leasing si sottraggono come altri debiti.
    """
    fy = f"FY{stmt.fiscal_year_end.isoformat()}"
    missing = [i.value for i in (Item.REVENUE, Item.NET_DEBT) if i not in stmt.values]
    shares_lv = stmt.values.get(Item.SHARES_DILUTED) or stmt.values.get(Item.SHARES_OUTSTANDING)
    if shares is None and shares_lv is None:
        missing.append("azioni")
    if missing:
        raise ValueError(f"bilancio {fy} incompleto per il DCF, mancano: {', '.join(missing)}")
    v = stmt.values
    lease = v.get(Item.LEASE_LIABILITIES) if include_leases else None
    if include_leases and lease is None:
        raise ValueError("leasing richiesti ma assenti nel bilancio")
    mino = v.get(Item.MINORITY_INTEREST)
    if shares is None:
        assert shares_lv is not None
        shares = _input(shares_lv, fy)
    return DcfBase(
        currency=stmt.currency,
        revenue=_input(v[Item.REVENUE], fy),
        net_debt=_input(v[Item.NET_DEBT], fy),
        shares=shares,
        minority_interest=_input(mino, fy) if mino else None,
        other_claims=_input(lease, fy) if lease else None,
    )


class ReferenceMetrics(BaseModel):
    """Mediane storiche per ancorare le ipotesi. None se non calcolabili."""

    model_config = ConfigDict(frozen=True)

    years_used: int
    ebit_margin: float | None
    tax_rate: float | None
    sales_to_capital: float | None
    revenue_cagr: float | None
    # Rendimento sul capitale investito: NOPAT / media(patrimonio + debito netto).
    roic: float | None = None
    # Ultimo esercizio: per dare piu' peso agli anni recenti (ADR 0012, aggiornamento).
    latest_ebit_margin: float | None = None
    latest_revenue_growth: float | None = None


def _med(xs: list[float]) -> float | None:
    return median(xs) if xs else None


def reference_metrics(history: FinancialHistory, last_n: int = 5) -> ReferenceMetrics:
    years = history.years[-last_n:]
    margins, taxes, s2c, roics = [], [], [], []
    prev_ic: float | None = None
    for s in years:
        rev, oi = s.get(Item.REVENUE), s.get(Item.OPERATING_INCOME)
        if rev and rev > 0 and oi is not None:
            margins.append(float(oi / rev))
        tax, pre = s.get(Item.INCOME_TAX), s.get(Item.PRETAX_INCOME)
        if tax is not None and pre and pre > 0 and 0 <= tax / pre <= 0.5:
            taxes.append(float(tax / pre))
        eq = s.get(Item.EQUITY_TOTAL) or s.get(Item.EQUITY_PARENT)
        nd = s.get(Item.NET_DEBT)
        ic = float(eq + nd) if eq is not None and nd is not None else None
        if rev and ic is not None and ic > 0:
            s2c.append(float(rev) / ic)
        rate = float(tax / pre) if tax is not None and pre and pre > 0 else None
        if (
            oi is not None
            and rate is not None
            and 0 <= rate <= 0.5
            and ic is not None
            and prev_ic is not None
            and ic + prev_ic > 0
        ):
            roics.append(float(oi) * (1 - rate) / ((ic + prev_ic) / 2))
        prev_ic = ic
    cagr = None
    revs = [(s.fiscal_year_end, s.get(Item.REVENUE)) for s in years]
    revs = [(d, r) for d, r in revs if r is not None and r > 0]
    if len(revs) >= 2:
        (d0, r0), (d1, r1) = revs[0], revs[-1]
        span = (d1 - d0).days / 365.25
        if span > 0 and r0 is not None and r1 is not None:
            cagr = (float(r1) / float(r0)) ** (1 / span) - 1
    return ReferenceMetrics(
        years_used=len(years),
        ebit_margin=_med(margins),
        tax_rate=_med(taxes),
        sales_to_capital=_med(s2c),
        revenue_cagr=cagr,
        roic=_med(roics),
        latest_ebit_margin=_latest_margin(years[-1]) if years else None,
        latest_revenue_growth=_latest_growth(years),
    )


def _latest_margin(s: AnnualStatement) -> float | None:
    rev, oi = s.get(Item.REVENUE), s.get(Item.OPERATING_INCOME)
    return float(oi / rev) if rev and rev > 0 and oi is not None else None


def _latest_growth(years: Sequence[AnnualStatement]) -> float | None:
    """Crescita dei ricavi dell'ultimo esercizio, solo se il precedente e' di un anno prima."""
    if len(years) < 2:
        return None
    prev, last = years[-2], years[-1]
    r0, r1 = prev.get(Item.REVENUE), last.get(Item.REVENUE)
    gap = (last.fiscal_year_end - prev.fiscal_year_end).days
    if not r0 or r0 <= 0 or r1 is None or not 330 <= gap <= 400:
        return None
    return float(r1 / r0) - 1
