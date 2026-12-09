"""Watchlist operativa e checklist sul database (ADR 0026)."""

from __future__ import annotations

from datetime import timedelta

import pytest

from iip.analysis.decision import run_decisions
from iip.analysis.operational import (
    buy_check,
    buy_check_history,
    format_table,
    operational_watchlist,
    set_entry_price,
)
from iip.db.repository import Repository
from iip.engines.decision.operational import Answers, SizingRules
from tests.integration.conftest import URL  # noqa: F401
from tests.integration.test_decision_db import WL
from tests.integration.test_screener_db import screened  # noqa: F401
from tests.integration.test_valuation_db import AS_OF, loaded  # noqa: F401

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not URL, reason="IIP_TEST_DATABASE_URL non impostata"),
]

RULES = SizingRules()


def test_watchlist_entry_and_check(screened: Repository) -> None:  # noqa: F811
    run_decisions(screened, WL, AS_OF, lambda: AS_OF)
    out = operational_watchlist(screened, WL, AS_OF, RULES)
    rows = {r["id"]: r for r in out["titoli"]}
    assert set(rows) == {"EXMPL", "NOSUB"}
    ex = rows["EXMPL"]
    assert ex["computed_entry"] == pytest.approx(ex["entry"]) and ex["entry_source"] == "calcolato"
    assert ex["distance_to_entry"] == pytest.approx(ex["price"] / ex["entry"] - 1)
    assert ex["price_eur"] is not None and ex["sizing"]["shares"] is not None
    assert 0 < ex["sizing"]["weight"] <= RULES.max_stock
    assert ex["evaluable"] == (ex["judgment"] != "Non valutabile")
    assert not rows["NOSUB"]["evaluable"]
    assert "EXMPL" in format_table(out)

    later = AS_OF + timedelta(minutes=1)
    set_entry_price(screened, WL, "EXMPL", 42.0, "  il mio  ", lambda: later)
    ex2 = {r["id"]: r for r in operational_watchlist(screened, WL, later, RULES)["titoli"]}
    assert ex2["EXMPL"]["entry"] == 42.0 and ex2["EXMPL"]["personal_note"] == "il mio"
    with pytest.raises(ValueError):
        set_entry_price(screened, WL, "ZZZ", 1.0, "", lambda: later)

    res = buy_check(screened, WL, "EXMPL", later, RULES, Answers(), lambda: later)
    assert res["esito"] == "non_pronto" and res["ingresso_fonte"] == "tuo"
    assert res["importo_eur"] == pytest.approx(res["dimensione"]["amount_eur"])
    assert {v["key"] for v in res["voci"]} >= {"valutabile", "prezzo", "tesi", "tetto_settore"}
    assert buy_check_history(screened, "EXMPL") == []
    saved = buy_check(
        screened, WL, "EXMPL", later, RULES, Answers(), lambda: later,
        amount_eur=50.0, already_sector_eur=2990.0, save=True,
    )  # fmt: skip
    assert saved["salvata_id"]
    tetto = next(v for v in saved["voci"] if v["key"] == "tetto_settore")
    assert tetto["state"] == "no"
    assert saved["dimensione"]["weight"] == pytest.approx(0.001)
    hist = buy_check_history(screened, "EXMPL")
    assert len(hist) == 1 and hist[0]["salvata_id"] == saved["salvata_id"]
    with pytest.raises(ValueError, match="negativi"):
        buy_check(screened, WL, "EXMPL", later, RULES, Answers(), lambda: later, amount_eur=-1)
