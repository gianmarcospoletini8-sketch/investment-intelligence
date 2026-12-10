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
