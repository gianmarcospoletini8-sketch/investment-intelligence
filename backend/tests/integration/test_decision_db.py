"""Schede decisionali sul database: calcolo, salvataggio solo se cambia, storico (ADR 0025)."""

from __future__ import annotations

from datetime import timedelta

import pytest

from iip.analysis.decision import card_history, latest_cards, run_decisions
from iip.core.watchlist import WatchedInstrument, Watchlist
from iip.db.repository import Repository
from tests.integration.conftest import URL  # noqa: F401
from tests.integration.test_screener_db import screened  # noqa: F401
from tests.integration.test_valuation_db import AS_OF, loaded  # noqa: F401
from tests.unit.engines_helpers import US

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not URL, reason="IIP_TEST_DATABASE_URL non impostata"),
]

WL = Watchlist(
    instruments=[
        WatchedInstrument(id="EXMPL", currency="USD", sources={"tiingo": "EXMPL"}, subject=US,
                          benchmark="BENCH", sector="Industria"),
        WatchedInstrument(id="BENCH", currency="USD", sources={"tiingo": "BENCH"}),
        WatchedInstrument(id="NOSUB", currency="USD", sources={"tiingo": "NOSUB"}),
    ]
)  # fmt: skip


def test_cards_saved_and_history(screened: Repository) -> None:  # noqa: F811
    out = run_decisions(screened, WL, AS_OF, lambda: AS_OF)
    cards = {c["id"]: c for c in out["schede"]}
    assert set(cards) == {"EXMPL", "NOSUB"}  # il benchmark non e' un titolo da giudicare
    ex = cards["EXMPL"]
    assert ex["method"] == "dcf" and ex["values"]["base"] > 0
    assert ex["entry_price"] == pytest.approx(ex["values"]["base"] * (1 - ex["margin_of_safety"]))
    assert ex["zone"] is not None and ex["valutazione_calc_run_id"]
    assert any("concorrente" in n for n in ex["method_notes"])
    assert ex["facts"]["volatilita_1a"] is not None and ex["facts"]["wacc"] is not None
    assert ex["ingresso_quotazione"] == pytest.approx(ex["entry_price"])  # stessa valuta
    no = cards["NOSUB"]
    assert no["judgment"] == "Non valutabile" and no["reasons"]
    assert out["schede_salvate"] == 2 and out["calc_run_id"]

    # stessi dati: nessuna nuova scheda
    again = run_decisions(screened, WL, AS_OF, lambda: AS_OF)
    assert again["schede_salvate"] == 0

    # ERP diverso: cambia il valore Base, nuova scheda e scomposizione nel WACC
    later = AS_OF + timedelta(hours=1)
    third = run_decisions(
        screened, WL, later, lambda: later, equity_risk_premium=0.06, ids=["EXMPL"]
    )
    assert third["schede_salvate"] == 1 and [c["id"] for c in third["schede"]] == ["EXMPL"]
    hist = card_history(screened, "EXMPL")
    assert len(hist["punti"]) == 2
    change = hist["cambiamenti_valore"][-1]
    assert change["valore_dopo"] < change["valore_prima"]
    contrib = {c["step"]: c["change"] for c in change["contributi"]}
    assert contrib["wacc"] < 0
    assert sum(contrib.values()) == pytest.approx(change["valore_dopo"] - change["valore_prima"])

    latest = latest_cards(screened)
    assert {c["id"] for c in latest["schede"]} == {"EXMPL", "NOSUB"}
    ex_latest = next(c for c in latest["schede"] if c["id"] == "EXMPL")
    assert ex_latest["values"]["base"] == pytest.approx(third["schede"][0]["values"]["base"])
    before = latest_cards(screened, AS_OF)
    ex_before = next(c for c in before["schede"] if c["id"] == "EXMPL")
    assert ex_before["values"]["base"] == pytest.approx(ex["values"]["base"])
    with pytest.raises(ValueError, match="watchlist"):
        run_decisions(screened, WL, AS_OF, lambda: AS_OF, ids=["ZZZ"])
