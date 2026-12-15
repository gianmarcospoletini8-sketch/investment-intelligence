"""Report settimanale sul database (ADR 0037), con un Claude finto e un Telegram finto."""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from iip.ai.llm import BatchState, Reply, Request, Usage
from iip.analysis import weekly_report as wr
from iip.analysis.decision import run_decisions
from iip.api import main
from iip.config import Settings
from iip.db.repository import Repository
from tests.integration.conftest import URL  # noqa: F401
from tests.integration.test_decision_db import WL
from tests.integration.test_screener_db import screened  # noqa: F401
from tests.integration.test_valuation_db import AS_OF, loaded  # noqa: F401

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not URL, reason="IIP_TEST_DATABASE_URL non impostata"),
]

# Venerdi' 2 gennaio 2026, 23:30 a Roma: la settimana si chiude dopo le schede del 31/12.
FRIDAY_NIGHT = datetime(2026, 1, 2, 22, 30, tzinfo=UTC)
SATURDAY_9 = datetime(2026, 1, 3, 8, 0, tzinfo=UTC)
SETTINGS = Settings(anthropic_api_key="test", ai_monthly_budget_usd=16.0)


class FakeClaude:
    def __init__(self, ended: bool = True) -> None:
        self.ended = ended
        self.submitted: dict[str, dict[str, Request]] = {}

    def call(self, req: Request) -> Reply:
        raise AssertionError("il report va solo in blocco")

    def submit(self, items: dict[str, Request]) -> str:
        bid = f"msgbatch_{len(self.submitted) + 1}"
        self.submitted[bid] = items
        return bid

    def state(self, batch_id: str) -> BatchState:
        return BatchState(ended=self.ended, status="ended" if self.ended else "in_progress")

    def results(self, batch_id: str, items: dict[str, Request]) -> dict[str, Reply]:
        req = items["report"]
        content = req.messages[0]["content"]
        pack, _ = json.JSONDecoder().raw_decode(content, content.index("{"))
        ids = [e["id"] for e in pack["evidenze"]]
        s = {"testo": "Settimana con una scheda nuova.", "evidenze": ids[:1], "natura": "calcolo"}
        bad = {"testo": "Il mercato e' salito del 99%.", "evidenze": ids[:1], "natura": "calcolo"}
        out = {"sintesi": [s, bad], "da_guardare": [], "conclusione": s}
        usage = Usage(input_tokens=200, output_tokens=300, cache_read_tokens=900)
        return {"report": Reply(output=out, stop_reason="end_turn", model=req.model, usage=usage)}


@pytest.fixture
def carded(screened: Repository) -> Repository:  # noqa: F811
    run_decisions(screened, WL, AS_OF, lambda: AS_OF)
    return screened


def test_prepare_collect_and_send_once(carded: Repository) -> None:
    fake = FakeClaude(ended=False)
    sent: list[str] = []
    out = wr.prepare_weekly(carded, WL, SETTINGS, fake, lambda: FRIDAY_NIGHT)
    assert out["preparato"] and out["settimana"] == "2026-01-02" and out["nota_ai"] == ""
    assert len(fake.submitted) == 1
    # una sola volta per settimana
    assert not wr.prepare_weekly(carded, WL, SETTINGS, fake, lambda: FRIDAY_NIGHT)["preparato"]
    report = carded.weekly_reports(1)[0]
    f = report.facts
    assert f["al"] == "2026-01-02" and f["dal"] == "2025-12-27"
    assert {c["titolo"] for c in f["schede_cambiate"]} >= {"EXMPL"}  # nuova nella settimana
    assert "BENCH" in f["riferimenti"] or f["titoli_con_prezzi"] >= 0
    # venerdi' notte: non si manda ancora
    early = wr.deliver_weekly(carded, SETTINGS, fake, lambda: FRIDAY_NIGHT, sent.append)
    assert not early["inviato"] and sent == []
    # sabato alle 9 Claude non ha finito: si aspetta fino a mezzogiorno
    wait = wr.deliver_weekly(carded, SETTINGS, fake, lambda: SATURDAY_9, sent.append)
    assert wait["motivo"] == "in attesa del commento di Claude" and sent == []
    fake.ended = True
    done = wr.deliver_weekly(carded, SETTINGS, fake, lambda: SATURDAY_9, sent.append)
    assert done["inviato"] and done["con_ai"] and len(sent) == 1
    assert "Commento di Claude" in sent[0] and "99%" not in sent[0]
    ai = carded.ai_comment_for_batch(report.batch_id or 0)
    assert ai is not None and ai.kind == "report" and ai.status == "partial" and ai.cost_usd > 0
    # il costo conta nel limite mensile
    assert carded.ai_spend_by_kind(datetime(2026, 1, 1, tzinfo=UTC))["report"] > 0
    # gia' inviato: niente doppioni
    later = SATURDAY_9 + timedelta(hours=1)
    assert not wr.deliver_weekly(carded, SETTINGS, fake, lambda: later, sent.append)["inviato"]
    assert len(sent) == 1
    view = wr.report_view(carded)["report"][0]
    assert view["ai"]["stato"] == "partial" and view["ai"]["frasi_tolte"] == 1
    assert view["invii"][0]["inviato"] and view["messaggio"] == sent[0]
    with pytest.raises(DBAPIError, match="sola aggiunta"):
        carded.s.execute(text("DELETE FROM weekly_report"))


def test_without_key_and_after_noon(carded: Repository) -> None:
    sent: list[str] = []
    out = wr.prepare_weekly(carded, WL, SETTINGS, None, lambda: FRIDAY_NIGHT)
    assert out["nota_ai"] == "chiave di Claude non configurata"
    res = wr.deliver_weekly(carded, SETTINGS, None, lambda: SATURDAY_9, sent.append)
    assert res["inviato"] and not res["con_ai"]
    assert "Commento AI non disponibile: chiave" in sent[0]


def test_ai_late_sends_numbers_at_noon(carded: Repository) -> None:
    fake = FakeClaude(ended=False)
    sent: list[str] = []
    wr.prepare_weekly(carded, WL, SETTINGS, fake, lambda: FRIDAY_NIGHT)
    noon = datetime(2026, 1, 3, 11, 5, tzinfo=UTC)
    res = wr.deliver_weekly(carded, SETTINGS, fake, lambda: noon, sent.append)
    assert res["inviato"] and not res["con_ai"] and "Claude non ha ancora risposto" in sent[0]


def test_budget_and_failed_send(carded: Repository) -> None:
    poor = Settings(anthropic_api_key="test", ai_monthly_budget_usd=0.0)
    out = wr.prepare_weekly(carded, WL, poor, FakeClaude(), lambda: FRIDAY_NIGHT)
    assert out["nota_ai"] == "limite di spesa AI del mese raggiunto"

    def broken(_: str) -> None:
        raise RuntimeError("rete giu'")

    res = wr.deliver_weekly(carded, poor, None, lambda: SATURDAY_9, broken)
    assert not res["inviato"] and "rete giu'" in res["nota"]
    # riprova al controllo successivo
    sent: list[str] = []
    assert wr.deliver_weekly(carded, poor, None, lambda: SATURDAY_9, sent.append)["inviato"]


@pytest.fixture
def api(carded: Repository) -> Iterator[TestClient]:
    main.app.dependency_overrides = {
        main.get_session: lambda: carded.s,
        main.get_watchlist: lambda: WL,
        main.get_settings: lambda: SETTINGS,
        main.get_optional_structured: lambda: None,
    }
    original_now = main.now
    main.now = lambda: FRIDAY_NIGHT
    yield TestClient(main.app)
    main.now = original_now
    main.app.dependency_overrides = {}


def test_api(api: TestClient) -> None:
    assert api.get("/api/v1/weekly-reports").json()["report"] == []
    made: dict[str, Any] = api.post("/api/v1/weekly-reports").json()
    assert made["preparato"] and made["report"][0]["settimana"] == "2026-01-02"
    assert made["report"][0]["ai"]["stato"] == "assente"
    assert "Report settimanale" in made["report"][0]["messaggio"]
