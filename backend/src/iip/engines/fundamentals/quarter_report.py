"""Ultimo trimestre di una societa' contro lo stesso trimestre dell'anno prima (ADR 0129).

Solo numeri dichiarati nei depositi (gia' ricostruiti da ``build_quarters``): ricavi, margini,
utile, utile per azione, flusso di cassa operativo e libero. Ogni voce e' anche formattata in
testo, perche' il riassunto dell'AI possa citarla cosi' com'e' (ADR 0081).
"""

from __future__ import annotations

from datetime import date
from typing import Any

from iip.engines.fundamentals.concepts import Item
from iip.engines.fundamentals.quarterly import QuarterlyHistory, SubPeriod

MODEL_VERSION = "1.0"
SAME_QUARTER_TOLERANCE_DAYS = 20

FLOWS = {
    "ricavi": Item.REVENUE,
    "utile_operativo": Item.OPERATING_INCOME,
    "utile_netto": Item.NET_INCOME,
    "flusso_operativo": Item.OPERATING_CASH_FLOW,
}


def it_number(x: float, decimals: int = 1) -> str:
    s = f"{x:,.{decimals}f}"
    return s.replace(",", "_").replace(".", ",").replace("_", ".")


def money(x: float | None, ccy: str) -> str | None:
    if x is None:
        return None
    if abs(x) >= 1e9:
        return f"{it_number(x / 1e9, 2)} mld {ccy}"
    return f"{it_number(x / 1e6, 1)} mln {ccy}"


def pct(x: float | None) -> str | None:
    return None if x is None else f"{it_number(x * 100, 1)}%"


def _v(p: SubPeriod, item: Item) -> float | None:
    lv = p.values.get(item)
    return float(lv.value) if lv is not None else None


def _numbers(p: SubPeriod) -> dict[str, float | None]:
    out: dict[str, float | None] = {k: _v(p, i) for k, i in FLOWS.items()}
    out["eps_diluito"] = _v(p, Item.EPS_DILUTED)
    capex = _v(p, Item.CAPEX)
    ocf = out["flusso_operativo"]
    out["flusso_libero"] = ocf - abs(capex) if ocf is not None and capex is not None else None
    rev = out["ricavi"]
    for key, src in (("margine_operativo", "utile_operativo"), ("margine_netto", "utile_netto")):
        val = out[src]
        out[key] = val / rev if val is not None and rev else None
    return out


def _growth(now: float | None, before: float | None) -> float | None:
    if now is None or before is None or before <= 0:
        return None  # crescita su una base negativa o nulla non ha senso
    return now / before - 1


def prior_year(periods: tuple[SubPeriod, ...], last: SubPeriod) -> SubPeriod | None:
    target = date(last.end.year - 1, last.end.month, min(last.end.day, 28))
    best = None
    for p in periods:
        gap = abs((p.end - target).days)
        if p.type == last.type and gap <= SAME_QUARTER_TOLERANCE_DAYS + 3:
            if best is None or gap < abs((best.end - target).days):
                best = p
    return best


def report(q: QuarterlyHistory) -> dict[str, Any] | None:
    """Ultimo periodo infrannuale contro lo stesso dell'anno prima; None se non ce n'e'."""
    if not q.periods:
        return None
    last = q.periods[-1]
    prev = prior_year(q.periods, last)
    now = _numbers(last)
    before = _numbers(prev) if prev else {}
    ccy = last.currency
    rows: list[dict[str, Any]] = []
    for key in ("ricavi", "utile_operativo", "utile_netto", "flusso_operativo", "flusso_libero"):
        g = _growth(now[key], before.get(key))
        rows.append({
            "voce": key, "ora": money(now[key], ccy), "anno_prima": money(before.get(key), ccy),
            "variazione": pct(g), "_ora": now[key], "_variazione": g,
        })  # fmt: skip
    eps_g = _growth(now["eps_diluito"], before.get("eps_diluito"))
    eps_before = before.get("eps_diluito")
    rows.append({
        "voce": "eps_diluito",
        "ora": None if now["eps_diluito"] is None else f"{it_number(now['eps_diluito'], 2)} {ccy}",
        "anno_prima": None if eps_before is None else f"{it_number(eps_before, 2)} {ccy}",
        "variazione": pct(eps_g), "_ora": now["eps_diluito"], "_variazione": eps_g,
    })  # fmt: skip
    for key in ("margine_operativo", "margine_netto"):
        a, b = now[key], before.get(key)
        diff = None if a is None or b is None else (a - b) * 100
        rows.append({
            "voce": key, "ora": pct(a), "anno_prima": pct(b),
            "variazione": None if diff is None else f"{it_number(diff, 1)} punti",
            "_ora": a, "_variazione": diff,
        })  # fmt: skip
    sources = sorted({r for lv in last.values.values() for r in lv.source_refs})
    return {
        "periodo": {"dal": last.start.isoformat(), "al": last.end.isoformat(),
                    "tipo": last.type.value},
        "anno_prima": None if prev is None else {"dal": prev.start.isoformat(),
                                                 "al": prev.end.isoformat()},
        "valuta": ccy,
        "voci": rows,
        "depositi": sources[:5],
        "avvisi": list(last.warnings),
        "versione_modello": MODEL_VERSION,
    }  # fmt: skip


def ai_facts(instrument: str, rep: dict[str, Any]) -> dict[str, Any]:
    """Solo il testo gia' formattato: e' cio' che l'AI puo' citare."""
    return {
        "titolo": instrument,
        "periodo": rep["periodo"],
        "anno_prima": rep["anno_prima"],
        "voci": [
            {k: r[k] for k in ("voce", "ora", "anno_prima", "variazione")}
            for r in rep["voci"]
            if r["ora"] is not None
        ],
    }
