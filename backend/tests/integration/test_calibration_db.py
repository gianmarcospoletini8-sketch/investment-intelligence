"""Taratura storica sul database: nulla del passato resta salvato (ADR 0031)."""

from __future__ import annotations

import pytest
from sqlalchemy import func, select

from iip.analysis.calibration import latest_calibration, run_calibration
from iip.db.repository import Repository
from iip.db.schema import CalcRun, DecisionSnapshotRow
from tests.integration.conftest import URL  # noqa: F401
from tests.integration.test_decision_db import WL
from tests.integration.test_screener_db import screened  # noqa: F401
from tests.integration.test_valuation_db import AS_OF, loaded  # noqa: F401

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not URL, reason="IIP_TEST_DATABASE_URL non impostata"),
]


def test_calibration_rolls_back_and_saves_one_run(screened: Repository) -> None:  # noqa: F811
    runs_before = screened.s.scalar(select(func.count()).select_from(CalcRun))
    steps: list[tuple[int, int]] = []
    out = run_calibration(screened, WL, lambda: AS_OF, 1, 0.05, lambda i, n: steps.append((i, n)))
    c = out["riepilogo"]
    assert c["months"] + len(out["errori"]) == 12
    assert steps[-1] == (12, 12)
    # schede rigiocate: solo i titoli dell'universo (il benchmark no)
    assert {o["instrument"] for o in out["osservazioni"]} <= {"EXMPL", "NOSUB"}
    assert c["observations"] == len(out["osservazioni"])
    assert len(c["what_if"]) == 5
    sim = out["simulazione"]
    keys = [r["key"] for r in sim["risultati"]]
    assert len(keys) >= 16
    assert keys[0] == "dcf__12_mesi" and keys[15] == "qualita_andamento__protezione"
    assert set(sim["regole_vendita"]) == {"12_mesi", "segnale_spento", "sopra_bull", "protezione"}
    for r in sim["risultati"]:
        assert len(r["points"]) == 12
        assert r["start_value"] <= sim["capitale"] + 1e-6
    # una sola riga nuova in calc_run (la taratura), nessuna scheda salvata
    runs_after = screened.s.scalar(select(func.count()).select_from(CalcRun))
    assert runs_after == runs_before + 1
    assert screened.s.scalar(select(func.count()).select_from(DecisionSnapshotRow)) == 0
    latest = latest_calibration(screened)
    assert latest is not None and latest["calc_run_id"] == out["calc_run_id"]
    # contatore delle prove (ADR 0043): 12 mesi sono pochi per lo Sharpe sgonfiato
    assert sim["prove"] is None
    seen = screened.calibration_trial_keys("taratura")
    assert f"{sim['versione']}:dcf__12_mesi" in seen
    assert f"{sim['versione']}:indice_SPY" in seen or not any("indice_" in k for k in keys)


def test_calibration_with_historical_universe(screened: Repository) -> None:  # noqa: F811
    from datetime import date

    from iip.core.watchlist import Watchlist
    from iip.dal.historical_universe import (
        HistoricalEtf,
        HistoricalPlan,
        HistoricalStock,
        Membership,
    )
    from tests.unit.engines_helpers import US

    # EXMPL non e' nella watchlist: entra dal piano storico, solo da quando e' nell'indice;
    # NOSUB diventa un ETF dell'elenco.
    wl = Watchlist(instruments=[i for i in WL.instruments if i.id == "BENCH"])
    plan = HistoricalPlan(
        stocks=[
            HistoricalStock(
                ticker="EXMPL",
                id="EXMPL",
                status="pronto",
                listed=True,
                cik=US,
                sources={"tiingo": "EXMPL"},
                periods=[Membership(ticker="EXMPL", start=date(2025, 6, 1))],
            ),
            HistoricalStock(
                ticker="GONE",
                id="GONE",
                status="senza_prezzi",
                listed=False,
                periods=[Membership(ticker="GONE", start=date(2020, 1, 1), end=date(2025, 3, 1))],
            ),
        ],
        etfs=["NOSUB"],
    )
    etfs = [HistoricalEtf(id="NOSUB", nome="ETF di prova", categoria="Prova")]
    out = run_calibration(screened, wl, lambda: AS_OF, 1, 0.05, None, None, 10_000.0, (plan, etfs))
    exmpl = sorted(o["as_of"] for o in out["osservazioni"] if o["instrument"] == "EXMPL")
    assert exmpl and exmpl[0] >= "2025-06-30"
    assert all(o["instrument"] != "NOSUB" for o in out["osservazioni"])  # un ETF non e' un titolo
    u = out["universo_storico"]
    assert u["campione"] == 2 and u["stati"] == {"pronto": 1, "senza_prezzi": 1}
    cov = {c["data"]: c for c in u["copertura"]}
    assert cov["2025-01-31"]["esclusi"] == 1 and cov["2025-07-31"]["esclusi"] == 0
    assert u["etf"] == 10  # i 9 ETF del modello piu' quello dell'elenco
    assert "S&P 500" in out["avvertenza"]
    sim = out["simulazione"]
    keys = {r["key"] for r in sim["risultati"]}
    assert {"strategia_momentum", "strategia_rotazione_etf", "strategia_nucleo_momentum"} <= keys
    assert set(sim["strategie"]["etichette"]) >= {"momentum", "qualita_momentum", "multifattore"}
    # libreria "Strategie d'investimento" (ADR 0100): ogni strategia nuova ha la sua riga
    assert {
        "strategia_bassa_volatilita",
        "strategia_tendenza_10_mesi",
        "strategia_momentum_doppio",
        "strategia_difesa_attiva",
        "strategia_bilanciere",
        "strategia_qualita_momentum_soglia",  # strategie 2.2
        "strategia_leva_con_tendenza",
    } <= keys
