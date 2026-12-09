"""Misure di rischio di un singolo titolo per la scheda decisionale (ADR 0025)."""

from __future__ import annotations

import math
from collections.abc import Sequence
from datetime import date

import numpy as np
from pydantic import BaseModel, ConfigDict

TRADING_DAYS = 252
MIN_DAYS_VOL = 120


class RiskMetrics(BaseModel):
    model_config = ConfigDict(frozen=True)

    volatility_1y: float | None  # annualizzata, ultimo anno di rendimenti giornalieri
    max_drawdown: float | None  # negativo, sull'intera storia disponibile
    worst_12m: float | None  # rendimento peggiore su 12 mesi (252 sedute) nella storia
    history_start: date | None


def risk_metrics(levels: Sequence[tuple[date, float]]) -> RiskMetrics:
    """``levels``: livelli rettificati (rendimento totale) in ordine di data."""
    if len(levels) < 2:
        return RiskMetrics(volatility_1y=None, max_drawdown=None, worst_12m=None,
                           history_start=levels[0][0] if levels else None)  # fmt: skip
    lv = np.array([x for _, x in levels], dtype=float)
    rets = lv[1:] / lv[:-1] - 1
    last = rets[-TRADING_DAYS:]
    vol = (
        float(np.std(last, ddof=1) * math.sqrt(TRADING_DAYS)) if len(last) >= MIN_DAYS_VOL else None
    )
    peaks = np.maximum.accumulate(lv)
    mdd = float(np.min(lv / peaks - 1))
    worst = (
        float(np.min(lv[TRADING_DAYS:] / lv[:-TRADING_DAYS] - 1))
        if len(lv) > TRADING_DAYS
        else None
    )
    return RiskMetrics(
        volatility_1y=vol, max_drawdown=mdd, worst_12m=worst, history_start=levels[0][0]
    )
