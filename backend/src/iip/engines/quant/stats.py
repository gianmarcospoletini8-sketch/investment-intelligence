"""Misure di rendimento e rischio con intervalli di confidenza (docs/METHODOLOGY-quant.md).

Ogni misura esce con un intervallo al 95%: con pochi anni di dati molte differenze tra
titoli non sono distinguibili dal caso, e il numero secco lo nasconderebbe.

- Intervalli: bootstrap stazionario di Politis e Romano (1994), che ricampiona blocchi di
  giorni consecutivi di lunghezza casuale (geometrica, media b) e conserva la dipendenza
  tra giorni vicini. b = n^(1/3) arrotondato (regola usuale); seme fisso: risultato
  riproducibile.
- Sharpe: anche l'errore standard analitico di Lo (2002), con il fattore di
  annualizzazione corretto per l'autocorrelazione dei rendimenti.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from datetime import date

import numpy as np
from numpy.typing import NDArray
from pydantic import BaseModel, ConfigDict

Arr = NDArray[np.float64]
TRADING_DAYS = 252
BOOTSTRAP_SAMPLES = 2000
BOOTSTRAP_SEED = 20261207
CONFIDENCE = 0.95
AUTOCORR_LAGS = 10  # ritardi usati nella correzione di Lo (oltre: autocorrelazione nulla)
MIN_OBS = 60  # sotto, nessuna statistica: troppo poco per dire qualcosa


class Estimate(BaseModel):
    model_config = ConfigDict(frozen=True)

    value: float
    low: float | None = None  # estremi dell'intervallo al 95%
    high: float | None = None
    method: str = ""


class Drawdown(BaseModel):
    model_config = ConfigDict(frozen=True)

    depth: float  # calo massimo (negativo)
    peak: date
    trough: date
    recovery: date | None  # primo giorno di nuovo al massimo precedente; None = non recuperato
    days_to_recover: int | None


class ReturnStats(BaseModel):
    model_config = ConfigDict(frozen=True)

    observations: int
    start: date
    end: date
    annual_return: Estimate
    annual_volatility: Estimate
    sharpe: Estimate
    sharpe_lo: Estimate  # errore standard analitico di Lo (2002)
    sortino: Estimate
    max_drawdown: Drawdown
    skewness: float
    excess_kurtosis: float
    jarque_bera_p: float  # probabilita' di osservare questa asimmetria/curtosi se normali
    risk_free_used: str
    block_length: int
    samples: int
    seed: int
    warnings: tuple[str, ...]


def annual_return(r: Arr) -> float:
    return float(np.prod(1 + r) ** (TRADING_DAYS / len(r)) - 1)


def annual_volatility(r: Arr) -> float:
    return float(np.std(np.log1p(r), ddof=1) * math.sqrt(TRADING_DAYS))


def sharpe(r: Arr, rf: Arr) -> float:
    ex = r - rf
    sd = np.std(ex, ddof=1)
    return float(np.mean(ex) / sd * math.sqrt(TRADING_DAYS)) if sd > 0 else math.nan


def sortino(r: Arr, rf: Arr) -> float:
    ex = r - rf
    downside = math.sqrt(float(np.mean(np.minimum(ex, 0.0) ** 2)))
    return float(np.mean(ex) / downside * math.sqrt(TRADING_DAYS)) if downside > 0 else math.nan


def max_drawdown(dates: Sequence[date], r: Arr) -> Drawdown:
    level = np.cumprod(1 + r)
    level = np.concatenate(([1.0], level))
    days = [dates[0], *dates]  # il livello 1 e' "prima" del primo rendimento
    peaks = np.maximum.accumulate(level)
    dd = level / peaks - 1
    t = int(np.argmin(dd))
    p = int(np.argmax(level[: t + 1]))
    rec = next((i for i in range(t + 1, len(level)) if level[i] >= level[p]), None)
    return Drawdown(
        depth=float(dd[t]),
        peak=days[p],
        trough=days[t],
        recovery=days[rec] if rec is not None else None,
        days_to_recover=(days[rec] - days[t]).days if rec is not None else None,
    )


def lo_sharpe_se(r: Arr, rf: Arr, lags: int = AUTOCORR_LAGS) -> tuple[float, float]:
    """Sharpe annuale e errore standard di Lo (2002), eq. per rendimenti non indipendenti:
    SR_q = eta(q) * SR, eta(q) = q / sqrt(q + 2 * sum_{k=1}^{q-1} (q - k) * rho_k),
    SE(SR) = sqrt((1 + SR^2 / 2) / T) per periodo; rho_k stimati fino a ``lags``."""
    ex = r - rf
    n = len(ex)
    sd = np.std(ex, ddof=1)
    if sd == 0:
        return math.nan, math.nan
    sr = float(np.mean(ex) / sd)
    dm = ex - ex.mean()
    var = float(np.dot(dm, dm))
    q = TRADING_DAYS
    acc = 0.0
    for k in range(1, min(lags, n - 1) + 1):
        rho = float(np.dot(dm[k:], dm[:-k]) / var)
        acc += (q - k) * rho
    denom = q + 2 * acc
    eta = q / math.sqrt(denom) if denom > 0 else math.sqrt(q)
    se = math.sqrt((1 + 0.5 * sr * sr) / n)
    return eta * sr, eta * se


def stationary_bootstrap_indices(
    n: int, block: float, samples: int, rng: np.random.Generator
) -> NDArray[np.int64]:
    """Indici dei ricampionamenti: ogni giorno continua il blocco con probabilita' 1 - 1/b,
    altrimenti salta a un giorno a caso; la serie e' trattata come circolare."""
    p = 1.0 / block
    idx = np.empty((samples, n), dtype=np.int64)
    idx[:, 0] = rng.integers(0, n, samples)
    jumps = rng.random((samples, n)) < p
    starts = rng.integers(0, n, (samples, n))
    for t in range(1, n):
        idx[:, t] = np.where(jumps[:, t], starts[:, t], (idx[:, t - 1] + 1) % n)
    return idx


def _ci(
    stat: Callable[[Arr, Arr], float], r: Arr, rf: Arr, idx: NDArray[np.int64]
) -> tuple[float | None, float | None]:
    vals = np.array([stat(r[i], rf[i]) for i in idx])
    vals = vals[~np.isnan(vals)]
    if len(vals) == 0:
        return None, None  # statistica non definita in nessun campione (es. varianza zero)
    a = (1 - CONFIDENCE) / 2
    return float(np.quantile(vals, a)), float(np.quantile(vals, 1 - a))


def return_stats(
    dates: Sequence[date],
    returns: Sequence[float],
    rf_daily: Sequence[float] | None = None,
    rf_label: str = "",
    samples: int = BOOTSTRAP_SAMPLES,
    seed: int = BOOTSTRAP_SEED,
) -> ReturnStats:
    """Statistiche di rendimenti giornalieri (totali, nella valuta dichiarata dal chiamante).
    ``rf_daily``: tasso privo di rischio giornaliero allineato ai rendimenti; se manca si usa
    zero e lo si dichiara (Sharpe e Sortino diventano su rendimento assoluto)."""
    r = np.asarray(returns, dtype=np.float64)
    n = len(r)
    if n < MIN_OBS:
        raise ValueError(f"servono almeno {MIN_OBS} rendimenti, disponibili {n}")
    warnings: list[str] = []
    if rf_daily is None:
        rf = np.zeros(n)
        rf_label = "nessuno (ipotesi: zero)"
        warnings.append(
            "tasso privo di rischio non disponibile: Sharpe e Sortino calcolati con zero"
        )
    else:
        rf = np.asarray(rf_daily, dtype=np.float64)
        if len(rf) != n:
            raise ValueError("tasso privo di rischio non allineato ai rendimenti")
    if n < 3 * TRADING_DAYS:
        warnings.append(
            f"{n} sedute (meno di 3 anni): intervalli ampi, differenze tra titoli poco affidabili"
        )
    block = max(1, round(n ** (1 / 3)))
    rng = np.random.default_rng(seed)
    idx = stationary_bootstrap_indices(n, block, samples, rng)
    method = f"bootstrap stazionario, blocco medio {block} sedute, {samples} campioni"

    def est(stat: Callable[[Arr, Arr], float]) -> Estimate:
        lo, hi = _ci(stat, r, rf, idx)
        return Estimate(value=stat(r, rf), low=lo, high=hi, method=method)

    sr_lo, se_lo = lo_sharpe_se(r, rf)
    z = 1.959963984540054
    centered = r - r.mean()
    m2 = float(np.mean(centered**2))
    skew = float(np.mean(centered**3) / m2**1.5) if m2 > 0 else 0.0
    kurt = float(np.mean(centered**4) / m2**2 - 3) if m2 > 0 else 0.0
    jb = n / 6 * (skew**2 + kurt**2 / 4)
    return ReturnStats(
        observations=n,
        start=dates[0],
        end=dates[-1],
        annual_return=est(lambda x, _: annual_return(x)),
        annual_volatility=est(lambda x, _: annual_volatility(x)),
        sharpe=est(sharpe),
        sharpe_lo=Estimate(
            value=sr_lo,
            low=sr_lo - z * se_lo,
            high=sr_lo + z * se_lo,
            method=f"Lo (2002), autocorrelazione fino a {AUTOCORR_LAGS} sedute",
        ),
        sortino=est(sortino),
        max_drawdown=max_drawdown(dates, r),
        skewness=skew,
        excess_kurtosis=kurt,
        jarque_bera_p=math.exp(-jb / 2),  # chi quadro con 2 gradi di liberta'
        risk_free_used=rf_label,
        block_length=block,
        samples=samples,
        seed=seed,
        warnings=tuple(warnings),
    )
