"""Matrice di covarianza con restringimento di Ledoit e Wolf (2004).

Con pochi anni di dati e molti titoli la covarianza campionaria e' rumorosa: gli
ottimizzatori ne sfruttano gli errori (pesi estremi su coppie con correlazione stimata male).
Ledoit e Wolf, "A well-conditioned estimator for large-dimensional covariance matrices"
(2004): media pesata tra la covarianza campionaria S e il bersaglio F = m I (m = varianza
media), con il peso ottimo stimato dai dati:

    delta = min(1, b2 / d2),  b2 = (1/T^2) sum_t ||x_t x_t' - S||^2,  d2 = ||S - F||^2

(norme di Frobenius; x_t rendimenti centrati). Sigma = delta F + (1 - delta) S.
"""

from __future__ import annotations

import numpy as np
from numpy.typing import NDArray

Arr = NDArray[np.float64]


def ledoit_wolf(returns: Arr) -> tuple[Arr, float]:
    """``returns``: T x N rendimenti (righe = giorni). Ritorna (covarianza, intensita')."""
    x = np.asarray(returns, dtype=np.float64)
    t, n = x.shape
    if t < 2 or n == 0:
        raise ValueError("servono almeno 2 osservazioni e 1 titolo")
    x = x - x.mean(axis=0)
    s = x.T @ x / t
    m = float(np.trace(s)) / n
    f = m * np.eye(n)
    d2 = float(np.sum((s - f) ** 2))
    if d2 <= 0:
        return s, 0.0
    # sum_t ||x_t x_t' - S||^2 = sum_t ||x_t||^4 - T ||S||^2
    norms = np.sum(x * x, axis=1)
    b2 = (float(np.sum(norms**2)) - t * float(np.sum(s * s))) / t**2
    delta = min(1.0, max(0.0, b2 / d2))
    return delta * f + (1 - delta) * s, delta
