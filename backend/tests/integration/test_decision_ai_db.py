"""AI per le decisioni sul database (ADR 0029), con un Claude finto."""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import timedelta
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from iip.ai import decision_ai as dai
from iip.ai.analyst import BudgetExceededError
from iip.ai.llm import HAIKU, BatchState, Reply, Request, Usage
from iip.analysis.decision import run_decisions
from iip.api import main
from iip.config import Settings
from iip.db.repository import Repository
from iip.db.schema import AiRatingRow, DecisionSnapshotRow
from tests.integration.conftest import URL  # noqa: F401
from tests.integration.test_decision_db import WL
from tests.integration.test_screener_db import screened  # noqa: F401
from tests.integration.test_valuation_db import AS_OF, loaded  # noqa: F401
from tests.unit.test_decision_ai import sample_card

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not URL, reason="IIP_TEST_DATABASE_URL non impostata"),
]


def _pack(req: Request) -> dict[str, str]:
    content = req.messages[0]["content"]
    pack, _ = json.JSONDecoder().raw_decode(content, content.index("{"))
    return {e["id"]: e["testo"] for e in pack["evidenze"]}


class FakeClaude:
    """Cita il prezzo dal pacchetto ricevuto; Haiku inventa un numero."""

    def __init__(self) -> None:
        self.calls: list[Request] = []
        self.batches: dict[str, dict[str, Request]] = {}

    def call(self, req: Request) -> Reply:
        self.calls.append(req)
        t = _pack(req)
        price = "999,99 USD" if req.model == HAIKU else t["prezzo"]
        s = {"testo": f"Il prezzo e' {price}.", "evidenze": ["prezzo"], "natura": "dato"}
        why = {"testo": "Dati recenti.", "evidenze": [], "natura": "interpretazione"}
        if req.schema is dai.AvvocatoDelDiavolo:
            out: dict[str, Any] = {
                "tesi_contraria": [s],
                "premortem": [why],
                "segnali_di_allarme": [why],
                "domande": [why],
                "confidenza": "bassa",
                "motivazione_confidenza": why,
                "verdetto": "La scheda regge in parte",
                "conclusione": why,
            }
        else:
            out = {
                "sintesi": [s],
                "perche": [],
                "rischi": [why],
                "da_controllare": [],
                "confidenza": "bassa",
                "motivazione_confidenza": why,
                "verdetto": "Cara: meglio aspettare",
                "azione": "Non comprare",
                "conclusione": why,
            }
        usage = Usage(input_tokens=300, output_tokens=800, cache_read_tokens=1500)
        return Reply(output=out, stop_reason="end_turn", model=req.model, usage=usage)

    def submit(self, items: dict[str, Request]) -> str:
        bid = f"msgbatch_{len(self.batches) + 1}"
        self.batches[bid] = items
        return bid

    def state(self, batch_id: str) -> BatchState:
        return BatchState(ended=True, status="ended")

    def results(self, batch_id: str, items: dict[str, Request]) -> dict[str, Reply]:
        return {cid: self.call(r) for cid, r in items.items()}


SETTINGS = Settings(anthropic_api_key="test", ai_monthly_budget_usd=16.0)


def _add_card(repo: Repository, **kw: Any) -> DecisionSnapshotRow:
    """Una scheda valutabile di EXMPL, salvata dopo quella calcolata dal motore."""
    ref = repo.decision_history("EXMPL", limit=1)[-1]
    card = sample_card(id="EXMPL", **kw)
    for k in ("snapshot_id", "as_of", "calc_run_id"):
        card.pop(k)
    as_of = ref.as_of + timedelta(minutes=len(repo.decision_history("EXMPL")))
    row = DecisionSnapshotRow(
        instrument="EXMPL",
        as_of=as_of,
        created_at=as_of,
        calc_run_id=ref.calc_run_id,
        model_version=card["model_version"],
        fingerprint="x" * 64,
        judgment=card["judgment"],
        zone=card["zone"],
        confidence=card["confidence"],
        currency="USD",
        price=Decimal(str(card["price"])),
        base_value=Decimal("100"),
        entry_price=Decimal(str(card["entry_price"])),
        card=card,
        valuation=None,
    )
    repo.save_decision(row)
    return row


@pytest.fixture
def carded(screened: Repository) -> Repository:  # noqa: F811
    run_decisions(screened, WL, AS_OF, lambda: AS_OF)
    _add_card(screened)
    return screened


def test_comment_reuse_and_incremental(carded: Repository) -> None:
    fake = FakeClaude()
    row, reused = dai.comment_card(carded, fake, SETTINGS, "EXMPL", lambda: AS_OF)
    assert not reused and row.status == "validated" and row.model == SETTINGS.ai_model_routine
    assert row.cache_read_tokens == 1500 and row.cost_usd > 0 and row.mode == "subito"
    # stessi dati: nessuna chiamata
    again, reused = dai.comment_card(carded, fake, SETTINGS, "EXMPL", lambda: AS_OF)
    assert reused and again.id == row.id and len(fake.calls) == 1
    # il prezzo si muove del 5%: commento incrementale con le voci cambiate
    _add_card(carded, price=79.0)
    new, reused = dai.comment_card(carded, fake, SETTINGS, "EXMPL", lambda: AS_OF)
    assert not reused and new.previous_id == row.id
    msg = fake.calls[-1].messages[0]["content"]
    assert "Commento precedente" in msg and "79,00 USD" in msg
    view = dai.instrument_ai(carded, "EXMPL")
    assert view["commento"]["id"] == new.id and view["commento_aggiornato"] is True
    with pytest.raises(DBAPIError, match="sola aggiunta"):
        carded.s.execute(text("DELETE FROM ai_comment"))


def test_not_evaluable_and_budget(screened: Repository) -> None:  # noqa: F811
    run_decisions(screened, WL, AS_OF, lambda: AS_OF)
    card = screened.decision_history("EXMPL", limit=1)[-1].card
    if card["judgment"] == dai.NOT_EVALUABLE:
        with pytest.raises(ValueError, match="non valutabile"):
            dai.comment_card(screened, FakeClaude(), SETTINGS, "EXMPL", lambda: AS_OF)
    _add_card(screened)
    poor = Settings(anthropic_api_key="test", ai_monthly_budget_usd=0.01)
    with pytest.raises(BudgetExceededError):
        dai.comment_card(screened, FakeClaude(), poor, "EXMPL", lambda: AS_OF)
    with pytest.raises(LookupError):
        dai.comment_card(screened, FakeClaude(), SETTINGS, "ZZZ", lambda: AS_OF)


def test_devil_uses_journal_thesis(carded: Repository) -> None:
    from iip.analysis.paper import add_decision

    add_decision(carded, WL, "EXMPL", "compro", lambda: AS_OF, "Margini in crescita", "sotto 60")
    fake = FakeClaude()
    row = dai.devil_advocate(carded, fake, SETTINGS, "EXMPL", lambda: AS_OF, deep=True)
    assert row.kind == "avvocato" and row.model == SETTINGS.ai_model_deep
    assert row.status == "validated"
    assert "Margini in crescita" in fake.calls[0].messages[0]["content"]


def test_weekly_batch_and_collect(carded: Repository) -> None:
    fake = FakeClaude()
    sent = dai.submit_weekly(carded, fake, SETTINGS, lambda: AS_OF, force=True)
    assert sent["inviato"] and "EXMPL" in sent["titoli"]
    # una seconda volta nella stessa settimana: niente
    assert not dai.submit_weekly(carded, fake, SETTINGS, lambda: AS_OF)["inviato"]
    got = dai.collect_batches(carded, fake, SETTINGS, lambda: AS_OF)
    assert got["registrati"] == [sent["blocco"]]
    rows = carded.ai_comments("EXMPL", "commento")
    assert rows and rows[0].mode == "blocco" and rows[0].batch_id == sent["blocco"]
    # meta' prezzo nel blocco
    assert rows[0].cost_usd == Decimal("0.004375")  # (300x2 + 800x10 + 1500x0,1)/1e6/2
    assert dai.collect_batches(carded, fake, SETTINGS, lambda: AS_OF)["registrati"] == []
    # dati invariati: il venerdi' dopo non c'e' niente da inviare
    later = AS_OF + timedelta(days=7)
    assert dai.submit_weekly(carded, fake, SETTINGS, lambda: later, force=True)["inviato"] is False


def test_weekly_batch_downgrades_near_cap(carded: Repository) -> None:
    """Oltre la soglia del limite i commenti in blocco passano a Haiku (ADR 0057)."""
    fake = FakeClaude()
    tight = SETTINGS.model_copy(update={"ai_downgrade_share": 0.0})
    sent = dai.submit_weekly(carded, fake, tight, lambda: AS_OF, force=True)
    assert sent["inviato"] and sent["modello_ridotto"] is True
    assert sent["modello"] == HAIKU
    assert carded.ai_batches_since("commento", AS_OF - timedelta(days=1))[0].model == HAIKU


def test_blind_trial(carded: Repository) -> None:
    fake = FakeClaude()
    tid = dai.run_trial(carded, fake, SETTINGS, lambda: AS_OF, size=5)
    assert len(fake.calls) == 3  # un titolo valutabile x tre modelli
    view = dai.trial_view(carded, tid)
    assert not view["visibile"] and "modelli" not in view
    texts = view["titoli"][0]["testi"]
    assert [t["etichetta"] for t in texts] == ["A", "B", "C"] and "modello" not in texts[0]
    for i, t in enumerate(texts):
        carded.save_ai_rating(
            AiRatingRow(created_at=AS_OF, comment_id=t["id"], score=i + 2, note="")
        )
    done = dai.trial_view(carded, tid)
    assert done["completa"] and done["visibile"]
    metrics = {m["id_modello"]: m for m in done["modelli"]}
    assert metrics[HAIKU]["frasi_tolte"] == 1 and metrics[HAIKU]["quota_tolta"] > 0
    assert metrics[SETTINGS.ai_model_routine]["frasi_tolte"] == 0
    assert all(m["voto_medio"] is not None for m in metrics.values())


@pytest.fixture
def api(carded: Repository) -> Iterator[TestClient]:
    fake = FakeClaude()
    main.app.dependency_overrides = {
        main.get_session: lambda: carded.s,
        main.get_watchlist: lambda: WL,
        main.get_settings: lambda: SETTINGS,
        main.get_structured: lambda: fake,
    }
    original_now = main.now
    main.now = lambda: AS_OF
    yield TestClient(main.app)
    main.now = original_now
    main.app.dependency_overrides = {}


def test_ai_endpoints(api: TestClient) -> None:
    r = api.post("/api/v1/ai/comment", json={"titolo": "exmpl"})
    assert r.status_code == 200, r.text
    assert r.json()["stato"] == "validated" and not r.json()["riusato"]
    assert api.post("/api/v1/ai/comment", json={"titolo": "EXMPL"}).json()["riusato"]
    assert api.post("/api/v1/ai/comment", json={"titolo": "ZZZ"}).status_code == 404
    d = api.post("/api/v1/ai/devil", json={"titolo": "EXMPL"})
    assert d.status_code == 200 and d.json()["tipo"] == "avvocato"
    inst = api.get("/api/v1/ai/instruments/EXMPL").json()
    assert inst["commento"] and inst["avvocato"]
    assert len(api.get("/api/v1/ai/comments").json()) == 1
    st = api.get("/api/v1/ai/status").json()
    assert st["spent_this_month_usd"] > 0 and "commento" in st["spent_by_kind_usd"]
    assert api.get("/api/v1/ai/trial").json()["prova"] is None
    assert api.post("/api/v1/ai/trial/ratings/1", json={"voto": 9}).status_code == 422
    cid = inst["commento"]["id"]
    assert api.post(f"/api/v1/ai/trial/ratings/{cid}", json={"voto": 3}).status_code == 404
