"""Diario delle decisioni: revisioni a 3, 6 e 12 mesi (ADR 0028). Motore puro.

Ogni decisione (compro, non compro, vendo, aspetto) viene rivista a 3, 6 e 12 mesi
confrontando il rendimento in euro del titolo dal giorno della decisione con quello del
benchmark (60% SPY + 40% EXSA) nello stesso periodo:

- compro: a favore se il titolo ha fatto meglio del benchmark;
- non compro, aspetto, vendo: a favore se il titolo ha fatto peggio;
- differenza entro 2 punti: neutra (il caso conta piu' della decisione).

Il giudizio e' sul risultato, non sulla qualita' della decisione: una buona decisione puo'
andare male per sfortuna. Per questo la revisione chiede anche la tua nota.
"""

from __future__ import annotations

import calendar
from datetime import date
from enum import StrEnum

from pydantic import BaseModel, ConfigDict

HORIZONS = (3, 6, 12)
NEUTRAL_BAND = 0.02


class Action(StrEnum):
    BUY = "compro"
    NO_BUY = "non_compro"
    SELL = "vendo"
    WAIT = "aspetto"


ACTION_LABELS = {
    Action.BUY: "Compro",
    Action.NO_BUY: "Non compro",
    Action.SELL: "Vendo",
    Action.WAIT: "Aspetto",
}


def add_months(d: date, months: int) -> date:
    y, m = divmod(d.month - 1 + months, 12)
    year, month = d.year + y, m + 1
    return date(year, month, min(d.day, calendar.monthrange(year, month)[1]))


class Review(BaseModel):
    model_config = ConfigDict(frozen=True)

    months: int
    due: date
    reached: bool
    stock_return: float | None = None
    benchmark_return: float | None = None
    excess: float | None = None
    outcome: str | None = None  # a_favore / contro / neutra / n.d.
    outcome_label: str | None = None


OUTCOME_LABELS = {
    "a_favore": "Finora a favore della decisione",
    "contro": "Finora contro la decisione",
    "neutra": "Differenza trascurabile",
    "n.d.": "Prezzi non disponibili",
}


def outcome(action: Action, excess: float | None) -> str:
    if excess is None:
        return "n.d."
    if abs(excess) <= NEUTRAL_BAND:
        return "neutra"
    good = excess > 0 if action is Action.BUY else excess < 0
    return "a_favore" if good else "contro"


def review(
    action: Action,
    decided: date,
    months: int,
    today: date,
    stock_return: float | None,
    benchmark_return: float | None,
) -> Review:
    """Revisione a ``months`` mesi; i rendimenti vanno dal giorno della decisione alla
    scadenza (o a oggi, se non ancora raggiunta: in quel caso e' solo provvisoria)."""
    due = add_months(decided, months)
    excess = (
        stock_return - benchmark_return
        if stock_return is not None and benchmark_return is not None
        else None
    )
    o = outcome(action, excess)
    return Review(
        months=months,
        due=due,
        reached=today >= due,
        stock_return=stock_return,
        benchmark_return=benchmark_return,
        excess=excess,
        outcome=o,
        outcome_label=OUTCOME_LABELS[o],
    )
