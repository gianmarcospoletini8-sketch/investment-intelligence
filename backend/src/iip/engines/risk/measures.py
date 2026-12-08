"""Misure di rischio pure (numpy/scipy), docs/METHODOLOGY-portafoglio.md sezione 2.

Convenzioni: i rendimenti sono semplici e giornalieri; VaR ed Expected Shortfall (ES)
sono perdite espresse come numeri positivi (0,02 = perdita del 2% in un giorno) al livello
di confidenza ``level`` (0,975 = la perdita supera il VaR in 1 giorno su 40).

- Storico: quantile empirico delle perdite (interpolazione lineare) ed ES = media delle
  perdite non inferiori al VaR.
- Normale: media e covarianza campionarie; VaR = -(mu - z*sigma),
  ES = -(mu - sigma*phi(z)/(1-level)).
- EWMA (RiskMetrics 1996): covarianza con pesi lambda^k, media zero, inizializzata
  con la covarianza campionaria delle prime 30 sedute.
- Contributi al rischio (Euler): RC_i = w_i (Sigma w)_i / sigma_p, sommano a sigma_p.
- Verifica del VaR: Kupiec (1995) per il numero di superamenti, Christoffersen (1998) per
  la loro indipendenza e per la copertura condizionata.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

import numpy as np
from numpy.typing import NDArray
from scipy.stats import chi2, norm

Arr = NDArray[np.float64]
EWMA_SEED_DAYS = 30


def historical_var_es(returns: Sequence[float] | Arr, level: float) -> tuple[float, float]:
    losses = -np.asarray(returns, dtype=np.float64)
    if len(losses) == 0:
        raise ValueError("nessun rendimento")
    var = float(np.quantile(losses, level))
    tail = losses[losses >= var]
    return var, float(tail.mean()) if len(tail) else var


def normal_var_es(mu: float, sigma: float, level: float) -> tuple[float, float]:
    z = float(norm.ppf(level))
    var = -(mu - z * sigma)
    es = -(mu - sigma * float(norm.pdf(z)) / (1 - level))
    return var, es


def ewma_cov(matrix: Arr, lam: float) -> Arr:
    """Covarianza EWMA a fine periodo (righe = giorni, colonne = titoli), media zero."""
    n = matrix.shape[0]
    seed = min(EWMA_SEED_DAYS, n)
    s = matrix[:seed].T @ matrix[:seed] / seed
    for t in range(seed, n):
        x = matrix[t][:, None]
        s = lam * s + (1 - lam) * (x @ x.T)
    return np.asarray(s, dtype=np.float64)


def risk_contributions(weights: Arr, cov: Arr) -> tuple[float, Arr]:
    """Volatilita' del portafoglio e contributi di Euler (stessa unita', sommano a sigma)."""
    sw = cov @ weights
    var = float(weights @ sw)
    if var <= 0:
        return 0.0, np.zeros_like(weights)
    sigma = math.sqrt(var)
    return sigma, weights * sw / sigma


def kupiec_pof(n: int, x: int, p: float) -> tuple[float, float]:
    """Test di Kupiec: statistica LR e p-value (chi quadro con 1 grado di liberta')."""
    if n == 0:
        return 0.0, 1.0

    def ll(q: float) -> float:
        out = 0.0
        if n - x:
            out += (n - x) * math.log(1 - q) if q < 1 else -math.inf
        if x:
            out += x * math.log(q) if q > 0 else -math.inf
        return out

    lr = -2 * (ll(p) - ll(x / n))
    return lr, float(chi2.sf(lr, 1))


def christoffersen(hits: Sequence[bool], p: float) -> tuple[float, float, float, float]:
    """Indipendenza dei superamenti (LR_ind) e copertura condizionata (LR_cc = POF + ind).
    Restituisce (LR_ind, p_ind, LR_cc, p_cc)."""
    h = [bool(x) for x in hits]
    n00 = n01 = n10 = n11 = 0
    for a, b in zip(h, h[1:], strict=False):
        if not a and not b:
            n00 += 1
        elif not a and b:
            n01 += 1
        elif a and not b:
            n10 += 1
        else:
            n11 += 1

    def term(k: int, q: float) -> float:
        if k == 0:
            return 0.0
        return k * math.log(q) if q > 0 else -math.inf

    pi0 = n01 / (n00 + n01) if n00 + n01 else 0.0
    pi1 = n11 / (n10 + n11) if n10 + n11 else 0.0
    pi = (n01 + n11) / (n00 + n01 + n10 + n11) if (n00 + n01 + n10 + n11) else 0.0
    l_null = term(n00 + n10, 1 - pi) + term(n01 + n11, pi)
    l_alt = term(n00, 1 - pi0) + term(n01, pi0) + term(n10, 1 - pi1) + term(n11, pi1)
    lr_ind = max(0.0, -2 * (l_null - l_alt))
    lr_pof, _ = kupiec_pof(len(h), sum(h), p)
    lr_cc = lr_pof + lr_ind
    return lr_ind, float(chi2.sf(lr_ind, 1)), lr_cc, float(chi2.sf(lr_cc, 2))


def rolling_historical_var(
    returns: Sequence[float] | Arr, window: int, level: float
) -> list[tuple[int, float]]:
    """VaR storico previsto per ogni giorno t usando solo i ``window`` rendimenti prima di t:
    lista di (indice t, VaR)."""
    r = np.asarray(returns, dtype=np.float64)
    out = []
    for t in range(window, len(r)):
        var, _ = historical_var_es(r[t - window : t], level)
        out.append((t, var))
    return out
