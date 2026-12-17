"""Stagionalita' (ADR 0124): effetti di calendario sui rendimenti mensili, con un test che
dice se l'effetto si distingue dal caso.

Funzioni pure sui livelli (rendimento totale) di fine mese:
- per ogni mese dell'anno: media, mediana, quota di anni positivi e test di Welch contro gli
  altri undici mesi; i 12 valori p sono corretti con Holm (si fanno 12 prove insieme: senza
  correzione, in media uno su venti "funziona" per caso);
- "sell in May": per ogni anno il rendimento maggio-ottobre contro novembre-aprile, test t
  appaiato sulla differenza.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from datetime import date
from statistics import mean, median
from typing import Any

from scipy import stats

ALPHA = 0.05
MIN_YEARS = 5
MONTHS = (
    "gennaio",
    "febbraio",
    "marzo",
    "aprile",
    "maggio",
    "giugno",
    "luglio",
    "agosto",
    "settembre",
    "ottobre",
    "novembre",
    "dicembre",
)


def month_ends(levels: Sequence[tuple[date, float]]) -> list[tuple[int, int, float]]:
    """Ultimo livello di ogni mese (anno, mese, livello), in ordine."""
    out: dict[tuple[int, int], float] = {}
    for d, v in sorted(levels):
        out[(d.year, d.month)] = v
    return [(y, m, v) for (y, m), v in sorted(out.items())]


def monthly_returns(levels: Sequence[tuple[date, float]]) -> list[tuple[int, int, float]]:
    """Rendimento di ogni mese completo: da fine mese precedente a fine mese. Il primo mese
    della serie (incompleto) e l'ultimo se non e' chiuso restano fuori a monte."""
    ends = month_ends(levels)
    out = []
    for (y0, m0, v0), (y, m, v) in zip(ends, ends[1:], strict=False):
        consecutive = (y * 12 + m) - (y0 * 12 + m0) == 1
        if consecutive and v0 > 0:
            out.append((y, m, v / v0 - 1))
    return out


def holm(pvalues: Sequence[float | None]) -> list[float | None]:
    """Correzione di Holm-Bonferroni (valori None restano None)."""
    idx = sorted((p, i) for i, p in enumerate(pvalues) if p is not None)
    k = len(idx)
    out: list[float | None] = [None] * len(pvalues)
    running = 0.0
    for rank, (p, i) in enumerate(idx):
        running = max(running, min(1.0, (k - rank) * p))
        out[i] = running
    return out


def _clean(x: float) -> float | None:
    return None if math.isnan(x) else float(x)


def by_month(rets: Sequence[tuple[int, int, float]]) -> list[dict[str, Any]]:
    rows = []
    raw_p: list[float | None] = []
    for m in range(1, 13):
        mine = [r for _, mm, r in rets if mm == m]
        others = [r for _, mm, r in rets if mm != m]
        p = None
        if len(mine) >= MIN_YEARS and len(others) >= MIN_YEARS:
            p = _clean(stats.ttest_ind(mine, others, equal_var=False).pvalue)
        raw_p.append(p)
        rows.append(
            {
                "mese": m,
                "nome": MONTHS[m - 1],
                "anni": len(mine),
                "media": mean(mine) if mine else None,
                "mediana": median(mine) if mine else None,
                "quota_positivi": sum(1 for r in mine if r > 0) / len(mine) if mine else None,
                "p": p,
            }
        )
    for row, adj in zip(rows, holm(raw_p), strict=True):
        row["p_corretto"] = adj
        row["significativo"] = adj is not None and adj < ALPHA
    return rows


def sell_in_may(rets: Sequence[tuple[int, int, float]]) -> dict[str, Any]:
    """Maggio-ottobre dell'anno Y contro novembre (Y-1)-aprile (Y), solo anni completi."""
    by = {(y, m): r for y, m, r in rets}
    pairs = []
    for y in sorted({y for y, _, _ in rets}):
        summer = [by.get((y, m)) for m in range(5, 11)]
        winter = [by.get((y - 1, m)) for m in (11, 12)] + [by.get((y, m)) for m in range(1, 5)]
        if None in summer or None in winter:
            continue
        s = math.prod(1 + r for r in summer if r is not None) - 1
        w = math.prod(1 + r for r in winter if r is not None) - 1
        pairs.append({"anno": y, "maggio_ottobre": s, "novembre_aprile": w})
    p = None
    if len(pairs) >= MIN_YEARS:
        diffs = [x["novembre_aprile"] - x["maggio_ottobre"] for x in pairs]
        if len(set(diffs)) > 1:
            p = _clean(stats.ttest_1samp(diffs, 0.0).pvalue)
    return {
        "anni": pairs,
        "media_maggio_ottobre": mean(x["maggio_ottobre"] for x in pairs) if pairs else None,
        "media_novembre_aprile": mean(x["novembre_aprile"] for x in pairs) if pairs else None,
        "p": p,
        "significativo": p is not None and p < ALPHA,
    }


def analyse(levels: Sequence[tuple[date, float]]) -> dict[str, Any]:
    rets = monthly_returns(levels)
    months = by_month(rets)
    may = sell_in_may(rets)
    years = len({y for y, _, _ in rets})
    sig = [r["nome"] for r in months if r["significativo"]]
    if years < MIN_YEARS:
        verdict = f"servono almeno {MIN_YEARS} anni di prezzi, disponibili {years}"
    elif sig:
        verdict = "mesi diversi dagli altri anche dopo la correzione per le 12 prove: " + ", ".join(
            sig
        )
    else:
        verdict = "nessun mese si distingue dal caso dopo la correzione per le 12 prove"
    return {
        "mesi_osservati": len(rets),
        "anni": years,
        "per_mese": months,
        "sell_in_may": may,
        "verdetto": verdict,
    }
