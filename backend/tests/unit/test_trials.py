"""Contatore delle prove e Sharpe sgonfiato della taratura (ADR 0043)."""

from __future__ import annotations

from datetime import date

import numpy as np
import pytest

from iip.engines.decision.simulation import SimPoint, SimResult
from iip.engines.decision.trials import is_trial, trial_report


def _result(key: str, monthly: list[float]) -> SimResult:
    v, pts = 10_000.0, []
    for k, r in enumerate([0.0, *monthly]):
        v *= 1 + r
        pts.append(SimPoint(as_of=date(2016 + k // 12, k % 12 + 1, 28), value=v, cash_share=0))
    return SimResult(
        key=key, label=key, start_value=pts[0].value, end_value=v, total_return=0,
        annual_return=None, max_drawdown=0, trades=0, costs_eur=0, avg_cash_share=0,
        points=pts,
    )  # fmt: skip


def test_references_are_not_trials() -> None:
    assert not is_trial("indice_SPY") and not is_trial("etf_pesi_uguali")
    assert not is_trial("pesi_uguali")
    assert is_trial("dcf__protezione__VWRL") and is_trial("strategia_momentum")


def test_more_trials_lower_the_probability() -> None:
    rng = np.random.default_rng(7)
    spy = list(rng.normal(0.01, 0.04, 120))
    sims = [_result("indice_SPY", spy)]
    # una strategia davvero migliore (+0,5% al mese, poco rumore) e 19 casuali
    sims.append(_result("buona", [x + 0.005 + rng.normal(0, 0.005) for x in spy]))
    for i in range(19):
        sims.append(_result(f"caso_{i}", [x + rng.normal(0, 0.02) for x in spy]))
    few = trial_report(sims, "indice_SPY")
    many = trial_report(sims, "indice_SPY", previous_trials=2000)
    assert few is not None and many is not None
    assert few["prove_totali"] == 20 and many["prove_totali"] == 2020
    assert few["migliore"] == "buona" and few["migliore_regge"]
    p_few = few["per_combinazione"]["caso_0"]["probabilita"]
    p_many = many["per_combinazione"]["caso_0"]["probabilita"]
    assert p_many < p_few
    assert (
        many["per_combinazione"]["buona"]["soglia_annua"]
        > few["per_combinazione"]["buona"]["soglia_annua"]
    )


def test_needs_reference_and_history() -> None:
    assert trial_report([_result("a", [0.01] * 30)], "indice_SPY") is None
    short = [_result("indice_SPY", [0.01] * 10), _result("a", [0.02] * 10)]
    assert trial_report(short, "indice_SPY") is None


def _halves(key: str, a: float, b: float) -> SimResult:
    return _result(key, [0.01] * 30).model_copy(update={"half_returns": [a, b]})


def test_out_of_sample_judges_first_half_choice_on_second_half() -> None:
    from iip.engines.decision.trials import out_of_sample

    sims = [_halves("indice_SPY", 0.10, 0.12), _halves("etf_VWRL", 0.5, 0.5)]
    # la migliore della prima meta' (a) crolla nella seconda; e' il classico caso fortunato
    sims += [
        _halves("a", 0.30, 0.02),
        _halves("b", 0.20, 0.15),
        _halves("c", 0.10, 0.13),
        _halves("d", 0.05, 0.20),
        _halves("e", 0.00, 0.25),
    ]
    out = out_of_sample(sims, "indice_SPY")
    assert out is not None
    assert out["combinazioni"] == 5  # gli ETF singoli sono confronti
    assert out["scelta"] == "a" and not out["scelta_batte_indice"]
    assert out["scelta_posto"] == 5
    assert out["prime_cinque_battono_indice"] == 4
    assert out["correlazione_di_rango"] == pytest.approx(-0.9)
    assert out["mediana_seconda_meta"] == 0.15
    assert out_of_sample(sims[:4], "indice_SPY") is None  # troppo poche combinazioni


def test_outcome_distribution_pairs_months_with_index() -> None:
    from iip.engines.decision.trials import distribution_keys, outcome_distribution

    rng = np.random.default_rng(3)
    spy = list(rng.normal(0.008, 0.045, 120))
    sims = [
        _result("indice_SPY", spy),
        _result("indice_VWRL", [x - 0.001 for x in spy]),
        _result("copia", spy),  # identica all'indice: vantaggio sempre zero
        _result("strategia_meglio", [x + 0.004 for x in spy]),
        _result("rumore", [x + rng.normal(0, 0.03) for x in spy]),
    ]
    sims = [r.model_copy(update={"annual_return": 0.1}) for r in sims]
    keys = distribution_keys(sims)
    assert keys[0] == "strategia_meglio" and "indice_VWRL" in keys and "indice_SPY" not in keys
    out = outcome_distribution(sims, "indice_SPY", keys + ["copia"], paths=500)
    assert out is not None
    rows = out["per_combinazione"]
    same = rows["copia"]
    assert same["vantaggio_annuo"]["p5"] == pytest.approx(0, abs=1e-12)
    assert same["prob_sotto_indice_alla_fine"] == 0
    better = rows["strategia_meglio"]
    assert better["prob_sotto_indice_alla_fine"] == 0  # +0,4% ogni mese, gli stessi mesi
    assert better["prob_tre_anni_sotto_indice"] == 0
    assert better["storia_finestre_tre_anni_sotto"] == 0
    noisy = rows["rumore"]
    assert 0 < noisy["prob_tre_anni_sotto_indice"] <= 1
    assert noisy["vantaggio_annuo"]["p5"] < noisy["vantaggio_annuo"]["p95"]
    assert rows["indice_VWRL"]["prob_sotto_indice_alla_fine"] == 1
