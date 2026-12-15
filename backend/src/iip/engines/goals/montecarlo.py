"""Simulatore di obiettivi (ADR 0040). Motore puro.

Domanda: con questo capitale iniziale e questo versamento mensile, che probabilita' ho
di avere almeno X euro (di oggi) tra N anni?

Metodo: **bootstrap a blocchi** dei rendimenti mensili storici in euro (blocchi di 12
mesi, per tenere insieme le fasi di mercato e la loro durata), senza ipotesi di
normalita'. Perche' 10 anni di storia recente (quasi solo rialzi) non diventino una
promessa, si fa anche una variante **prudente**: stessi movimenti, ma il rendimento medio
riportato all'ipotesi scritta dall'utente (predefinita 5% annuo nominale). Costi annui
(TER) e bollo tolti ogni mese, inflazione ipotizzata per esprimere l'obiettivo in euro di
oggi, imposta del 26% sul guadagno alla fine.
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
from pydantic import BaseModel, ConfigDict, Field

MODEL_VERSION = "1.0"
PERCENTILES = (5, 25, 50, 75, 95)


class GoalSpec(BaseModel):
    model_config = ConfigDict(frozen=True)

    initial_eur: float = Field(default=0.0, ge=0)
    monthly_eur: float = Field(default=0.0, ge=0)
    years: int = Field(ge=1, le=50)
    target_eur: float = Field(gt=0)  # in euro di oggi
    inflation: float = Field(default=0.02, ge=-0.02, le=0.2)  # ipotesi
    annual_costs: float = Field(default=0.002, ge=0, le=0.05)  # TER + altri costi
    stamp_duty: float = Field(default=0.002, ge=0, le=0.01)
    tax_rate: float = Field(default=0.26, ge=0, le=0.5)
    prudent_return: float = Field(default=0.05, ge=-0.05, le=0.15)  # ipotesi, nominale annua
    block_months: int = Field(default=12, ge=1, le=60)
    simulations: int = Field(default=10_000, ge=500, le=50_000)
    seed: int = 2026


class GoalOutcome(BaseModel):
    model_config = ConfigDict(frozen=True)

    variant: str  # storico / prudente
    mean_annual_return: float  # media dei rendimenti usati (prima dei costi)
    probability: float
    final_real_percentiles: dict[int, float]  # in euro di oggi, dopo imposte e costi
    path_real_percentiles: list[dict[str, float]]  # per anno
    invested_eur: float
    shortfall_median_eur: float | None  # quanto manca, nella mediana dei casi falliti
    monthly_for_80: float | None  # versamento mensile per l'80% di probabilita'
    model_version: str = MODEL_VERSION


def _paths(r: np.ndarray, months: int, block: int, n: int, rng: np.random.Generator) -> np.ndarray:
    """``n`` sequenze di ``months`` rendimenti, ricucendo blocchi consecutivi (circolari)."""
    blocks = -(-months // block)
    starts = rng.integers(0, len(r), size=(n, blocks))
    idx = (starts[:, :, None] + np.arange(block)[None, None, :]) % len(r)
    out: np.ndarray = r[idx.reshape(n, blocks * block)[:, :months]]
    return out


def _finals(paths: np.ndarray, spec: GoalSpec, monthly: float) -> tuple[np.ndarray, np.ndarray]:
    """Valori reali (euro di oggi) dopo costi, imposta finale e inflazione: fine e per anno."""
    n, months = paths.shape
    drag = (1 - spec.annual_costs - spec.stamp_duty) ** (1 / 12)
    infl = (1 + spec.inflation) ** (1 / 12)
    value = np.full(n, spec.initial_eur, dtype=float)
    yearly = []
    for t in range(months):
        value = value * (1 + paths[:, t]) * drag + monthly
        if (t + 1) % 12 == 0:
            yearly.append(value / infl ** (t + 1))
    invested = spec.initial_eur + monthly * months
    gain = np.maximum(value - invested, 0.0)
    after_tax = value - gain * spec.tax_rate
    real = after_tax / infl**months
    return real, np.array(yearly).T if yearly else np.zeros((n, 0))


def simulate_goal(
    monthly_returns: Sequence[float], spec: GoalSpec, variant: str = "storico"
) -> GoalOutcome:
    r = np.asarray(monthly_returns, dtype=float)
    if len(r) < 24:
        raise ValueError("servono almeno 24 rendimenti mensili per il bootstrap")
    if variant == "prudente":
        hist_mean = (1 + r).prod() ** (12 / len(r)) - 1
        r = (1 + r) * ((1 + spec.prudent_return) / (1 + hist_mean)) ** (1 / 12) - 1
    rng = np.random.default_rng(spec.seed)
    months = spec.years * 12
    paths = _paths(r, months, spec.block_months, spec.simulations, rng)
    real, yearly = _finals(paths, spec, spec.monthly_eur)
    prob = float((real >= spec.target_eur).mean())
    fails = real[real < spec.target_eur]
    path_pct = [
        {
            "anno": float(y + 1),
            **{f"p{p}": float(np.percentile(yearly[:, y], p)) for p in PERCENTILES},
        }
        for y in range(yearly.shape[1])
    ]
    return GoalOutcome(
        variant=variant,
        mean_annual_return=float((1 + r).prod() ** (12 / len(r)) - 1),
        probability=prob,
        final_real_percentiles={p: float(np.percentile(real, p)) for p in PERCENTILES},
        path_real_percentiles=path_pct,
        invested_eur=spec.initial_eur + spec.monthly_eur * months,
        shortfall_median_eur=float(spec.target_eur - np.median(fails)) if len(fails) else None,
        monthly_for_80=_monthly_for(paths, spec, 0.80),
    )


def _monthly_for(paths: np.ndarray, spec: GoalSpec, prob: float) -> float | None:
    """Versamento mensile minimo per arrivare all'obiettivo con probabilita' ``prob``
    (stesse sequenze di rendimenti, ricerca per bisezione)."""
    lo, hi = 0.0, max(spec.target_eur / (spec.years * 12) * 3, 1.0)
    if float((_finals(paths, spec, hi)[0] >= spec.target_eur).mean()) < prob:
        return None
    if float((_finals(paths, spec, lo)[0] >= spec.target_eur).mean()) >= prob:
        return 0.0
    for _ in range(30):
        mid = (lo + hi) / 2
        if float((_finals(paths, spec, mid)[0] >= spec.target_eur).mean()) >= prob:
            hi = mid
        else:
            lo = mid
        if hi - lo < 1.0:
            break
    return hi
