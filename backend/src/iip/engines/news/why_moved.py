"""Perche' si e' mosso un titolo (ADR 0082): il movimento diviso in parte dovuta al mercato,
al settore e al titolo stesso. Python calcola, Claude scrive solo due righe sui numeri.

Modello sui rendimenti giornalieri dei 250 giorni prima del periodo da spiegare:
r_titolo = a + b_m x r_mercato + b_s x r_settore_puro + e, dove r_settore_puro e' la parte
del settore non spiegata dal mercato (cosi' le due parti non si sovrappongono). Nel periodo:
mercato = b_m x somma r_mercato, settore = b_s x somma r_settore_puro, titolo = il resto.
La parte del titolo si confronta con la sua oscillazione normale (z).
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date
from typing import Any

import numpy as np

MODEL_VERSION = "1.0"
ESTIMATION_DAYS = 250
MIN_ESTIMATION = 120
HORIZONS = (1, 5, 21)
UNUSUAL_Z = 2.0

Levels = Mapping[date, float]


def _returns(levels: Levels, days: list[date]) -> np.ndarray:
    x = np.array([levels[d] for d in days], dtype=float)
    return np.asarray(x[1:] / x[:-1] - 1)


def decompose(stock: Levels, market: Levels, sector: Levels | None) -> dict[str, Any]:
    base: dict[str, Any] = {"model_version": MODEL_VERSION}
    common = sorted(set(stock) & set(market) & (set(sector) if sector else set(stock)))
    need = ESTIMATION_DAYS + max(HORIZONS) + 1
    if len(common) < MIN_ESTIMATION + max(HORIZONS) + 1:
        return base | {"stato": "non_valutabile", "motivo": "meno di 6 mesi di prezzi in comune"}
    days = common[-need:]
    rs = _returns(stock, days)
    rm = _returns(market, days)
    rx = _returns(sector, days) if sector else None
    est = slice(0, len(rs) - max(HORIZONS))
    if rx is not None:
        g = np.polyfit(rm[est], rx[est], 1)[0]
        pure = rx - g * rm
        design = np.column_stack([np.ones(len(rs)), rm, pure])
    else:
        pure = None
        design = np.column_stack([np.ones(len(rs)), rm])
    coef, *_ = np.linalg.lstsq(design[est], rs[est], rcond=None)
    resid = rs[est] - design[est] @ coef
    sigma = float(np.std(resid, ddof=design.shape[1]))
    out: dict[str, Any] = base | {
        "stato": "ok",
        "giorno": days[-1].isoformat(),
        "beta_mercato": float(coef[1]),
        "beta_settore": float(coef[2]) if pure is not None else None,
        "oscillazione_giornaliera_normale": sigma,
        "giorni_di_stima": int(len(resid)),
        "periodi": [],
    }
    for h in HORIZONS:
        w = slice(len(rs) - h, len(rs))
        total = float(np.sum(rs[w]))
        mkt = float(coef[1] * np.sum(rm[w]))
        sec = float(coef[2] * np.sum(pure[w])) if pure is not None else 0.0
        own = total - mkt - sec
        z = own / (sigma * np.sqrt(h)) if sigma > 0 else None
        main = max(
            [("mercato", abs(mkt)), ("settore", abs(sec)), ("titolo", abs(own))],
            key=lambda t: t[1],
        )[0]
        out["periodi"].append(
            {
                "giorni": h,
                "dal": days[-h - 1].isoformat(),
                "movimento": total,
                "mercato": mkt,
                "settore": sec if pure is not None else None,
                "titolo": own,
                "z_titolo": z,
                "insolito": bool(z is not None and abs(z) >= UNUSUAL_Z),
                "causa_principale": main,
            }
        )
    return out
