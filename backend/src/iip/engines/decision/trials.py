"""Contatore delle prove della taratura e Sharpe "sgonfiato" (ADR 0043). Funzioni pure.

Piu' combinazioni si provano (segnali x regole di vendita x modi per i soldi non usati,
strategie a pesi, varianti del modello ETF, e in ogni taratura rifatta con regole nuove),
piu' e' facile che la migliore batta l'indice per fortuna. Per ogni combinazione:

- rendimenti mensili **in eccesso** sull'S&P 500 comprato e tenuto (la domanda e' "batte
  l'indice?", non "guadagna?");
- Sharpe dell'eccesso (information ratio) e **Sharpe deflazionato** di Bailey e Lopez de
  Prado (2014): probabilita' che l'eccesso vero sia sopra la soglia che il migliore di N
  prove raggiungerebbe per puro caso, con N = tutte le prove registrate finora (anche nelle
  tarature precedenti) e la varianza degli Sharpe delle prove di questa taratura;
- la stessa probabilita' rispetto a zero, senza correzione, per confronto.

Sopra 0,95 il vantaggio regge alla correzione; sotto 0,5 e' compatibile con la fortuna.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import numpy as np

from iip.engines.backtest.overfit import deflated_sharpe, per_period_sharpe
from iip.engines.decision.simulation import SimResult

MIN_MONTHS = 24
REFERENCE_PREFIXES = ("indice_", "etf_", "pesi_uguali")  # confronti, non prove
STRONG = 0.95


def is_trial(key: str) -> bool:
    return not key.startswith(REFERENCE_PREFIXES)


def _monthly(r: SimResult) -> dict[Any, float]:
    out = {}
    for a, b in zip(r.points, r.points[1:], strict=False):
        if a.value > 0:
            out[b.as_of] = b.value / a.value - 1
    return out


def trial_report(
    results: Sequence[SimResult], reference_key: str, previous_trials: int = 0
) -> dict[str, Any] | None:
    """``previous_trials``: prove registrate nelle tarature precedenti e non ripetute qui."""
    ref = next((r for r in results if r.key == reference_key), None)
    if ref is None:
        return None
    ref_m = _monthly(ref)
    excess: dict[str, np.ndarray] = {}
    for r in results:
        if not is_trial(r.key):
            continue
        m = _monthly(r)
        common = sorted(set(m) & set(ref_m))
        if len(common) >= MIN_MONTHS:
            excess[r.key] = np.array([m[d] - ref_m[d] for d in common], dtype=np.float64)
    if not excess:
        return None
    sharpes = np.array([per_period_sharpe(x) for x in excess.values()], dtype=np.float64)
    total = len(excess) + previous_trials
    rows = {}
    for key, x in excess.items():
        ds = deflated_sharpe(x, sharpes, total, periods_per_year=12)
        rows[key] = {
            "sharpe_eccesso_annuo": ds.sharpe_annual,
            "soglia_annua": ds.threshold_annual,
            "probabilita": ds.probability,
            "probabilita_senza_correzione": ds.probabilistic_vs_zero,
            "mesi": ds.observations,
        }
    best = max(rows, key=lambda k: rows[k]["sharpe_eccesso_annuo"])
    return {
        "riferimento": reference_key,
        "prove_totali": total,
        "prove_in_questa_taratura": len(excess),
        "prove_precedenti": previous_trials,
        "migliore": best,
        "migliore_regge": rows[best]["probabilita"] >= STRONG,
        "per_combinazione": rows,
    }
