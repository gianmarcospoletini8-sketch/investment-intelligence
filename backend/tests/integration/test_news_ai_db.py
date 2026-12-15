"""Classificazione AI delle notizie sul database reale (ADR 0038): invio in blocco, esiti,
vista con il tono, spesa nel limite mensile, tetto proprio."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from iip.ai import news_ai
from iip.ai.llm import BatchState, Reply, Request, Usage
from iip.analysis.news import news_view
from iip.config import Settings
from iip.dal.news import NewsKind
from iip.db.repository import Repository
from tests.integration.conftest import URL
from tests.integration.test_news_db import WL, news, nrepo  # noqa: F401 - fixture

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not URL, reason="IIP_TEST_DATABASE_URL non impostata"),
]

NOW = datetime(2026, 12, 12, 22, 0, tzinfo=UTC)
SETTINGS = Settings(anthropic_api_key="test", ai_monthly_budget_usd=16.0)


class FakeClient:
    def __init__(self) -> None:
        self.batches: dict[str, dict[str, Request]] = {}
        self.calls = 0

    def call(self, req: Request) -> Reply:
        self.calls += 1
        n = req.messages[0]["content"].count("\n") - 1
        out: dict[str, Any] = {
            "notizie": [
                {
                    "n": i,
                    "riguarda": "si",
                    "argomento": "prodotti",
                    "tono": "positivo" if i == 1 else "neutro",
                    "rilevanza": "alta",
                }
                for i in range(1, n + 1)
            ]
        }
        usage = Usage(input_tokens=400, output_tokens=30 * n)
        return Reply(output=out, stop_reason="end_turn", model=req.model, usage=usage)

    def submit(self, items: dict[str, Request]) -> str:
        bid = f"msgbatch_{len(self.batches) + 1}"
        self.batches[bid] = items
        return bid

    def state(self, batch_id: str) -> BatchState:
        return BatchState(ended=True, status="ended")

    def results(self, batch_id: str, items: dict[str, Request]) -> dict[str, Reply]:
        return {cid: self.call(r) for cid, r in items.items()}


def _seed(repo: Repository) -> None:
    h = timedelta(hours=1)
    repo.add_news(
        [
            news("Apple wins big carrier contract", NOW - 30 * h, "finnhub", "f1"),
            news("Apple opens new store in Milan", NOW - 20 * h, "finnhub", "f2"),
            news("8-K", NOW - 25 * h, "sec_filings", "8k", NewsKind.OFFICIAL, ["8-K:2.02"]),
            news("Apple history piece", NOW - timedelta(days=20), "finnhub", "old"),
        ]
    )


def test_submit_collect_view_and_spend(nrepo: Repository) -> None:  # noqa: F811
    _seed(nrepo)
    client = FakeClient()
    now = lambda: NOW  # noqa: E731

    sent = news_ai.submit_news(nrepo, client, SETTINGS, WL, now)
    assert sent["inviato"] and sent["notizie"] == 2 and sent["titoli"] == ["AAPL"]
    # in attesa: non si rimandano, e la notte stessa non parte un altro blocco
    assert news_ai.plan_requests(nrepo, WL, SETTINGS, NOW, None) == {}
    again = news_ai.submit_news(nrepo, client, SETTINGS, WL, now)
    assert not again["inviato"]

    got = news_ai.collect_news(nrepo, client, SETTINGS, now)
    assert got["notizie"] == 2 and got["registrati"] == [sent["blocco"]]
    assert nrepo.news_batches_pending() == []
    labels = nrepo.news_labels("AAPL")
    assert {k[1] for k in labels} == {"f1", "f2"}
    assert all(r.status == "ok" and r.mode == "blocco" for r in labels.values())

    spent = nrepo.ai_spend_since(datetime(2026, 12, 1, tzinfo=UTC))
    assert spent > 0 and nrepo.ai_spend_by_kind(datetime(2026, 12, 1, tzinfo=UTC))["notizie"] > 0

    v = news_view(nrepo, WL, "AAPL", NOW, days=30)
    by_ref = {s["titolo"]: s for s in v["storie"]}
    assert by_ref["Apple opens new store in Milan"]["argomento"] == "prodotti"
    assert by_ref["Apple opens new store in Milan"]["ai"]["rilevanza"] == "alta"
    assert by_ref["Apple history piece"]["ai"] is None  # l'archivio non si classifica
    assert v["riepilogo"]["classificate_ai"] == 2
    assert v["riepilogo"]["tono_ultimi_giorni"]["positive"] == 1

    # tutto classificato: nulla da inviare, neanche forzando
    forced = news_ai.submit_news(nrepo, client, SETTINGS, WL, now, force=True)
    assert forced == {"inviato": False, "motivo": "nessuna notizia nuova da classificare"}


def test_own_cap_and_classify_now(nrepo: Repository) -> None:  # noqa: F811
    _seed(nrepo)
    client = FakeClient()
    now = lambda: NOW  # noqa: E731
    broke = SETTINGS.model_copy(update={"news_ai_monthly_cap_usd": 0.0})
    out = news_ai.submit_news(nrepo, client, broke, WL, now)
    assert out["inviato"] is False and out["esclusi"] == ["AAPL"]

    res = news_ai.classify_now(nrepo, client, SETTINGS, WL, now, only=["AAPL"])
    assert res["notizie"] == 2 and client.calls == 1
    status = news_ai.labels_status(nrepo, SETTINGS, NOW)
    assert status["mese"]["per_esito"] == {"ok": 2} and status["mese"]["costo_usd"] > 0
