"""Probabilita' di recessione dalla curva dei tassi (ADR 0077), modello pubblico della Fed di
New York (Estrella e Mishkin): probit sullo spread fra Treasury a 10 anni e titolo a 3 mesi,
medie mensili, recessione 12 mesi dopo.

P(recessione fra 12 mesi) = Phi(ALPHA + BETA x spread), spread in punti percentuali.
Parametri stimati dalla Fed di New York su gennaio 1959 - dicembre 2009. Il titolo a 3 mesi
(FRED DTB3, tasso di sconto) e' convertito in rendimento equivalente obbligazionario come fa
la Fed di New York.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from datetime import date
from statistics import mean
from typing import Any

MODEL_VERSION = "1.0"
ALPHA, BETA = -0.5333, -0.6330
BILL_DAYS = 91

Points = Sequence[tuple[date, float]]


def bond_equivalent(discount_pct: float, days: int = BILL_DAYS) -> float:
    """Da tasso di sconto (base 360) a rendimento equivalente obbligazionario, in %."""
    d = discount_pct / 100
    return 100 * 365 * d / (360 - days * d)


def probability(spread_pct: float) -> float:
    z = ALPHA + BETA * spread_pct
    return 0.5 * (1 + math.erf(z / math.sqrt(2)))


def _monthly(points: Points) -> dict[tuple[int, int], float]:
    groups: dict[tuple[int, int], list[float]] = {}
    for d, v in points:
        groups.setdefault((d.year, d.month), []).append(v)
    return {k: mean(v) for k, v in groups.items()}


def _plus_12(month: tuple[int, int]) -> str:
    return f"{month[0] + 1}-{month[1]:02d}"


def recession(ten_year: Points, bill_discount: Points, today: date) -> dict[str, Any]:
    """``ten_year`` (DGS10) e ``bill_discount`` (DTB3) in percentuale."""
    base: dict[str, Any] = {
        "model_version": MODEL_VERSION,
        "regole": (
            f"Probit della Fed di New York: P = Phi({ALPHA} {BETA:+} x spread), spread = media "
            "mensile del Treasury a 10 anni meno il titolo a 3 mesi (equivalente "
            "obbligazionario), recessione 12 mesi dopo."
        ),
    }
    ten = _monthly([(d, v) for d, v in ten_year if d <= today])
    bill = _monthly([(d, bond_equivalent(v)) for d, v in bill_discount if d <= today])
    months = sorted(set(ten) & set(bill))
    if not months:
        return base | {
            "stato": "non_valutabile",
            "motivo": "serie FRED DGS10 o DTB3 non ancora scaricate",
        }
    history: list[dict[str, Any]] = [
        {
            "mese": f"{y}-{m:02d}",
            "spread": ten[(y, m)] - bill[(y, m)],
            "probabilita": probability(ten[(y, m)] - bill[(y, m)]),
            "per_il_mese": _plus_12((y, m)),
        }
        for y, m in months
    ]
    last = months[-1]
    current = history[-1]
    partial = last == (today.year, today.month)
    complete = history[-2] if partial and len(history) > 1 else current
    probs = [float(h["probabilita"]) for h in history[-12:]]
    return base | {
        "stato": "ok",
        "mese_completo": complete,
        "mese_in_corso": current if partial else None,
        "massimo_12_mesi": max(probs),
        "curva_invertita": float(current["spread"]) < 0,
        "storico": history,
    }
