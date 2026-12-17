"""Qualita' dei bilanci (ADR 0123): Piotroski F-score, rapporto degli accantonamenti di Sloan
e Beneish M-score, anno per anno dai bilanci annuali.

Funzioni pure. Un indicatore senza le voci che servono resta None, con l'elenco di cosa
manca: niente valori sostituiti o stimati.

- Piotroski (2000): 9 segnali da 0/1 su redditivita', leva e liquidita', efficienza. Il
  ROA usa l'attivo di fine anno per tutti gli anni (scelta dichiarata). 8-9 = solido, 0-2 =
  debole. Con meno di 7 segnali calcolabili il punteggio e' "parziale".
- Sloan (1996): (utile netto - flusso di cassa operativo) / attivo medio. Oltre il 10%
  gli utili poggiano molto su accantonamenti e non su cassa.
- Beneish (1999, modello a 8 variabili): M = -4,84 + 0,92 DSRI + 0,528 GMI + 0,404 AQI +
  0,892 SGI + 0,115 DEPI - 0,172 SGAI + 4,679 TATA - 0,327 LVGI; sopra -1,78 il profilo
  somiglia a quello delle societa' che hanno manipolato i conti. E' un campanello, non una
  prova. Servono crediti commerciali, spese generali e immobilizzazioni materiali, lette a
  parte (``extras``) dai bilanci.
"""

from __future__ import annotations

from datetime import date
from typing import Any

from iip.engines.fundamentals.concepts import Item
from iip.engines.fundamentals.statements import AnnualStatement, FinancialHistory

MAX_YEARS = 10
PIOTROSKI_MIN_SIGNALS = 7
SLOAN_HIGH = 0.10
BENEISH_THRESHOLD = -1.78
BENEISH_COEF = {
    "intercetta": -4.84,
    "dsri": 0.92,
    "gmi": 0.528,
    "aqi": 0.404,
    "sgi": 0.892,
    "depi": 0.115,
    "sgai": -0.172,
    "tata": 4.679,
    "lvgi": -0.327,
}

Extras = dict[str, float]  # crediti, spese_generali, immobilizzazioni


def _v(s: AnnualStatement, item: Item) -> float | None:
    x = s.get(item)
    return float(x) if x is not None else None


def _div(a: float | None, b: float | None) -> float | None:
    if a is None or b is None or b == 0:
        return None
    return a / b


def _gross_margin(s: AnnualStatement) -> float | None:
    rev = _v(s, Item.REVENUE)
    gp = _v(s, Item.GROSS_PROFIT)
    if gp is None:
        cost = _v(s, Item.COST_OF_REVENUE)
        gp = rev - cost if rev is not None and cost is not None else None
    return _div(gp, rev)


def _shares(s: AnnualStatement) -> float | None:
    return _v(s, Item.SHARES_OUTSTANDING) or _v(s, Item.SHARES_DILUTED)


def _gt(a: float | None, b: float | None) -> bool | None:
    return None if a is None or b is None else a > b


def piotroski(cur: AnnualStatement, prev: AnnualStatement) -> dict[str, Any]:
    ni, cfo = _v(cur, Item.NET_INCOME), _v(cur, Item.OPERATING_CASH_FLOW)
    ta, ta0 = _v(cur, Item.TOTAL_ASSETS), _v(prev, Item.TOTAL_ASSETS)
    roa, roa0 = _div(ni, ta), _div(_v(prev, Item.NET_INCOME), ta0)
    lev, lev0 = _div(_v(cur, Item.DEBT_NONCURRENT), ta), _div(_v(prev, Item.DEBT_NONCURRENT), ta0)
    cr = _div(_v(cur, Item.CURRENT_ASSETS), _v(cur, Item.CURRENT_LIABILITIES))
    cr0 = _div(_v(prev, Item.CURRENT_ASSETS), _v(prev, Item.CURRENT_LIABILITIES))
    sh, sh0 = _shares(cur), _shares(prev)
    at, at0 = _div(_v(cur, Item.REVENUE), ta), _div(_v(prev, Item.REVENUE), ta0)
    signals = [
        ("roa_positivo", "Utile sull'attivo positivo", None if roa is None else roa > 0),
        ("cassa_positiva", "Flusso di cassa operativo positivo", None if cfo is None else cfo > 0),
        ("roa_in_crescita", "Utile sull'attivo in crescita", _gt(roa, roa0)),
        ("cassa_sopra_utile", "Cassa operativa sopra l'utile", _gt(cfo, ni)),
        ("leva_in_calo", "Debito a lungo termine / attivo in calo", _gt(lev0, lev)),
        ("liquidita_in_crescita", "Rapporto corrente in crescita", _gt(cr, cr0)),
        (
            "nessuna_nuova_azione",
            "Azioni in circolazione non aumentate",
            None if sh is None or sh0 is None else sh <= sh0 * 1.005,
        ),
        (
            "margine_in_crescita",
            "Margine lordo in crescita",
            _gt(_gross_margin(cur), _gross_margin(prev)),
        ),
        ("rotazione_in_crescita", "Ricavi / attivo in crescita", _gt(at, at0)),
    ]
    known = [ok for _, _, ok in signals if ok is not None]
    return {
        "punteggio": sum(1 for ok in known if ok),
        "calcolabili": len(known),
        "parziale": len(known) < PIOTROSKI_MIN_SIGNALS,
        "segnali": [{"chiave": k, "nome": n, "ok": ok} for k, n, ok in signals],
    }


def sloan(cur: AnnualStatement, prev: AnnualStatement | None) -> float | None:
    ni, cfo = _v(cur, Item.NET_INCOME), _v(cur, Item.OPERATING_CASH_FLOW)
    ta = _v(cur, Item.TOTAL_ASSETS)
    ta0 = _v(prev, Item.TOTAL_ASSETS) if prev else None
    avg = (ta + ta0) / 2 if ta is not None and ta0 is not None else ta
    return _div(ni - cfo, avg) if ni is not None and cfo is not None else None


def beneish(cur: AnnualStatement, prev: AnnualStatement, ex: Extras, ex0: Extras) -> dict[str, Any]:
    sales, sales0 = _v(cur, Item.REVENUE), _v(prev, Item.REVENUE)
    ta, ta0 = _v(cur, Item.TOTAL_ASSETS), _v(prev, Item.TOTAL_ASSETS)
    ca, ca0 = _v(cur, Item.CURRENT_ASSETS), _v(prev, Item.CURRENT_ASSETS)
    dep, dep0 = _v(cur, Item.DEPRECIATION_AMORTIZATION), _v(prev, Item.DEPRECIATION_AMORTIZATION)
    ppe, ppe0 = ex.get("immobilizzazioni"), ex0.get("immobilizzazioni")
    ar, ar0 = ex.get("crediti"), ex0.get("crediti")
    sga, sga0 = ex.get("spese_generali"), ex0.get("spese_generali")
    cl, cl0 = _v(cur, Item.CURRENT_LIABILITIES), _v(prev, Item.CURRENT_LIABILITIES)
    ltd, ltd0 = _v(cur, Item.DEBT_NONCURRENT), _v(prev, Item.DEBT_NONCURRENT)
    ni, cfo = _v(cur, Item.NET_INCOME), _v(cur, Item.OPERATING_CASH_FLOW)

    def aq(c: float | None, p: float | None, t: float | None) -> float | None:
        return None if c is None or p is None or not t else 1 - (c + p) / t

    def dr(d: float | None, p: float | None) -> float | None:
        return None if d is None or p is None or d + p == 0 else d / (d + p)

    def lv(c: float | None, d: float | None, t: float | None) -> float | None:
        return None if c is None or d is None or not t else (c + d) / t

    gm, gm0 = _gross_margin(cur), _gross_margin(prev)
    idx = {
        "dsri": _div(_div(ar, sales), _div(ar0, sales0)),
        "gmi": _div(gm0, gm),
        "aqi": _div(aq(ca, ppe, ta), aq(ca0, ppe0, ta0)),
        "sgi": _div(sales, sales0),
        "depi": _div(dr(dep0, ppe0), dr(dep, ppe)),
        "sgai": _div(_div(sga, sales), _div(sga0, sales0)),
        "lvgi": _div(lv(cl, ltd, ta), lv(cl0, ltd0, ta0)),
        "tata": _div(ni - cfo, ta) if ni is not None and cfo is not None else None,
    }
    missing = [k for k, v in idx.items() if v is None]
    if missing:
        return {"m_score": None, "indici": idx, "mancano": missing, "sopra_soglia": None}
    m = BENEISH_COEF["intercetta"] + sum(BENEISH_COEF[k] * (v or 0.0) for k, v in idx.items())
    return {"m_score": m, "indici": idx, "mancano": [], "sopra_soglia": m > BENEISH_THRESHOLD}


def _consecutive(prev: AnnualStatement, cur: AnnualStatement) -> bool:
    return 300 <= (cur.fiscal_year_end - prev.fiscal_year_end).days <= 430


def overview(
    history: FinancialHistory, extras: dict[date, Extras], max_years: int = MAX_YEARS
) -> dict[str, Any]:
    years = list(history.years)
    rows = []
    for prev, cur in zip(years, years[1:], strict=False):
        if not _consecutive(prev, cur):
            continue
        rows.append(
            {
                "esercizio": cur.fiscal_year_end.isoformat(),
                "piotroski": piotroski(cur, prev),
                "sloan": sloan(cur, prev),
                "beneish": beneish(
                    cur,
                    prev,
                    extras.get(cur.fiscal_year_end, {}),
                    extras.get(prev.fiscal_year_end, {}),
                ),
            }
        )
    rows = rows[-max_years:]
    last = rows[-1] if rows else None
    return {
        "anni": rows,
        "ultimo": last,
        "valuta": history.currency,
        "soglie": {
            "piotroski_solido": 8,
            "piotroski_debole": 2,
            "sloan_alto": SLOAN_HIGH,
            "beneish": BENEISH_THRESHOLD,
        },
    }
