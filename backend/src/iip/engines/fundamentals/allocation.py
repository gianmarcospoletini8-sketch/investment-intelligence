"""Pagella dell'allocazione del capitale (ADR 0070).

Come la direzione ha usato la cassa generata negli ultimi esercizi e con che risultato:
investimenti, acquisizioni, dividendi, riacquisti, debito; rendimento del capitale
aggiunto, azioni in circolazione. Solo dati dei bilanci, voti con regole scritte.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from iip.engines.fundamentals.concepts import Item
from iip.engines.fundamentals.ratios import TAX_RATE_RANGE
from iip.engines.fundamentals.statements import AnnualStatement, FinancialHistory

MODEL_VERSION = "1.0"
MAX_YEARS = 10
MIN_YEARS = 3
POINTS = {"A": 4, "B": 3, "C": 2, "D": 1}

RULES = {
    "reinvestimento": "rendimento del capitale aggiunto: A da 15%, B da 10%, C da 5%, sotto D",
    "azioni": "azioni diluite per anno: A calo da 2%, B calo, C aumento fino a 1%, oltre D",
    "finanziamento": (
        "dividendi e riacquisti rispetto al flusso di cassa libero del periodo: A fino al 100%, "
        "B fino al 125%, C fino al 175%, oltre (o flusso negativo) D"
    ),
}


def _f(x: Decimal | None) -> float | None:
    return float(x) if x is not None else None


def _sum(years: list[AnnualStatement], item: Item) -> tuple[float, int]:
    vals = [y.get(item) for y in years]
    return float(sum(v for v in vals if v is not None)), sum(1 for v in vals if v is not None)


def _nopat(s: AnnualStatement) -> float | None:
    ebit, tax, pre = s.get(Item.OPERATING_INCOME), s.get(Item.INCOME_TAX), s.get(Item.PRETAX_INCOME)
    if ebit is None or tax is None or pre is None or pre <= 0:
        return None
    rate = tax / pre
    if not TAX_RATE_RANGE[0] <= rate <= TAX_RATE_RANGE[1]:
        return None
    return float(ebit * (1 - rate))


def _ic(s: AnnualStatement) -> float | None:
    eq = s.get(Item.EQUITY_TOTAL) or s.get(Item.EQUITY_PARENT)
    nd = s.get(Item.NET_DEBT)
    return float(eq + nd) if eq is not None and nd is not None else None


def grade(value: float | None, steps: tuple[float, float, float], higher_is_better: bool) -> str:
    if value is None:
        return "n.d."
    a, b, c = steps
    if higher_is_better:
        return "A" if value >= a else "B" if value >= b else "C" if value >= c else "D"
    return "A" if value <= a else "B" if value <= b else "C" if value <= c else "D"


def scorecard(history: FinancialHistory, max_years: int = MAX_YEARS) -> dict[str, Any]:
    years = list(history.years)[-max_years:]
    base: dict[str, Any] = {"model_version": MODEL_VERSION, "regole": RULES}
    if len(years) < MIN_YEARS:
        return base | {
            "voto": "n.d.",
            "motivo": f"servono almeno {MIN_YEARS} esercizi, disponibili {len(years)}",
        }
    first, last = years[0], years[-1]
    span = last.fiscal_year_end.year - first.fiscal_year_end.year
    flows = years[1:]  # i flussi dopo il primo stato patrimoniale
    ocf, n_ocf = _sum(flows, Item.OPERATING_CASH_FLOW)
    capex, _ = _sum(flows, Item.CAPEX)
    acq, n_acq = _sum(flows, Item.ACQUISITIONS)
    div, _ = _sum(flows, Item.DIVIDENDS_PAID)
    buy, _ = _sum(flows, Item.BUYBACKS)
    sbc, n_sbc = _sum(flows, Item.SHARE_BASED_COMP)
    fcf = ocf - capex
    debt0, debt1 = _f(first.get(Item.TOTAL_DEBT)), _f(last.get(Item.TOTAL_DEBT))
    cash0, cash1 = _f(first.get(Item.CASH)), _f(last.get(Item.CASH))
    uses = {
        "investimenti": capex,
        "acquisizioni": acq if n_acq else None,
        "dividendi": div,
        "riacquisti": buy,
    }
    used = sum(v for v in uses.values() if v)
    # Rendimento del capitale aggiunto: NOPAT in piu' / capitale investito in piu'.
    n0, n1, ic0, ic1 = _nopat(first), _nopat(last), _ic(first), _ic(last)
    incr = None
    incr_note = None
    if None in (n0, n1, ic0, ic1):
        incr_note = "manca utile operativo, aliquota o capitale investito al primo o ultimo anno"
    elif ic1 - ic0 <= 0:  # type: ignore[operator]
        incr_note = "capitale investito non aumentato: rendimento incrementale non significativo"
    else:
        incr = (n1 - n0) / (ic1 - ic0)  # type: ignore[operator]
    sh0, sh1 = _f(first.get(Item.SHARES_DILUTED)), _f(last.get(Item.SHARES_DILUTED))
    shares_cagr = (sh1 / sh0) ** (1 / span) - 1 if sh0 and sh1 and span > 0 else None
    payout = (div + buy) / fcf if fcf > 0 else None
    voti = {
        "reinvestimento": grade(incr, (0.15, 0.10, 0.05), True),
        "azioni": grade(shares_cagr, (-0.02, 0.0, 0.01), False),
        "finanziamento": "D"
        if fcf <= 0 and (div + buy) > 0
        else grade(payout, (1.0, 1.25, 1.75), False),
    }
    pts = [POINTS[v] for v in voti.values() if v in POINTS]
    overall = None
    if pts:
        avg = sum(pts) / len(pts)
        overall = "A" if avg >= 3.5 else "B" if avg >= 2.5 else "C" if avg >= 1.75 else "D"
    return base | {
        "voto": overall or "n.d.",
        "voti": voti,
        "dal": first.fiscal_year_end.isoformat(),
        "al": last.fiscal_year_end.isoformat(),
        "esercizi": len(flows),
        "valuta": history.currency,
        "flusso_operativo": ocf if n_ocf else None,
        "flusso_libero": fcf if n_ocf else None,
        "impieghi": uses,
        "quote": {k: (v / used if v and used > 0 else None) for k, v in uses.items()},
        "debito_variazione": (debt1 - debt0) if debt0 is not None and debt1 is not None else None,
        "cassa_variazione": (cash1 - cash0) if cash0 is not None and cash1 is not None else None,
        "stock_option": sbc if n_sbc else None,
        "rendimento_capitale_aggiunto": incr,
        "nota_rendimento": incr_note,
        "azioni_variazione_annua": shares_cagr,
        "distribuito_su_flusso_libero": payout,
    }
