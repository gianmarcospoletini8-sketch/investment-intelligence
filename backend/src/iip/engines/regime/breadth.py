"""Salute del mercato (ADR 0075): quanti titoli dell'S&P 500 partecipano al movimento.

Funzioni pure su livelli di prezzo rettificati per gli split. Ogni titolo conta solo nei
giorni in cui era davvero nell'indice (elenco storico dei membri), cosi' i titoli usciti
o falliti restano nel calcolo del passato e non c'e' distorsione da sopravvivenza.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from datetime import date
from typing import Any

import numpy as np
import pandas as pd

MODEL_VERSION = "1.0"
MA_DAYS = 200
YEAR_DAYS = 252
MIN_STOCKS = 30  # sotto questo numero di titoli valutabili il giorno non conta
WIDE, NARROW = 0.60, 0.40  # quota sopra la media di 200 giorni
NEAR_HIGH = 0.03  # indice entro il 3% dal massimo di 52 settimane
CONCENTRATION_GAP = 0.05  # S&P 500 classico oltre 5 punti sopra la versione a pesi uguali

Levels = Sequence[tuple[date, float]]


def daily_breadth(
    levels: Mapping[str, Levels], member: Callable[[str, date], bool]
) -> pd.DataFrame:
    """Per ogni giorno: titoli valutabili, quota sopra la media di 200 giorni, nuovi massimi
    e minimi di 52 settimane (chiusura al massimo o al minimo degli ultimi 252 giorni)."""
    cols = {k: pd.Series(dict(v), dtype=float) for k, v in levels.items() if v}
    if not cols:
        return pd.DataFrame(columns=["titoli", "sopra_200", "massimi", "minimi"])
    px = pd.DataFrame(cols).sort_index()
    px.index = pd.Index(px.index)
    px = px.ffill(limit=5)
    ma = px.rolling(MA_DAYS, min_periods=MA_DAYS).mean()
    hi = px.rolling(YEAR_DAYS, min_periods=YEAR_DAYS).max()
    lo = px.rolling(YEAR_DAYS, min_periods=YEAR_DAYS).min()
    mask = pd.DataFrame(
        {k: [member(k, d) for d in px.index] for k in px.columns}, index=px.index
    ).astype(bool)
    valid = mask & ma.notna() & hi.notna() & px.notna()
    n = valid.sum(axis=1)
    above = ((px > ma) & valid).sum(axis=1)
    highs = ((px >= hi) & valid).sum(axis=1)
    lows = ((px <= lo) & valid).sum(axis=1)
    out = pd.DataFrame({"titoli": n, "sopra_200": above / n.replace(0, np.nan),
                        "massimi": highs, "minimi": lows})  # fmt: skip
    return out[out["titoli"] >= MIN_STOCKS]


def _near_high(index: Levels | None) -> tuple[float | None, date | None]:
    if not index or len(index) < YEAR_DAYS:
        return None, None
    last_day, last = index[-1]
    top = max(v for _, v in index[-YEAR_DAYS:])
    return last / top - 1, last_day


def _ret_12m(series: Levels | None) -> float | None:
    if not series or len(series) <= YEAR_DAYS:
        return None
    return series[-1][1] / series[-1 - YEAR_DAYS][1] - 1


def summary(
    table: pd.DataFrame,
    index: Levels | None = None,
    equal_weight: Levels | None = None,
    history_points: int = 260,
) -> dict[str, Any]:
    """Valore di oggi, confronto con la storia e segnali in parole semplici.

    ``index`` e' l'S&P 500 classico (SPY), ``equal_weight`` la versione a pesi uguali (RSP):
    se la prima fa molto meglio della seconda il rialzo e' trainato da pochi giganti."""
    base: dict[str, Any] = {
        "model_version": MODEL_VERSION,
        "regole": (
            f"Partecipazione ampia se oltre il {WIDE:.0%} dei titoli sta sopra la media di "
            f"{MA_DAYS} giorni, stretta se sotto il {NARROW:.0%}. Divergenza: indice entro il "
            f"{NEAR_HIGH:.0%} dal massimo di un anno con meno della meta' dei titoli sopra la "
            f"media. Concentrazione: S&P 500 classico oltre {CONCENTRATION_GAP:.0%} sopra la "
            "versione a pesi uguali in 12 mesi."
        ),
    }
    if table.empty:
        return base | {
            "stato": "non_valutabile",
            "motivo": "meno di 30 titoli con 200 giorni di prezzi",
        }
    last_day = table.index[-1]
    row = table.iloc[-1]
    share = float(row["sopra_200"])
    hist = table["sopra_200"].dropna()
    pct_rank = float((hist < share).mean()) if len(hist) > 1 else None
    state = "ampia" if share >= WIDE else "stretta" if share < NARROW else "media"
    gap, idx_day = _near_high(index)
    spy12, rsp12 = _ret_12m(index), _ret_12m(equal_weight)
    concentration = spy12 - rsp12 if spy12 is not None and rsp12 is not None else None
    step = max(1, len(table) // history_points)
    sampled = table.iloc[::-1][::step].iloc[::-1]
    return base | {
        "giorno": last_day.isoformat(),
        "titoli": int(row["titoli"]),
        "sopra_200": share,
        "massimi_52s": int(row["massimi"]),
        "minimi_52s": int(row["minimi"]),
        "media_10g_massimi_meno_minimi": float(
            (table["massimi"] - table["minimi"]).iloc[-10:].mean()
        ),
        "stato": state,
        "percentile_storico": pct_rank,
        "storia_dal": hist.index[0].isoformat() if len(hist) else None,
        "indice_dal_massimo": gap,
        "indice_giorno": idx_day.isoformat() if idx_day else None,
        "divergenza": bool(gap is not None and gap >= -NEAR_HIGH and share < 0.5),
        "sp500_12m": spy12,
        "pesi_uguali_12m": rsp12,
        "concentrazione": concentration,
        "trainato_da_pochi": bool(concentration is not None and concentration > CONCENTRATION_GAP),
        "storico": [
            {
                "giorno": str(d),
                "sopra_200": float(r["sopra_200"]),
                "massimi": int(r["massimi"]),
                "minimi": int(r["minimi"]),
            }
            for d, r in sampled.iterrows()
        ],
    }
