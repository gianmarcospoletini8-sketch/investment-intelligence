"""Quanto ci si puo' fidare del migliore tra molti backtest (METHODOLOGY sezione 9).

- Sharpe probabilistico e deflazionato: Bailey e Lopez de Prado, "The Deflated Sharpe
  Ratio", Journal of Portfolio Management (2014). Probabilita' che lo Sharpe vero sia
  sopra la soglia SR0 che il migliore di N prove raggiungerebbe per puro caso.
- Probabilita' di sovradattamento (PBO) con la validazione combinatoria simmetrica (CSCV):
  Bailey, Borwein, Lopez de Prado e Zhu, "The Probability of Backtest Overfitting",
  Journal of Computational Finance (2017). Quota di divisioni del periodo in cui la
  configurazione migliore nella meta' di stima finisce sotto la mediana nell'altra meta'.

Sharpe qui sono per periodo (giornalieri), non annualizzati, come negli articoli.
"""

from __future__ import annotations

import math
from itertools import combinations

import numpy as np
from numpy.typing import NDArray
from pydantic import BaseModel, ConfigDict
from scipy.stats import norm

EULER_GAMMA = 0.5772156649015329
CSCV_BLOCKS = 16  # S nell'articolo: C(16, 8) = 12.870 divisioni


def per_period_sharpe(r: NDArray[np.float64]) -> float:
    sd = float(np.std(r, ddof=1))
    return float(np.mean(r)) / sd if sd > 0 else 0.0


def expected_max_sharpe(n_trials: int, var_sharpe: float) -> float:
    """SR0: massimo atteso di N Sharpe indipendenti con varianza ``var_sharpe`` e media zero
    (eq. 6 dell'articolo, approssimazione con la costante di Eulero-Mascheroni)."""
    if n_trials <= 1 or var_sharpe <= 0:
        return 0.0
    z1 = norm.ppf(1 - 1 / n_trials)
    z2 = norm.ppf(1 - 1 / (n_trials * math.e))
    return float(math.sqrt(var_sharpe) * ((1 - EULER_GAMMA) * z1 + EULER_GAMMA * z2))


def probabilistic_sharpe(sr: float, sr0: float, n_obs: int, skew: float, kurtosis: float) -> float:
    """P(SR vero > sr0) dato lo Sharpe osservato ``sr`` su ``n_obs`` rendimenti, con
    asimmetria e curtosi (non in eccesso) dei rendimenti (Bailey e Lopez de Prado 2012)."""
    denom = 1 - skew * sr + (kurtosis - 1) / 4 * sr**2
    if n_obs < 2 or denom <= 0:
        return float("nan")
    return float(norm.cdf((sr - sr0) * math.sqrt(n_obs - 1) / math.sqrt(denom)))


class DeflatedSharpe(BaseModel):
    model_config = ConfigDict(frozen=True)

    sharpe_per_period: float
    sharpe_annual: float
    trials: int
    trials_in_this_run: int
    sharpe_variance_across_trials: float
    threshold_per_period: float  # SR0
    threshold_annual: float
    probability: float  # Sharpe deflazionato: P(SR vero > SR0)
    probabilistic_vs_zero: float  # PSR rispetto a zero, senza correzione per le prove
    observations: int


def deflated_sharpe(
    returns: NDArray[np.float64],
    trial_sharpes: NDArray[np.float64],
    total_trials: int | None = None,
    periods_per_year: int = 252,
) -> DeflatedSharpe:
    """``returns``: rendimenti della strategia scelta; ``trial_sharpes``: Sharpe per periodo
    di tutte le configurazioni di cui si conoscono i rendimenti; ``total_trials``: tutte le
    prove registrate per lo stesso studio (anche in esecuzioni precedenti), se maggiore."""
    r = np.asarray(returns, dtype=np.float64)
    n = len(r)
    sr = per_period_sharpe(r)
    c = r - r.mean()
    m2 = float(np.mean(c**2))
    skew = float(np.mean(c**3) / m2**1.5) if m2 > 0 else 0.0
    kurt = float(np.mean(c**4) / m2**2) if m2 > 0 else 3.0
    k = len(trial_sharpes)
    trials = max(k, total_trials or 0, 1)
    var = float(np.var(trial_sharpes, ddof=1)) if k > 1 else 0.0
    sr0 = expected_max_sharpe(trials, var)
    ann = math.sqrt(periods_per_year)
    return DeflatedSharpe(
        sharpe_per_period=sr,
        sharpe_annual=sr * ann,
        trials=trials,
        trials_in_this_run=k,
        sharpe_variance_across_trials=var,
        threshold_per_period=sr0,
        threshold_annual=sr0 * ann,
        probability=probabilistic_sharpe(sr, sr0, n, skew, kurt),
        probabilistic_vs_zero=probabilistic_sharpe(sr, 0.0, n, skew, kurt),
        observations=n,
    )


class Pbo(BaseModel):
    model_config = ConfigDict(frozen=True)

    probability: float  # quota di divisioni con logit <= 0
    splits: int
    blocks: int
    median_logit: float
    # Quota di divisioni in cui la migliore in stima ha Sharpe negativo fuori stima.
    oos_loss_probability: float


def pbo_cscv(matrix: NDArray[np.float64], blocks: int = CSCV_BLOCKS) -> Pbo:
    """``matrix``: rendimenti T x N (righe = giorni comuni, colonne = configurazioni).
    Il periodo si divide in ``blocks`` blocchi contigui; per ogni scelta di meta' dei
    blocchi come stima, si prende la migliore configurazione in stima e se ne misura il
    rango relativo omega nell'altra meta'; logit = ln(omega / (1 - omega))."""
    m = np.asarray(matrix, dtype=np.float64)
    t, n = m.shape
    if n < 2:
        raise ValueError("servono almeno 2 configurazioni per stimare il sovradattamento")
    if blocks % 2 or t < 2 * blocks:
        raise ValueError(f"servono un numero pari di blocchi e almeno {2 * blocks} giorni")
    edges = np.linspace(0, t, blocks + 1).astype(int)
    cnt = np.array([edges[i + 1] - edges[i] for i in range(blocks)], dtype=np.float64)
    s1 = np.array([m[edges[i] : edges[i + 1]].sum(axis=0) for i in range(blocks)])
    s2 = np.array([(m[edges[i] : edges[i + 1]] ** 2).sum(axis=0) for i in range(blocks)])
    combos = list(combinations(range(blocks), blocks // 2))
    ind = np.zeros((len(combos), blocks))
    for j, c in enumerate(combos):
        ind[j, list(c)] = 1.0

    def sharpe(sel: NDArray[np.float64]) -> NDArray[np.float64]:
        nn = sel @ cnt
        mean = (sel @ s1) / nn[:, None]
        var = (sel @ s2) / nn[:, None] - mean**2
        var = var * nn[:, None] / (nn[:, None] - 1)
        sd = np.sqrt(np.clip(var, 0, None))
        with np.errstate(divide="ignore", invalid="ignore"):
            out = np.where(sd > 0, mean / sd, 0.0)
        return np.asarray(out, dtype=np.float64)

    is_sr = sharpe(ind)
    oos_sr = sharpe(1 - ind)
    best = np.argmax(is_sr, axis=1)
    rows = np.arange(len(combos))
    best_oos = oos_sr[rows, best]
    # rango (1 = peggiore) della migliore in stima tra le N fuori stima; a parita' si usa
    # il rango medio, cosi' configurazioni identiche non contano come sconfitte
    less = (oos_sr < best_oos[:, None]).sum(axis=1)
    ties = (oos_sr == best_oos[:, None]).sum(axis=1)  # include la configurazione stessa
    rank = less + (ties + 1) / 2
    omega = rank / (n + 1)
    logit = np.log(omega / (1 - omega))
    return Pbo(
        probability=float(np.mean(logit < 0) + 0.5 * np.mean(logit == 0)),
        splits=len(combos),
        blocks=blocks,
        median_logit=float(np.median(logit)),
        oos_loss_probability=float(np.mean(best_oos < 0)),
    )
