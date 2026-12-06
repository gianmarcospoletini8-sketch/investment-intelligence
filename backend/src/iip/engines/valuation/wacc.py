"""Costo medio ponderato del capitale (WACC) con CAPM e stima del beta.

Costo del capitale proprio = tasso privo di rischio + beta * premio per il rischio azionario
(+ eventuale premio paese). Costo del debito al netto delle imposte = costo lordo * (1 - t).
Pesi a valori di mercato: capitalizzazione per il capitale proprio; per il debito si usa il
valore contabile come approssimazione, dichiarata nei risultati.
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
from pydantic import BaseModel, ConfigDict

from iip.engines.valuation.inputs import Input

BLUME_WEIGHT = 2 / 3  # beta rettificato = 2/3 beta grezzo + 1/3 * 1 (Blume, 1971)
MIN_BETA_OBS = 24


class WaccInputs(BaseModel):
    model_config = ConfigDict(frozen=True)

    risk_free: Input
    equity_risk_premium: Input
    beta: Input
    pre_tax_cost_of_debt: Input
    tax_rate: Input
    market_cap: Input
    debt: Input
    country_risk_premium: Input | None = None


class WaccResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    cost_of_equity: float
    after_tax_cost_of_debt: float
    weight_equity: float
    weight_debt: float
    wacc: float
    inputs: WaccInputs
    warnings: tuple[str, ...] = ()


def compute_wacc(inp: WaccInputs) -> WaccResult:
    if inp.market_cap.value <= 0:
        raise ValueError("capitalizzazione non positiva")
    if inp.debt.value < 0:
        raise ValueError("debito negativo")
    if not 0 <= inp.tax_rate.value < 1:
        raise ValueError("aliquota fiscale fuori da [0, 1)")
    warnings = []
    if not 0.3 <= inp.beta.value <= 3:
        warnings.append(f"beta {inp.beta.value:.2f} fuori dall'intervallo usuale 0,3-3")
    if not 0.02 <= inp.equity_risk_premium.value <= 0.10:
        warnings.append("premio per il rischio azionario fuori dall'intervallo usuale 2%-10%")
    crp = inp.country_risk_premium.value if inp.country_risk_premium else 0.0
    ke = inp.risk_free.value + inp.beta.value * inp.equity_risk_premium.value + crp
    kd = inp.pre_tax_cost_of_debt.value * (1 - inp.tax_rate.value)
    if inp.pre_tax_cost_of_debt.value < inp.risk_free.value:
        warnings.append("costo del debito inferiore al tasso privo di rischio")
    total = inp.market_cap.value + inp.debt.value
    we, wd = inp.market_cap.value / total, inp.debt.value / total
    wacc = we * ke + wd * kd
    if not 0.04 <= wacc <= 0.20:
        warnings.append(f"WACC {wacc:.2%} fuori dall'intervallo usuale 4%-20%")
    warnings.append("peso del debito calcolato sul valore contabile (approssimazione)")
    return WaccResult(
        cost_of_equity=ke,
        after_tax_cost_of_debt=kd,
        weight_equity=we,
        weight_debt=wd,
        wacc=wacc,
        inputs=inp,
        warnings=tuple(warnings),
    )


class BetaEstimate(BaseModel):
    model_config = ConfigDict(frozen=True)

    raw: float
    adjusted: float  # Blume
    r_squared: float
    std_error: float
    observations: int


def beta_from_returns(stock: Sequence[float], market: Sequence[float]) -> BetaEstimate:
    """Beta per regressione dei rendimenti del titolo su quelli dell'indice.

    I rendimenti devono essere allineati per data (stessa lunghezza, stesso ordine) e
    calcolati su prezzi rettificati in modo omogeneo: e' compito di chi chiama.
    """
    y, x = np.asarray(stock, dtype=float), np.asarray(market, dtype=float)
    if y.shape != x.shape or y.ndim != 1:
        raise ValueError("serie di rendimenti di lunghezza diversa")
    if len(y) < MIN_BETA_OBS:
        raise ValueError(f"servono almeno {MIN_BETA_OBS} osservazioni")
    if not (np.isfinite(x).all() and np.isfinite(y).all()):
        raise ValueError("rendimenti non finiti")
    var_x = float(np.var(x, ddof=1))
    if var_x < 1e-15:
        raise ValueError("rendimenti dell'indice costanti")
    beta = float(np.cov(x, y, ddof=1)[0, 1] / var_x)
    alpha = float(y.mean() - beta * x.mean())
    resid = y - alpha - beta * x
    n = len(y)
    ss_tot = float(((y - y.mean()) ** 2).sum())
    r2 = 1 - float((resid**2).sum()) / ss_tot if ss_tot > 0 else 0.0
    se = float(np.sqrt((resid**2).sum() / (n - 2) / ((x - x.mean()) ** 2).sum()))
    return BetaEstimate(
        raw=beta,
        adjusted=BLUME_WEIGHT * beta + (1 - BLUME_WEIGHT),
        r_squared=r2,
        std_error=se,
        observations=n,
    )
