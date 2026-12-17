"""Sensibilita' dei titoli a tassi, petrolio e dollaro (ADR 0062). Funzioni pure.

Per ogni titolo, regressione dei rendimenti settimanali in euro su quattro variabili insieme:
- mercato: rendimento settimanale in euro del benchmark del portafoglio simulato;
- tassi: variazione settimanale del tasso a 10 anni della valuta del titolo (punti %);
- petrolio: rendimento settimanale del Brent in dollari;
- dollaro: rendimento settimanale del dollaro in euro (sale quando l'euro si indebolisce).

Le sensibilita' sono "a parita' di mercato": dicono quanto il titolo si muove in piu' o in
meno del solito quando cambia quella variabile. Per i titoli in dollari, la sensibilita'
al dollaro comprende la conversione in euro (vicina a +1 se il titolo non reagisce al
cambio in valuta locale). Errori standard Newey-West con 2 ritardi. Descrivono il passato,
non prevedono.
"""

from __future__ import annotations

from bisect import bisect_right
from collections.abc import Mapping, Sequence
from datetime import date

import numpy as np
from pydantic import BaseModel

from iip.engines.quant.factors import ols_newey_west

MODEL_VERSION = "1.0"
MIN_WEEKS = 52
LAGS = 2
LEVEL_MAX_LAG_DAYS = 10
LOW_T = 2.0
# shock tipici per tradurre le pendenze in movimenti leggibili
SHOCKS = {"mercato": -0.10, "tassi": 1.0, "petrolio": 0.20, "dollaro": 0.10}
LABELS = {
    "mercato": "Mercato -10%",
    "tassi": "Tassi a 10 anni +1 punto",
    "petrolio": "Petrolio +20%",
    "dollaro": "Dollaro +10% contro l'euro",
}
FACTORS = ("mercato", "tassi", "petrolio", "dollaro")


class Sensitivity(BaseModel):
    factor: str
    beta: float
    std_error: float
    t: float
    reliable: bool  # |t| >= 2
    shock: float
    move: float  # movimento del titolo per lo shock tipico


class InstrumentSensitivity(BaseModel):
    instrument: str
    weeks: int
    r2: float | None
    items: list[Sensitivity]
    missing: list[str] = []  # variabili escluse per mancanza di dati
    reason: str | None = None


def level_at(series: Sequence[tuple[date, float]], d: date) -> float | None:
    days = [x for x, _ in series]
    j = bisect_right(days, d)
    if not j or (d - days[j - 1]).days > LEVEL_MAX_LAG_DAYS:
        return None
    return series[j - 1][1]


def weekly_changes(
    week_ends: Sequence[date], series: Sequence[tuple[date, float]], relative: bool
) -> list[float | None]:
    """Variazione (assoluta o relativa) del livello tra fine settimana consecutive."""
    out: list[float | None] = []
    prev: float | None = None
    for i, d in enumerate(week_ends):
        cur = level_at(series, d)
        ok = i and cur is not None and prev is not None and (not relative or prev)
        if ok and cur is not None and prev is not None:
            out.append(cur / prev - 1 if relative else cur - prev)
        else:
            out.append(None)
        prev = cur
    return out


def sensitivity(
    instrument: str,
    y: Sequence[float],
    regressors: Mapping[str, Sequence[float | None]],
) -> InstrumentSensitivity:
    """Regressione sulle variabili disponibili nelle stesse settimane; una variabile con
    meno di ``MIN_WEEKS`` settimane di dati resta fuori (e si dice)."""
    present = [f for f in FACTORS if f in regressors]
    names = [f for f in present if sum(v is not None for v in regressors[f]) >= MIN_WEEKS]
    missing = [f for f in present if f not in names]
    rows = [
        i
        for i in range(len(y))
        if all(regressors[f][i] is not None for f in names) and np.isfinite(y[i])
    ]
    if len(rows) < MIN_WEEKS or not names:
        return InstrumentSensitivity(
            instrument=instrument, weeks=len(rows), r2=None, items=[], missing=missing,
            reason=f"{len(rows)} settimane con tutti i dati: ne servono {MIN_WEEKS}",
        )  # fmt: skip
    x = np.array([[float(regressors[f][i] or 0.0) for f in names] for i in rows])
    yy = np.array([y[i] for i in rows], dtype=np.float64)
    keep = [j for j in range(len(names)) if float(np.var(x[:, j])) > 1e-12]
    if not keep:
        return InstrumentSensitivity(
            instrument=instrument, weeks=len(rows), r2=None, items=[], missing=missing,
            reason="variabili senza variazioni nel periodo",
        )  # fmt: skip
    names = [names[j] for j in keep]
    beta, se, r2 = ols_newey_west(yy, x[:, keep], lags=LAGS)
    items = []
    for j, f in enumerate(names):
        b, s = float(beta[j + 1]), float(se[j + 1])
        t = b / s if s > 0 else 0.0
        items.append(
            Sensitivity(
                factor=f,
                beta=b,
                std_error=s,
                t=t,
                reliable=abs(t) >= LOW_T,
                shock=SHOCKS[f],
                move=b * SHOCKS[f],
            )  # fmt: skip
        )
    fit = float(r2) if np.isfinite(r2) else None
    return InstrumentSensitivity(
        instrument=instrument, weeks=len(rows), r2=fit, items=items, missing=missing
    )
