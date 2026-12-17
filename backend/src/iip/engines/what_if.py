"""'E se avessi...' (ADR 0122): quanto varrebbe oggi una somma investita in passato, al netto
di commissioni, imposta di bollo e imposte italiane, confrontata con un riferimento.

Funzione pura sui rendimenti giornalieri in euro. Regole (dichiarate, non stime nascoste):
- acquisto alla chiusura della prima seduta dalla data scelta, con la commissione indicata;
- dividendi reinvestiti al netto del 26% (rendimento di prezzo + quota dividendo x 0,74);
- imposta di bollo 0,2% l'anno sul valore, giorno per giorno, pagata a parte (non riduce il
  valore investito ma si sottrae dal risultato);
- vendita oggi con la stessa commissione; 26% sulla plusvalenza (prezzo di vendita meno
  costo, commissioni comprese); una minusvalenza non paga imposte (resta compensabile).
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from datetime import date
from typing import Any

TAX = 0.26
STAMP_DUTY = 0.002


def net_daily(
    price: Sequence[tuple[date, float]], total: Sequence[tuple[date, float]], tax: float = TAX
) -> list[tuple[date, float]]:
    """Rendimento giornaliero con i dividendi tassati: r_prezzo + (r_totale - r_prezzo)(1 - t).
    Solo i giorni presenti in entrambe le serie."""
    p = dict(price)
    out = []
    for d, rt in total:
        rp = p.get(d)
        if rp is None:
            continue
        div = rt - rp
        out.append((d, rp + (div * (1 - tax) if div > 0 else div)))
    return out


def simulate(
    returns: Sequence[tuple[date, float]],
    start: date,
    amount: float,
    commission: float = 0.0,
    tax: float = TAX,
    stamp: float = STAMP_DUTY,
) -> dict[str, Any] | None:
    """Percorso dell'investimento dal primo giorno con rendimento dopo ``start``; None se
    non ci sono dati dopo quella data."""
    rets = sorted((d, r) for d, r in returns if d > start)
    if not rets or amount <= commission:
        return None
    value = amount - commission
    peak, max_dd, stamp_paid = value, 0.0, 0.0
    prev = start
    path = [(start, value)]
    for d, r in rets:
        stamp_paid += value * stamp * (d - prev).days / 365
        value *= 1 + r
        peak = max(peak, value)
        max_dd = min(max_dd, value / peak - 1)
        prev = d
        path.append((d, value))
    end = rets[-1][0]
    proceeds = value - commission
    gain = proceeds - amount
    tax_due = tax * gain if gain > 0 else 0.0
    net = proceeds - tax_due - stamp_paid
    years = max((end - start).days / 365.25, 1 / 365.25)
    net_annual = (net / amount) ** (1 / years) - 1 if net > 0 else -1.0
    gross_annual = (value / (amount - commission)) ** (1 / years) - 1 if value > 0 else -1.0
    return {
        "dal": rets[0][0].isoformat(),
        "al": end.isoformat(),
        "anni": round(years, 2),
        "investito": amount,
        "valore_lordo": value,
        "commissioni": 2 * commission,
        "bollo": stamp_paid,
        "plusvalenza": gain,
        "imposte": tax_due,
        "netto": net,
        "guadagno_netto": net - amount,
        "rendimento_annuo_lordo": gross_annual,
        "rendimento_annuo_netto": net_annual,
        "perdita_massima": max_dd,
        "minusvalenza_compensabile": -gain if gain < 0 else 0.0,
        "percorso": _thin(path),
    }


def _thin(path: list[tuple[date, float]], max_points: int = 260) -> list[dict[str, Any]]:
    step = max(1, math.ceil(len(path) / max_points))
    kept = path[::step]
    if kept[-1] != path[-1]:
        kept.append(path[-1])
    return [{"data": d.isoformat(), "valore": round(v, 2)} for d, v in kept]
