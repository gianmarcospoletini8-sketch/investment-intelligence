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
from scipy.stats import spearmanr

from iip.engines.backtest.overfit import deflated_sharpe, per_period_sharpe
from iip.engines.decision.simulation import SimResult

MIN_MONTHS = 24
REFERENCE_PREFIXES = ("indice_", "etf_", "pesi_uguali", "classico_")  # confronti, non prove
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


MIN_TRIALS_OOS = 5
TOP_OOS = 5


def out_of_sample(results: Sequence[SimResult], reference_key: str) -> dict[str, Any] | None:
    """Prova su dati mai visti (ADR 0043): si sceglie la combinazione migliore guardando solo
    la prima meta' del periodo e la si giudica sulla seconda, che nella scelta non ha pesato.

    Riporta la scelta e le prime cinque della prima meta' con il loro rendimento e la loro
    posizione nella seconda, il confronto con l'S&P 500 nella seconda meta' e la
    correlazione di rango tra le due meta' (vicina a zero = la classifica non si ripete)."""
    ref = next((r for r in results if r.key == reference_key), None)
    if ref is None or len(ref.half_returns) != 2 or ref.half_returns[1] is None:
        return None
    ref_second = ref.half_returns[1]
    rows = [
        (r.key, r.half_returns[0], r.half_returns[1])
        for r in results
        if is_trial(r.key)
        and len(r.half_returns) == 2
        and r.half_returns[0] is not None
        and r.half_returns[1] is not None
    ]
    if len(rows) < MIN_TRIALS_OOS:
        return None
    first = {k: a for k, a, _ in rows if a is not None}
    second = {k: b for k, _, b in rows if b is not None}
    by_first = sorted(first, key=lambda k: first[k], reverse=True)
    by_second = sorted(second, key=lambda k: second[k], reverse=True)
    pos = {k: i + 1 for i, k in enumerate(by_second)}
    corr = spearmanr([first[k] for k in by_first], [second[k] for k in by_first])
    rho = float(corr.statistic) if corr.statistic == corr.statistic else None
    top = [
        {
            "chiave": k,
            "prima_meta": first[k],
            "seconda_meta": second[k],
            "posto_seconda_meta": pos[k],
            "batte_indice_seconda_meta": second[k] > ref_second,
        }
        for k in by_first[:TOP_OOS]
    ]
    mid = (len(ref.points) - 1) // 2
    chosen = top[0]
    return {
        "periodo_scelta": [ref.points[0].as_of.isoformat(), ref.points[mid].as_of.isoformat()],
        "periodo_giudizio": [ref.points[mid].as_of.isoformat(), ref.points[-1].as_of.isoformat()],
        "combinazioni": len(rows),
        "scelta": chosen["chiave"],
        "scelta_seconda_meta": chosen["seconda_meta"],
        "indice_seconda_meta": ref_second,
        "scelta_batte_indice": chosen["batte_indice_seconda_meta"],
        "scelta_posto": chosen["posto_seconda_meta"],
        "prime_cinque": top,
        "prime_cinque_battono_indice": sum(t["batte_indice_seconda_meta"] for t in top),
        "mediana_seconda_meta": float(np.median(list(second.values()))),
        "correlazione_di_rango": rho,
    }


PATHS = 2000
BLOCK = 12  # mesi per blocco: tiene insieme le fasi di mercato
WINDOW = 36  # "tre anni di fila"
MAX_DISTRIBUTIONS = 18


def _block_index(t: int, n: int, rng: np.random.Generator) -> np.ndarray:
    blocks = -(-t // BLOCK)
    starts = rng.integers(0, t, size=(n, blocks))
    idx = (starts[:, :, None] + np.arange(BLOCK)[None, None, :]) % t
    out: np.ndarray = idx.reshape(n, blocks * BLOCK)[:, :t]
    return out


def _annual(r: np.ndarray, months: int) -> np.ndarray:
    out: np.ndarray = np.exp(np.log1p(r).sum(axis=-1) * 12 / months) - 1
    return out


def outcome_distribution(
    results: Sequence[SimResult],
    reference_key: str,
    keys: Sequence[str],
    paths: int = PATHS,
    seed: int = 20261212,
) -> dict[str, Any] | None:
    """Distribuzione dei risultati possibili (ADR 0044): i mesi della storia rimescolati a
    blocchi di 12 (circolari), **gli stessi mesi per la combinazione e per l'S&P 500**, cosi'
    resta il legame tra i due. Per ogni combinazione: rendimento annuo e vantaggio annuo
    sull'indice ai percentili 5, 50 e 95, probabilita' di finire sotto l'indice e
    probabilita' di attraversare almeno tre anni di fila sotto l'indice; per confronto la
    quota di finestre di tre anni sotto l'indice nella storia vera."""
    ref = next((r for r in results if r.key == reference_key), None)
    if ref is None:
        return None
    ref_m = _monthly(ref)
    rng = np.random.default_rng(seed)
    rows: dict[str, dict[str, Any]] = {}
    for r in results:
        if r.key not in keys:
            continue
        m = _monthly(r)
        common = sorted(set(m) & set(ref_m))
        t = len(common)
        if t < MIN_MONTHS:
            continue
        s = np.array([m[d] for d in common], dtype=np.float64)
        b = np.array([ref_m[d] for d in common], dtype=np.float64)
        idx = _block_index(t, paths, rng)
        sp, bp = s[idx], b[idx]
        ann_s, ann_b = _annual(sp, t), _annual(bp, t)
        excess = ann_s - ann_b
        row: dict[str, Any] = {
            "mesi": t,
            "rendimento_annuo": _pcts(ann_s),
            "vantaggio_annuo": _pcts(excess),
            "prob_sotto_indice_alla_fine": float(np.mean(excess < 0)),
            "prob_perdita_alla_fine": float(np.mean(ann_s < 0)),
            "prob_tre_anni_sotto_indice": None,
            "storia_finestre_tre_anni_sotto": None,
        }
        if t >= WINDOW + 12:
            gap = np.log1p(sp) - np.log1p(bp)
            cum = np.concatenate([np.zeros((paths, 1)), np.cumsum(gap, axis=1)], axis=1)
            roll = cum[:, WINDOW:] - cum[:, :-WINDOW]
            row["prob_tre_anni_sotto_indice"] = float(np.mean(roll.min(axis=1) < 0))
            real = np.concatenate([[0.0], np.cumsum(np.log1p(s) - np.log1p(b))])
            real_roll = real[WINDOW:] - real[:-WINDOW]
            row["storia_finestre_tre_anni_sotto"] = float(np.mean(real_roll < 0))
        rows[r.key] = row
    if not rows:
        return None
    return {
        "riferimento": reference_key,
        "percorsi": paths,
        "blocco_mesi": BLOCK,
        "finestra_mesi": WINDOW,
        "per_combinazione": rows,
    }


def _pcts(x: np.ndarray) -> dict[str, float]:
    p5, p50, p95 = np.percentile(x, [5, 50, 95])
    return {"p5": float(p5), "p50": float(p50), "p95": float(p95)}


def distribution_keys(results: Sequence[SimResult], top: int = 5) -> list[str]:
    """Le combinazioni da rimescolare: tutte le strategie a pesi, le migliori ``top`` per
    rendimento annuo tra le altre prove e gli indici di riferimento diversi dall'S&P 500."""
    trials = [r for r in results if is_trial(r.key)]
    strategies = [r.key for r in trials if r.key.startswith("strategia_")]
    others = sorted(
        (r for r in trials if not r.key.startswith("strategia_") and r.annual_return is not None),
        key=lambda r: r.annual_return or 0.0,
        reverse=True,
    )
    refs = [r.key for r in results if r.key.startswith("indice_") and r.key != "indice_SPY"]
    classics = [r.key for r in results if r.key.startswith("classico_")]
    keys = strategies + [r.key for r in others[:top]] + refs + classics + ["pesi_uguali"]
    return keys[:MAX_DISTRIBUTIONS]
