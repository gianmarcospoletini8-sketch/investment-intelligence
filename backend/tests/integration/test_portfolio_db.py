"""Portafoglio letto dal database e registrato in calc_run (Fase 4.1, ADR 0019)."""

from __future__ import annotations

import json

import pytest

from iip.analysis import portfolio
from iip.core.watchlist import Watchlist
from iip.db.repository import Repository
from iip.engines.portfolio.spec import PortfolioSpec
from tests.integration.conftest import URL  # noqa: F401
from tests.integration.test_backtest_db import AS_OF, _now, loaded  # noqa: F401

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not URL, reason="IIP_TEST_DATABASE_URL non impostata"),
]


def test_portfolio_registered_with_exposures(loaded: tuple[Repository, Watchlist]) -> None:  # noqa: F811
    repo, wl = loaded
    spec = PortfolioSpec.model_validate(
        {
            "nome": "integrazione",
            "dal": "2024-01-02",
            "pesi": {"A": 0.3, "B": 0.3, "D": 0.3},
            "benchmark": {"C": 1.0},
            "tasse_plusvalenze": True,
            "versamenti": {"2024-06-15": 2000, "2025-01-10": -1000},
        }
    )
    out = portfolio.run(repo, wl, spec, AS_OF, _now)
    by = {h["instrument"]: h for h in out["holdings"]}
    # D esce dal listino a luglio 2025: liquidato, nessuna posizione a fine periodo
    assert by["D"]["weight"] == 0
    assert out["exits"] and out["exits"][0]["titolo"] == "D"
    assert by["A"]["weight"] > 0 and by["A"]["source"] == "tiingo"
    assert out["benchmark"] is not None
    assert sum(out["exposures"]["valuta"].values()) == pytest.approx(1.0, abs=1e-6)
    assert out["confidence"] is not None
    json.dumps(out, allow_nan=False)  # serializzabile per l'API, senza NaN
    risk = out["risk"]
    assert risk is not None, out["risk_reason"]
    assert {m["method"] for m in risk["measures"]} == {"storico", "normale", "ewma"}
    assert risk["backtest"] is not None and risk["backtest"]["days"] > 0
    stress = out["stress"]
    assert stress is not None, out["stress_reason"]
    kinds = {s["kind"] for s in stress["scenarios"]}
    assert {"storico", "mercato", "cambio"} <= kinds
    assert stress["concentration"]["positions"] == 2
    assert sum(out["exposures"]["paese"].values()) == pytest.approx(1.0, abs=1e-6)
    cons = out["costruzione"]
    assert cons is not None, out["costruzione_reason"]
    methods = {p["method"] for p in cons["proposals"]}
    assert {"attuale", "pesi_uguali", "varianza_minima", "parita_rischio"} <= methods
    attr = out["attribuzione"]
    assert attr is not None, out["attribuzione_reason"]
    assert len(attr["performance"]["flows"]) == 2
    assert attr["performance"]["mwr_annual"] is not None
    b = attr["brinson"]
    assert b is not None
    active = b["portfolio_return"] - b["benchmark_return"]
    assert b["allocation"] + b["selection"] + b["interaction"] == pytest.approx(active, abs=1e-9)
    saved = repo.calc_run(out["calc_run_id"])
    assert saved is not None and saved.model_name == "portafoglio"
    assert saved.params["specifica"]["pesi"]["A"] == 0.3


def test_portfolio_rejects_unknown_instrument(loaded: tuple[Repository, Watchlist]) -> None:  # noqa: F811
    repo, wl = loaded
    spec = PortfolioSpec.model_validate({"nome": "x", "dal": "2024-01-02", "pesi": {"Z": 1.0}})
    with pytest.raises(ValueError, match="non nella watchlist"):
        portfolio.run(repo, wl, spec, AS_OF, _now)
