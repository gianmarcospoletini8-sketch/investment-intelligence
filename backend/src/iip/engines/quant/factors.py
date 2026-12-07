"""Regressioni a fattori (CAPM, Fama-French 3, Fama-French 5 + momentum) e punteggi
fattoriali trasversali per lo screener (docs/METHODOLOGY-quant.md).

Regressione: rendimento mensile in eccesso del titolo sui fattori della libreria di
Kenneth French, con errori standard di Newey-West (i residui mensili sono autocorrelati ed
eteroschedastici). Ritardi: floor(4 * (T / 100)^(2/9)) (Newey e West 1994).
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence

import numpy as np
from numpy.typing import NDArray
from pydantic import BaseModel, ConfigDict
from scipy import stats as sps

MODELS: dict[str, tuple[str, ...]] = {
    "capm": ("Mkt-RF",),
    "ff3": ("Mkt-RF", "SMB", "HML"),
    "ff5_mom": ("Mkt-RF", "SMB", "HML", "RMW", "CMA", "Mom"),
}
MIN_MONTHS = 24
FEW_MONTHS = 36


class Coefficient(BaseModel):
    model_config = ConfigDict(frozen=True)

    name: str
    value: float
    std_error: float
    t_stat: float
    p_value: float


class FactorRegression(BaseModel):
    model_config = ConfigDict(frozen=True)

    model: str
    months: int
    alpha_monthly: Coefficient
    alpha_annual: float  # (1 + alfa mensile)^12 - 1
    betas: list[Coefficient]
    r_squared: float
    adj_r_squared: float
    newey_west_lags: int
    warnings: tuple[str, ...]


def newey_west_lags(t: int) -> int:
    return int(math.floor(4 * (t / 100) ** (2 / 9)))


def ols_newey_west(
    y: NDArray[np.float64], x: NDArray[np.float64], lags: int
) -> tuple[NDArray[np.float64], NDArray[np.float64], float]:
    """Coefficienti (costante per prima), errori standard HAC di Newey-West, R quadro."""
    t = len(y)
    xx = np.column_stack([np.ones(t), x])
    xtx_inv = np.linalg.inv(xx.T @ xx)
    beta = xtx_inv @ xx.T @ y
    e = y - xx @ beta
    s = (xx * e[:, None]).T @ (xx * e[:, None])
    for lag in range(1, lags + 1):
        w = 1 - lag / (lags + 1)  # pesi di Bartlett
        g = (xx[lag:] * e[lag:, None]).T @ (xx[:-lag] * e[:-lag, None])
        s += w * (g + g.T)
    cov = xtx_inv @ s @ xtx_inv
    tss = float(np.sum((y - y.mean()) ** 2))
    r2 = 1 - float(e @ e) / tss if tss > 0 else math.nan
    return beta, np.sqrt(np.diag(cov)), r2


def factor_regression(
    stock_excess: Sequence[float],
    factors: Mapping[str, Sequence[float]],
    model: str,
) -> FactorRegression:
    """``stock_excess`` e ``factors`` in decimali (non percentuali), mensili, allineati."""
    names = MODELS[model]
    missing = [n for n in names if n not in factors]
    if missing:
        raise ValueError(f"fattori mancanti per {model}: {missing}")
    y = np.asarray(stock_excess, dtype=np.float64)
    t = len(y)
    k = len(names)
    if t < max(MIN_MONTHS, k + 10):
        raise ValueError(f"servono almeno {max(MIN_MONTHS, k + 10)} mesi, disponibili {t}")
    x = np.column_stack([np.asarray(factors[n], dtype=np.float64) for n in names])
    lags = newey_west_lags(t)
    beta, se, r2 = ols_newey_west(y, x, lags)
    dof = t - k - 1

    def coef(name: str, i: int) -> Coefficient:
        ts = float(beta[i] / se[i]) if se[i] > 0 else math.nan
        return Coefficient(
            name=name,
            value=float(beta[i]),
            std_error=float(se[i]),
            t_stat=ts,
            p_value=float(2 * sps.t.sf(abs(ts), dof)) if not math.isnan(ts) else math.nan,
        )

    warnings = []
    if t < FEW_MONTHS:
        warnings.append(f"solo {t} mesi: stime poco precise, leggere gli errori standard")
    return FactorRegression(
        model=model,
        months=t,
        alpha_monthly=coef("alfa", 0),
        alpha_annual=float((1 + beta[0]) ** 12 - 1),
        betas=[coef(n, i + 1) for i, n in enumerate(names)],
        r_squared=r2,
        adj_r_squared=1 - (1 - r2) * (t - 1) / dof if dof > 0 else math.nan,
        newey_west_lags=lags,
        warnings=tuple(warnings),
    )


# --- punteggi trasversali -------------------------------------------------------------------

WINSOR = (0.01, 0.99)
MIN_GROUP = 5  # sotto, il confronto si fa sull'intero universo


class ScoreRow(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    group: str | None  # settore; None = senza settore
    raw: dict[str, float | None]  # valori grezzi, "piu' alto = meglio" gia' applicato


class ScoredRow(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    z: dict[str, float | None]
    composite: float | None
    compared_with: str  # "settore X (n titoli)" oppure "intero universo (n titoli)"
    missing: list[str]


def _winsor_z(values: NDArray[np.float64]) -> NDArray[np.float64]:
    ok = ~np.isnan(values)
    out = np.full(values.shape, np.nan)
    if ok.sum() < 2:
        return out
    lo, hi = np.quantile(values[ok], WINSOR, method="inverted_cdf")  # valori osservati
    v = np.clip(values[ok], lo, hi)
    sd = v.std(ddof=1)
    out[ok] = (v - v.mean()) / sd if sd > 0 else 0.0
    return out


def cross_sectional_scores(
    rows: Sequence[ScoreRow], weights: Mapping[str, float]
) -> list[ScoredRow]:
    """z-score per fattore (valori estremi tagliati all'1% e 99%) dentro il settore, se ha
    almeno ``MIN_GROUP`` titoli, altrimenti sull'intero universo. Il punteggio composito e'
    la media pesata dei fattori disponibili; manca se manca oltre la meta' del peso."""
    factors = list(weights)
    total_w = sum(weights.values())
    groups: dict[str | None, list[int]] = {}
    for i, r in enumerate(rows):
        groups.setdefault(r.group, []).append(i)
    small = [i for g, ids in groups.items() if g is None or len(ids) < MIN_GROUP for i in ids]
    z = {f: np.full(len(rows), np.nan) for f in factors}
    label: dict[int, str] = {}
    pools = [(f"settore {g} ({len(ids)} titoli)", ids) for g, ids in groups.items()
             if g is not None and len(ids) >= MIN_GROUP]  # fmt: skip
    if small:
        pools.append((f"intero universo ({len(rows)} titoli)", small))
    for name, ids in pools:
        for f in factors:
            if name.startswith("intero"):
                every = np.array([rows[i].raw.get(f) for i in range(len(rows))], dtype=float)
                zz = _winsor_z(every)
                z[f][ids] = zz[ids]
            else:
                vals = np.array([rows[i].raw.get(f) for i in ids], dtype=float)
                z[f][ids] = _winsor_z(vals)
        for i in ids:
            label[i] = name
    out = []
    for i, r in enumerate(rows):
        zi = {f: (None if math.isnan(z[f][i]) else round(float(z[f][i]), 4)) for f in factors}
        have = [f for f in factors if zi[f] is not None]
        w = sum(weights[f] for f in have)
        present = {f: v for f, v in zi.items() if v is not None}
        weighted = sum(weights[f] * v for f, v in present.items())
        comp = round(weighted / w, 4) if w > total_w / 2 else None
        out.append(
            ScoredRow(
                id=r.id,
                z=zi,
                composite=comp,
                compared_with=label[i],
                missing=[f for f in factors if zi[f] is None],
            )
        )
    return out
