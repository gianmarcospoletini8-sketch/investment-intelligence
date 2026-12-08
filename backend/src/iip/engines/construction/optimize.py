"""Metodi di pesatura con vincoli (ADR 0023).

Tutti i metodi danno pesi senza vendite allo scoperto, interamente investiti (somma 1),
con un peso massimo per titolo e, se indicati, per gruppo (settore). Nessun metodo usa
rendimenti attesi stimati dai prezzi passati, troppo rumorosi (Michaud 1989; DeMiguel,
Garlappi e Uppal 2009): il massimo Sharpe si calcola solo con rendimenti attesi scritti
dall'utente.

- ``pesi_uguali``: 1/N (riportato dentro i vincoli se serve).
- ``inverso_volatilita``: peso proporzionale a 1 / volatilita'.
- ``varianza_minima``: minimo di w' Sigma w.
- ``parita_rischio``: ogni titolo contribuisce la stessa quota di volatilita' (Maillard,
  Roncalli e Teiletche 2010); senza vincoli attivi si risolve esattamente con la forma
  convessa di Spinu (2013), altrimenti si minimizza lo scarto dei contributi dalla quota
  uguale dentro i vincoli.
- ``massimo_sharpe``: massimo di (w' mu - rf) / sqrt(w' Sigma w) con mu dichiarati.

Ottimizzazione numerica con SLSQP (SciPy); la covarianza si scala per stabilita'.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

import numpy as np
from numpy.typing import NDArray
from scipy.optimize import minimize

Arr = NDArray[np.float64]
TOL = 1e-6
SCALE = 1e4


@dataclass(frozen=True)
class Constraints:
    caps: Arr  # peso massimo per titolo
    groups: list[tuple[list[int], float]] = field(default_factory=list)  # (indici, massimo)

    @property
    def n(self) -> int:
        return len(self.caps)

    def check(self) -> None:
        """Errore se nessun portafoglio interamente investito rispetta i limiti."""
        if self.n == 0:
            raise ValueError("nessun titolo")
        if float(self.caps.sum()) < 1 - TOL:
            raise ValueError(
                f"limiti troppo stretti: {self.n} titoli con peso massimo "
                f"{float(self.caps.max()):.0%} non arrivano al 100%"
            )
        grouped = {i for idx, _ in self.groups for i in idx}
        free = sum(float(self.caps[i]) for i in range(self.n) if i not in grouped)
        reach = free + sum(min(cap, float(self.caps[idx].sum())) for idx, cap in self.groups)
        if reach < 1 - TOL:
            raise ValueError(
                f"limiti troppo stretti: con i massimi per settore si investe al piu' il "
                f"{reach:.0%}"
            )

    def satisfied(self, w: Arr) -> bool:
        if abs(float(w.sum()) - 1) > 1e-4 or (w < -1e-6).any() or (w > self.caps + 1e-4).any():
            return False
        return all(float(w[idx].sum()) <= cap + 1e-4 for idx, cap in self.groups)

    def scipy(self) -> tuple[list[tuple[float, float]], list[dict[str, object]]]:
        bounds = [(0.0, float(c)) for c in self.caps]
        cons: list[dict[str, object]] = [{"type": "eq", "fun": lambda w: float(w.sum()) - 1}]
        for idx, cap in self.groups:
            cons.append({"type": "ineq", "fun": lambda w, i=idx, c=cap: c - float(w[i].sum())})
        return bounds, cons


def _clean(w: Arr) -> Arr:
    w = np.clip(w, 0, None)
    w[w < 1e-6] = 0.0
    return w / w.sum()


def _solve(fun: object, x0: Arr, cons: Constraints, jac: object = None) -> Arr:
    bounds, c = cons.scipy()
    start = project(x0, cons) if not cons.satisfied(x0) else x0
    res = minimize(
        fun,
        start,
        jac=jac,
        method="SLSQP",
        bounds=bounds,
        constraints=c,
        options={"maxiter": 500, "ftol": 1e-12},
    )
    w = _clean(np.asarray(res.x, dtype=np.float64))
    if not cons.satisfied(w):
        raise ValueError(f"ottimizzazione non riuscita: {res.message}")
    return w


def project(target: Arr, cons: Constraints) -> Arr:
    """Pesi ammissibili piu' vicini a ``target`` (distanza euclidea)."""
    t = np.asarray(target, dtype=np.float64)
    t = t / t.sum()
    if cons.satisfied(t):
        return t
    bounds, c = cons.scipy()
    x0 = np.minimum(cons.caps, 1 / cons.n)
    x0 = x0 / x0.sum()
    res = minimize(
        lambda w: float(np.sum((w - t) ** 2)),
        x0,
        jac=lambda w: 2 * (w - t),
        method="SLSQP",
        bounds=bounds,
        constraints=c,
        options={"maxiter": 500, "ftol": 1e-14},
    )
    w = _clean(np.asarray(res.x, dtype=np.float64))
    if not cons.satisfied(w):
        raise ValueError(f"vincoli non rispettabili: {res.message}")
    return w


def equal_weight(cons: Constraints) -> Arr:
    return project(np.ones(cons.n) / cons.n, cons)


def inverse_volatility(cov: Arr, cons: Constraints) -> Arr:
    vol = np.sqrt(np.diag(cov))
    if (vol <= 0).any():
        raise ValueError("un titolo ha volatilita' zero")
    return project(1 / vol, cons)


def min_variance(cov: Arr, cons: Constraints) -> Arr:
    c = cov * SCALE
    return _solve(lambda w: float(w @ c @ w), np.ones(cons.n) / cons.n, cons, lambda w: 2 * c @ w)


def risk_shares(w: Arr, cov: Arr) -> Arr:
    """Quota di ogni titolo nella volatilita' (Euler), somma 1."""
    var = float(w @ cov @ w)
    out = w * (cov @ w) / var if var > 0 else np.zeros_like(w)
    return np.asarray(out, dtype=np.float64)


def _spinu(cov: Arr) -> Arr:
    n = len(cov)
    c = cov * SCALE
    b = np.ones(n) / n
    res = minimize(
        lambda y: 0.5 * float(y @ c @ y) - float(b @ np.log(y)),
        np.ones(n) / np.sqrt(np.diag(c)),
        jac=lambda y: c @ y - b / y,
        method="L-BFGS-B",
        bounds=[(1e-10, None)] * n,
    )
    y = np.asarray(res.x, dtype=np.float64)
    return np.asarray(y / y.sum(), dtype=np.float64)


def risk_parity(cov: Arr, cons: Constraints) -> Arr:
    w = _spinu(cov)
    if cons.satisfied(w):
        return w
    n = cons.n
    c = cov * SCALE

    def obj(x: Arr) -> float:
        var = float(x @ c @ x)
        return float(np.sum((x * (c @ x) / var - 1 / n) ** 2)) if var > 0 else 1.0

    return _solve(obj, w, cons)


def max_sharpe(cov: Arr, mu: Arr, rf: float, cons: Constraints) -> Arr:
    """``mu`` e ``rf`` nella stessa unita' di tempo della covarianza."""
    if float(mu.max()) <= rf:
        raise ValueError("nessun rendimento atteso supera il tasso privo di rischio")

    def obj(x: Arr) -> float:
        sd = float(np.sqrt(x @ cov @ x))
        return -(float(x @ mu) - rf) / sd if sd > 0 else 0.0

    return _solve(obj, min_variance(cov, cons), cons)


def herfindahl(w: Sequence[float] | Arr) -> float:
    a = np.asarray(w, dtype=np.float64)
    s = a.sum()
    return float(np.sum((a / s) ** 2)) if s > 0 else 0.0
