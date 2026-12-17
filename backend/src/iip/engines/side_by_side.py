"""Confronto affiancato (ADR 0095): da 2 a 4 titoli o ETF sugli stessi indicatori di prezzo.

Funzioni pure sui livelli giornalieri con dividendi (giorno -> livello), ognuno nella sua
valuta: rendimenti a 1, 3 e 5 anni (annui), volatilita' dell'ultimo anno, perdita massima
e correlazioni dei rendimenti giornalieri dell'ultimo anno.
"""

from __future__ import annotations

import math
from datetime import date, timedelta

import numpy as np

YEAR_DAYS = 252
TOLERANCE = timedelta(days=10)  # la storia deve iniziare entro 10 giorni dalla data cercata


def _level_at(days: list[date], levels: dict[date, float], when: date) -> float | None:
    before = [d for d in days if d <= when]
    if not before or when - before[-1] > TOLERANCE or days[0] > when:
        return None
    return levels[before[-1]]


def annual_return(levels: dict[date, float], years: int) -> float | None:
    days = sorted(levels)
    if len(days) < 2:
        return None
    end = days[-1]
    start = _level_at(days, levels, end - timedelta(days=round(365.25 * years)))
    if not start:
        return None
    total = levels[end] / start
    return total ** (1 / years) - 1 if total > 0 else None


def _daily(levels: dict[date, float]) -> dict[date, float]:
    days = sorted(levels)
    return {b: levels[b] / levels[a] - 1 for a, b in zip(days, days[1:], strict=False) if levels[a]}


def volatility(levels: dict[date, float]) -> float | None:
    rets = list(_daily(levels).values())[-YEAR_DAYS:]
    if len(rets) < YEAR_DAYS // 2:
        return None
    return float(np.std(rets, ddof=1) * math.sqrt(YEAR_DAYS))


def max_drawdown(levels: dict[date, float], years: int = 5) -> float | None:
    days = sorted(levels)
    if len(days) < 2:
        return None
    start = days[-1] - timedelta(days=round(365.25 * years))
    peak, worst = -math.inf, 0.0
    for d in days:
        if d < start:
            continue
        peak = max(peak, levels[d])
        worst = min(worst, levels[d] / peak - 1)
    return worst


def correlations(series: dict[str, dict[date, float]]) -> dict[str, dict[str, float | None]]:
    """Correlazione dei rendimenti giornalieri sugli ultimi 252 giorni in comune."""
    daily = {k: _daily(v) for k, v in series.items()}
    out: dict[str, dict[str, float | None]] = {}
    for a in daily:
        out[a] = {}
        for b in daily:
            common = sorted(set(daily[a]) & set(daily[b]))[-YEAR_DAYS:]
            if len(common) < YEAR_DAYS // 2:
                out[a][b] = None
                continue
            x = np.array([daily[a][d] for d in common])
            y = np.array([daily[b][d] for d in common])
            out[a][b] = round(float(np.corrcoef(x, y)[0, 1]), 3)
    return out


def metrics(levels: dict[date, float]) -> dict[str, float | None]:
    return {
        "rendimento_1a": annual_return(levels, 1),
        "rendimento_3a": annual_return(levels, 3),
        "rendimento_5a": annual_return(levels, 5),
        "volatilita_1a": volatility(levels),
        "perdita_massima_5a": max_drawdown(levels, 5),
    }
