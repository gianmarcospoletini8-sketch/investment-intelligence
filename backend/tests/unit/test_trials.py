"""Contatore delle prove e Sharpe sgonfiato della taratura (ADR 0043)."""

from __future__ import annotations

from datetime import date

import numpy as np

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
