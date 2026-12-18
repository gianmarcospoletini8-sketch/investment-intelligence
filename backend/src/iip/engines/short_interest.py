"""Lettura delle posizioni corte (ADR 0134): livello, variazione e giorni per ricoprire."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from typing import Any

MODEL_VERSION = "1.0"
HIGH_FLOAT = 0.10  # oltre il 10% del flottante: scommessa ribassista importante
LOW_FLOAT = 0.03
HIGH_DAYS = 5.0  # piu' di 5 giorni di scambi per ricoprire: rischio di "short squeeze"


def level(pct_float: float | None, days: float | None) -> str:
    if pct_float is None:
        return "non disponibile"
    if pct_float >= HIGH_FLOAT or (days is not None and days >= HIGH_DAYS):
        return "alto"
    if pct_float <= LOW_FLOAT:
        return "basso"
    return "medio"


def summarize(history: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """``history``: rilevazioni {data, shares, pct_float, days} dalla piu' vecchia."""
    if not history:
        return {"livello": "non disponibile", "ultima": None, "variazione": None}
    last = history[-1]
    prev = history[-2] if len(history) > 1 else None
    change = None
    if prev and prev.get("shares"):
        change = last["shares"] / prev["shares"] - 1
    elif last.get("shares_prior"):
        change = last["shares"] / last["shares_prior"] - 1
    return {
        "livello": level(last.get("pct_float"), last.get("days")),
        "ultima": last,
        "variazione": change,
        "rilevazioni": len(history),
    }


def stale(last_day: date | None, today: date, max_days: int = 45) -> bool:
    return last_day is None or (today - last_day).days > max_days
