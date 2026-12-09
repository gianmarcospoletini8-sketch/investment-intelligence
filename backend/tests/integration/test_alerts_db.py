"""Avvisi notturni sul database (ADR 0027)."""

from __future__ import annotations

from datetime import timedelta

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from iip.analysis.alerts import recent_alerts, run_alerts
from iip.analysis.decision import run_decisions
from iip.analysis.operational import set_entry_price
from iip.db.repository import Repository
from tests.integration.conftest import URL  # noqa: F401
from tests.integration.test_decision_db import WL
from tests.integration.test_screener_db import screened  # noqa: F401
from tests.integration.test_valuation_db import AS_OF, loaded  # noqa: F401

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not URL, reason="IIP_TEST_DATABASE_URL non impostata"),
]


def test_alerts_from_card_changes(screened: Repository) -> None:  # noqa: F811
    run_decisions(screened, WL, AS_OF, lambda: AS_OF)
    # una sola scheda per titolo: nessun confronto possibile
    first = run_alerts(screened, WL, AS_OF, lambda: AS_OF, save=False)
    assert first["nuovi"] == [] and first["messaggio"] is None

    later = AS_OF + timedelta(hours=1)
    first_card = run_decisions(screened, WL, AS_OF, lambda: AS_OF, save=False)["schede"][0]
    price = first_card["prezzo_quotazione"]
    # il tuo prezzo di ingresso appena sopra il prezzo: nessun incrocio senza movimento
    set_entry_price(screened, WL, "EXMPL", price * 1.5, "", lambda: AS_OF)
    run_decisions(screened, WL, later, lambda: later, equity_risk_premium=0.09, ids=["EXMPL"])
    messages: list[str] = []
    out = run_alerts(screened, WL, later, lambda: later, send=messages.append)
    kinds = {a["kind"] for a in out["nuovi"]}
    assert "valore_base" in kinds, out
    assert out["inviato"] and len(messages) == 1 and messages[0] == out["messaggio"]
    assert "EXMPL" in messages[0] and "non sono ordini" in messages[0]

    # stessa notte, di nuovo: niente da inviare
    again = run_alerts(screened, WL, later, lambda: later, send=messages.append)
    assert again["nuovi"] == [] and len(messages) == 1

    rec = recent_alerts(screened, later)
    assert len(rec["avvisi"]) == len(out["nuovi"]) and all(a["inviato"] for a in rec["avvisi"])
    with pytest.raises(DBAPIError, match="sola aggiunta"):
        screened.s.execute(text("DELETE FROM alert_log"))


def test_send_failure_is_recorded(screened: Repository) -> None:  # noqa: F811
    run_decisions(screened, WL, AS_OF, lambda: AS_OF)
    later = AS_OF + timedelta(hours=1)
    run_decisions(screened, WL, later, lambda: later, equity_risk_premium=0.09, ids=["EXMPL"])

    def broken(_: str) -> None:
        raise RuntimeError("rete assente")

    out = run_alerts(screened, WL, later, lambda: later, send=broken)
    assert out["nuovi"] and not out["inviato"] and "rete assente" in out["nota"]
    rows = recent_alerts(screened, later)["avvisi"]
    assert rows and not rows[0]["inviato"]
    # troppo tempo dopo l'ultima scheda: nessun confronto
    far = later + timedelta(days=5)
    assert run_alerts(screened, WL, far, lambda: far, save=False)["candidati"] == 0
