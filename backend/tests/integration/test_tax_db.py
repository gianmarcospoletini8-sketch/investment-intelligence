"""Fiscalita' italiana sul portafoglio simulato e calcolatore via API (ADR 0039)."""

from __future__ import annotations

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from iip.analysis import paper, tax
from iip.api import main
from iip.config import Settings
from iip.db.repository import Repository
from tests.integration.conftest import URL  # noqa: F401
from tests.integration.test_paper_db import END, ORDER_DAY, SETTINGS, WL, _at, market  # noqa: F401

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not URL, reason="IIP_TEST_DATABASE_URL non impostata"),
]


def test_paper_tax(market: Repository) -> None:  # noqa: F811
    empty = tax.paper_tax(market, WL, END, SETTINGS, None)
    assert empty["simulato"] is None and empty["regime"] == "amministrato"
    paper.place_order(market, WL, "AAA", "compra", lambda: _at(ORDER_DAY), 2000.0)
    paper.place_order(market, WL, "ITA", "compra", lambda: _at(ORDER_DAY), 1000.0)
    sell_day = ORDER_DAY + timedelta(days=14)
    paper.place_order(market, WL, "ITA", "vendi", lambda: _at(sell_day), sell_all=True)
    out = tax.paper_tax(market, WL, END, SETTINGS, None)
    # ITA piatta: venduta in perdita per i costi -> zainetto
    assert out["lines"][0]["kind"] == "perdita" and out["zainetto"][0]["year"] == 2025
    assert out["zainetto"][0]["scade"] == "2029-12-31"
    pos = {p["titolo"]: p for p in out["posizioni"]}
    # AAA non ha emittente ed e' in dollari: dedotto ETF non armonizzato, imposta non calcolata
    assert pos["AAA"]["categoria"] == "etf_non_armonizzato" and pos["AAA"]["categoria_dedotta"]
    sim = out["simulato"]
    assert sim["valore_dopo_imposte_eur"] <= sim["valore_eur"]
    assert out["bollo_stimato_eur"] >= 0 and "2026" in out["avvertenza"]
    declared = tax.paper_tax(market, WL, END, SETTINGS, "dichiarativo")
    assert declared["regime"] == "dichiarativo"


def test_carry_from_env() -> None:
    s = Settings(database_url="postgresql://x", tax_carry_eur={"2023": 500.0, "2024": 0.0})
    assert [c.year for c in tax.carry_from_settings(s)] == [2023]


def test_calculator_api(market: Repository) -> None:  # noqa: F811
    main.app.dependency_overrides = {main.get_session: lambda: market.s}
    try:
        api = TestClient(main.app)
        ops = [
            {"day": "2026-01-02", "instrument": "VWCE", "category": "etf_armonizzato",
             "side": "acquisto", "quantity": 10, "amount_eur": 1000, "fees_eur": 2},
            {"day": "2026-03-02", "instrument": "VWCE", "category": "etf_armonizzato",
             "side": "vendita", "quantity": 10, "amount_eur": 900, "fees_eur": 2},
        ]  # fmt: skip
        body = {"regime": "amministrato", "operazioni": ops, "zainetto": []}
        res = api.post("/api/v1/tax/calculate", json=body).json()
        assert res["vendite"][0]["result_eur"] == pytest.approx(-104)
        assert res["zainetto"][0]["amount_eur"] == pytest.approx(104)
        assert res["posizioni_rimaste"] == {}
        bad = api.post("/api/v1/tax/calculate", json={**body, "operazioni": ops[1:]})
        assert bad.status_code == 422 and "in portafoglio solo" in bad.json()["detail"]
    finally:
        main.app.dependency_overrides = {}


def test_expiring_loss_alert(market: Repository) -> None:  # noqa: F811
    from iip.analysis.alerts import evaluate_alerts

    # zainetto del 2021: scade il 31/12/2025 (END e' gia' il 1 gennaio a Roma)
    day = END - timedelta(days=5)
    s = SETTINGS.model_copy(update={"tax_carry_eur": {"2021": 400.0, "2024": 100.0}})
    soon = tax.expiring_losses(market, WL, day, s, 90)
    assert [c["year"] for c in soon] == [2021]
    alerts = [a for a in evaluate_alerts(market, WL, day, day, s) if a.kind == "minusvalenza"]
    assert len(alerts) == 1 and alerts[0].ref == "minus:2021:400"
    assert "31/12/2025" in alerts[0].text
