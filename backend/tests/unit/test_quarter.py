"""Bilancio del trimestre (ADR 0085): parti pure."""

from __future__ import annotations

from datetime import date

import pytest

from iip.ai import quarter_ai
from iip.engines.paper import quarter
from iip.engines.paper.ledger import NavPoint, Side, Trade


def test_bounds_and_last_closed() -> None:
    assert quarter.bounds(2026, 4) == (date(2026, 10, 1), date(2026, 12, 31))
    assert quarter.bounds(2026, 1) == (date(2026, 1, 1), date(2026, 3, 31))
    assert quarter.last_closed(date(2026, 2, 10)) == (2025, 4)
    assert quarter.last_closed(date(2026, 12, 17)) == (2026, 3)
    with pytest.raises(ValueError):
        quarter.bounds(2026, 5)


def test_review() -> None:
    start, end = quarter.bounds(2026, 3)
    curve = [
        NavPoint(day=date(2026, 6, 30), nav=100.0, benchmark=100.0),
        NavPoint(day=date(2026, 8, 1), nav=104.0, benchmark=101.0),
        NavPoint(day=date(2026, 9, 30), nav=110.0, benchmark=105.0),
        NavPoint(day=date(2026, 10, 5), nav=120.0, benchmark=105.0),
    ]
    trades = [
        Trade(order_id=1, instrument="A", side=Side.BUY, decided=date(2026, 7, 1),
              status="eseguito", executed=date(2026, 7, 2), costs_eur=3.0),
        Trade(order_id=2, instrument="A", side=Side.SELL, decided=date(2026, 9, 1),
              status="eseguito", executed=date(2026, 9, 2), costs_eur=3.0, realized_eur=50.0),
        Trade(order_id=3, instrument="B", side=Side.BUY, decided=date(2026, 9, 30),
              status="in_attesa"),
    ]  # fmt: skip
    journal = [
        {"kind": k, "action": a}
        for k, a in (("decisione", "compro"), ("decisione", "vendo"), ("revisione", None),
                     ("annullata", None))
    ]  # fmt: skip
    outcomes = [
        {"titolo": "A", "azione": a, "giorno": g, "rendimento": r, "eccesso": e}
        for a, g, r, e in (("compro", "2026-07-01", 0.1, 0.05), ("vendo", "2026-09-01", 0.02, 0.01))
    ]
    r = quarter.review(start, end, curve, trades, journal, outcomes, ["Rincorsa"])
    assert r["portafoglio"] == pytest.approx(0.10) and r["benchmark"] == pytest.approx(0.05)
    assert r["ordini_eseguiti"] == 2 and r["acquisti"] == 1 and r["vendite"] == 1
    assert r["realizzato_eur"] == 50.0 and r["costi_eur"] == 6.0
    assert r["decisioni"] == 2 and r["revisioni"] == 1 and r["attese_annullate"] == 1
    assert r["decisioni_nella_direzione_giusta"] == 1 and r["decisioni_valutate"] == 2
    assert r["migliori"][0]["eccesso"] == 0.05 and r["peggiori"] == []
    facts = quarter_ai.facts_for("2026-T3", r)
    assert facts["portafoglio"] == "+10,0%" and facts["nella_direzione_giusta"] == "1 su 2"
    assert facts["costi"] == "6,00 euro"
    ok = {"sintesi": "Il portafoglio ha fatto +10,0% contro +5,0%.", "ha_funzionato": "x",
          "non_ha_funzionato": "y", "regola": "z"}  # fmt: skip
    assert quarter_ai.parse(ok, facts)[1] == []
    assert quarter_ai.parse(ok | {"regola": "Tieni il 20%."}, facts)[1] == ["20"]
    empty = quarter.review(start, end, [], [], [], [], [])
    assert empty["vuoto"] and empty["portafoglio"] is None
