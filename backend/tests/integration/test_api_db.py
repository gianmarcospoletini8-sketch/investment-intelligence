"""API v1 sul database reale: valutazione, storico, prezzi e analisi AI (Claude finto)."""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from iip.ai.client import LlmReply
from iip.ai.schema import AnalisiAI
from iip.analysis.intraday import IntradayService
from iip.api import main
from iip.config import Settings
from iip.core.provenance import Nature, Provenance
from iip.core.units import Unit, UnitKind
from iip.core.watchlist import Watchlist
from iip.dal.contracts import ProviderError
from iip.dal.models import CorporateAction, CorporateActionKind
from iip.db.repository import Repository
from tests.integration.conftest import URL  # noqa: F401
from tests.integration.test_valuation_db import AS_OF, _rate, loaded  # noqa: F401
from tests.unit.engines_helpers import US

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not URL, reason="IIP_TEST_DATABASE_URL non impostata"),
]

WL = Watchlist.model_validate(
    {
        "instruments": [
            {
                "id": "EXMPL",
                "currency": "USD",
                "sources": {"tiingo": "EXMPL"},
                "subject": US,
                "benchmark": "BENCH",
            },
            {"id": "BENCH", "currency": "USD", "sources": {"tiingo": "BENCH"}},
        ]
    }
)


class PackEchoLlm:
    """Risponde citando il prezzo dal pacchetto ricevuto, come farebbe Claude."""

    model = "claude-opus-5-5"
    max_tokens = 16000

    def analyze(self, system: str, messages: list[dict[str, Any]]) -> LlmReply:
        content = messages[0]["content"]
        pack = json.loads(content[content.index("{") : content.rindex("}") + 1])
        price = next(e for e in pack["evidenze"] if e["id"] == "input.prezzo")
        s = {"testo": f"Il prezzo e' {price['testo']}.", "evidenze": ["input.prezzo"]}
        a = AnalisiAI.model_validate(
            {
                "sintesi": [s | {"natura": "dato"}],
                "punti_di_forza": [],
                "punti_deboli": [],
                "scenari": [],
                "rischi": [],
                "da_monitorare": [],
                "limiti_dei_dati": [],
                "confidenza": "bassa",
                "motivazione_confidenza": {
                    "testo": "Dati limitati.",
                    "evidenze": [],
                    "natura": "interpretazione",
                },
            }
        )
        return LlmReply(
            analysis=a,
            stop_reason="end_turn",
            model=self.model,
            input_tokens=4000,
            output_tokens=1000,
        )


@pytest.fixture
def client(loaded: Repository) -> Iterator[TestClient]:  # noqa: F811
    settings = Settings(anthropic_api_key="test", ai_monthly_budget_usd=5.0)
    main.app.dependency_overrides = {
        main.get_session: lambda: loaded.s,
        main.get_watchlist: lambda: WL,
        main.get_settings: lambda: settings,
        main.get_llm: PackEchoLlm,
    }
    original_now = main.now
    main.now = lambda: AS_OF
    yield TestClient(main.app)
    main.now = original_now
    main.app.dependency_overrides = {}


def test_watchlist_and_prices(client: TestClient) -> None:
    wl = client.get("/api/v1/watchlist").json()
    assert [w["id"] for w in wl] == ["EXMPL", "BENCH"] and wl[0]["valutabile"]
    assert [w["tipo"] for w in wl] == ["titolo", "indice"]  # BENCH e' l'indice del beta
    assert wl[1]["titoli_collegati"] == 1
    p = client.get("/api/v1/instruments/EXMPL/prices", params={"days": 30}).json()
    assert p["source"] == "tiingo" and p["currency"] == "USD"
    assert len(p["dates"]) == len(p["close"]) > 10 and p["last_date"] <= "2025-12-31"


def test_prices_long_history_and_splits(client: TestClient, loaded: Repository) -> None:  # noqa: F811
    url = "/api/v1/instruments/EXMPL/prices"
    before = client.get(url, params={"days": 3700}).json()
    assert before["split_applied"] == [] and before["warnings"] == []
    k = len(before["dates"]) // 2
    ex = date.fromisoformat(before["dates"][k])
    loaded.add_actions(
        [
            CorporateAction(
                instrument="EXMPL",
                ex_date=ex,
                kind=CorporateActionKind.SPLIT,
                value=Decimal(2),
                currency=None,
                provenance=Provenance(
                    source_id="tiingo",
                    source_ref="split",
                    nature=Nature.OBSERVED,
                    known_at=datetime(ex.year, ex.month, ex.day, tzinfo=UTC),
                    retrieved_at=AS_OF,
                ),
            )
        ]
    )
    # Prima dello split i prezzi si dividono per 2, dopo restano uguali.
    after = client.get(url, params={"days": 3700}).json()
    assert after["split_applied"] == [{"data": ex.isoformat(), "rapporto": 2.0}]
    assert after["close"][k - 1] == pytest.approx(before["close"][k - 1] / 2)
    assert after["close"][k:] == before["close"][k:]
    # Vista storica prima dello split: allora non si conosceva.
    early = client.get(
        url, params={"days": 3700, "as_of": (ex - timedelta(days=5)).isoformat()}
    ).json()
    assert early["split_applied"] == [] and early["close"][0] == before["close"][0]


def test_intraday_endpoint(client: TestClient) -> None:
    class Down:
        def bars(self, symbol: str, span: object) -> object:
            raise ProviderError("rete assente")

    main.app.dependency_overrides[main.get_intraday] = lambda: IntradayService(
        Down(),  # type: ignore[arg-type]
        lambda: AS_OF,
    )
    r = client.get("/api/v1/instruments/EXMPL/intraday", params={"periodo": "1s"})
    assert r.status_code == 503 and "rete assente" in r.json()["detail"]
    assert client.get("/api/v1/instruments/NONE/intraday").status_code == 404
    bad = client.get("/api/v1/instruments/EXMPL/intraday", params={"periodo": "2a"})
    assert bad.status_code == 422


def test_valuation_history_and_analysis(client: TestClient) -> None:
    r = client.post("/api/v1/instruments/EXMPL/valuation")
    assert r.status_code == 200, r.text
    run_id = r.json()["calc_run_id"]
    runs = client.get("/api/v1/calc-runs").json()
    assert runs[0]["id"] == run_id and runs[0]["instrument"] == "EXMPL"
    mine = client.get("/api/v1/calc-runs", params={"instrument": "EXMPL", "model": "dcf_fcff"})
    assert [x["id"] for x in mine.json()] == [run_id]
    assert client.get("/api/v1/calc-runs", params={"instrument": "ALTRO"}).json() == []
    assert client.get(f"/api/v1/calc-runs/{run_id}").json()["output"]["currency"] == "USD"
    # Premio per il rischio scelto dalla pagina: entra nel WACC ed e' registrato.
    low = client.post("/api/v1/instruments/EXMPL/valuation", params={"erp": 0.04}).json()
    erp_in = low["wacc"]["inputs"]["equity_risk_premium"]
    assert erp_in["value"] == 0.04 and erp_in["nature"] == "assumption"
    assert low["wacc"]["wacc"] < r.json()["wacc"]["wacc"]
    bad = client.post("/api/v1/instruments/EXMPL/valuation", params={"erp": 0.5})
    assert bad.status_code == 422

    a = client.post("/api/v1/analyst", json={"calc_run_id": run_id})
    assert a.status_code == 200, a.text
    body = a.json()
    assert body["status"] == "validated" and body["cost_usd"] == pytest.approx(0.036)
    assert body["output"]["sintesi"][0]["evidenze"] == ["input.prezzo"]
    assert body["evidence"]["calc_run_ids"] == [run_id]
    status = client.get("/api/v1/ai/status").json()
    assert status["configured"] and status["spent_this_month_usd"] == pytest.approx(0.036)
    listed = client.get("/api/v1/analyst", params={"calc_run_id": run_id}).json()
    assert [x["id"] for x in listed] == [body["id"]]
    assert client.get(f"/api/v1/analyst/{body['id']}").json()["output"] == body["output"]


def test_errors_are_explained(client: TestClient) -> None:
    assert client.post("/api/v1/instruments/NONE/valuation").status_code == 404
    assert client.post("/api/v1/instruments/BENCH/valuation").status_code == 422
    assert client.post("/api/v1/analyst", json={"calc_run_id": 999999}).status_code == 404
    early = client.post("/api/v1/instruments/EXMPL/valuation", params={"as_of": "2025-06-30"})
    assert early.status_code == 422 and "DGS10" in early.json()["detail"]


def test_budget_exceeded_is_402(client: TestClient) -> None:
    run_id = client.post("/api/v1/instruments/EXMPL/valuation").json()["calc_run_id"]
    main.app.dependency_overrides[main.get_settings] = lambda: Settings(
        anthropic_api_key="test", ai_monthly_budget_usd=0.1
    )
    r = client.post("/api/v1/analyst", json={"calc_run_id": run_id})
    assert r.status_code == 402 and "limite mensile" in r.json()["detail"]


def test_ai_not_configured_is_503(client: TestClient) -> None:
    main.app.dependency_overrides.pop(main.get_llm)
    main.app.dependency_overrides[main.get_settings] = lambda: Settings(anthropic_api_key="")
    r = client.post("/api/v1/analyst", json={"calc_run_id": 1})
    assert r.status_code == 503 and "IIP_ANTHROPIC_API_KEY" in r.json()["detail"]


def test_ai_analysis_is_append_only(client: TestClient, loaded: Repository) -> None:  # noqa: F811
    run_id = client.post("/api/v1/instruments/EXMPL/valuation").json()["calc_run_id"]
    aid = client.post("/api/v1/analyst", json={"calc_run_id": run_id}).json()["id"]
    with pytest.raises(DBAPIError, match="sola aggiunta"):
        loaded.s.execute(text("UPDATE ai_analysis SET status = 'error' WHERE id = :i"), {"i": aid})


def test_month_start_resets_spend() -> None:
    from iip.ai.analyst import month_start

    assert month_start(datetime(2026, 1, 31, 23, tzinfo=UTC)) == datetime(2026, 1, 1, tzinfo=UTC)


def test_portfolio_endpoints(client: TestClient, loaded: Repository) -> None:  # noqa: F811
    fx = Unit(kind=UnitKind.FX_RATE, currency="USD", label="USD per 1 EUR")
    days = [date(2025, 1, 1) + timedelta(days=i) for i in range(365)]
    loaded.add_facts(
        [_rate("FX:EUR/USD", "ecb_reference_rate", "1.10", d, "ecb_exr", fx) for d in days]
    )
    spec = {"nome": "api", "dal": "2025-01-02", "pesi": {"EXMPL": 0.9}, "benchmark": {"BENCH": 1}}
    r = client.post("/api/v1/portfolio", json={"specifica": spec})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["holdings"][0]["currency"] == "USD"
    assert body["holdings"][0]["eur_per_unit"] == pytest.approx(1 / 1.10)
    assert body["benchmark"] is not None
    run_id = body["calc_run_id"]
    listed = client.get("/api/v1/portfolio").json()
    assert listed[0]["id"] == run_id and listed[0]["nome"] == "api"
    assert client.get(f"/api/v1/portfolio/{run_id}").json()["specifica"]["nome"] == "api"
    assert client.get("/api/v1/portfolio/999999").status_code == 404
    bad = client.post("/api/v1/portfolio", json={"specifica": {"nome": "x", "dal": "2025-01-02"}})
    assert bad.status_code == 422
    unknown = {"nome": "x", "dal": "2025-01-02", "pesi": {"ZZZ": 1}}
    assert client.post("/api/v1/portfolio", json={"specifica": unknown}).status_code == 422


def test_decision_endpoints(client: TestClient, loaded: Repository) -> None:  # noqa: F811
    assert client.get("/api/v1/decisions").json()["schede"] == []
    r = client.post("/api/v1/decisions", json={})
    assert r.status_code == 200, r.text
    card = r.json()["schede"][0]
    assert card["id"] == "EXMPL" and card["method"] == "dcf"
    assert r.json()["schede_salvate"] == 1
    latest = client.get("/api/v1/decisions").json()["schede"]
    assert [c["id"] for c in latest] == ["EXMPL"] and latest[0]["snapshot_id"]
    hist = client.get("/api/v1/instruments/EXMPL/decision-history").json()
    assert len(hist["punti"]) == 1 and hist["cambiamenti_valore"] == []
    assert client.post("/api/v1/decisions", json={"titoli": ["ZZZ"]}).status_code == 422
    with pytest.raises(DBAPIError, match="sola aggiunta"):
        loaded.s.execute(text("DELETE FROM decision_snapshot"))


def test_operational_endpoints(client: TestClient, loaded: Repository) -> None:  # noqa: F811
    assert client.get("/api/v1/operational").json()["titoli"] == []
    assert client.post("/api/v1/decisions", json={}).status_code == 200
    table = client.get("/api/v1/operational").json()
    row = table["titoli"][0]
    assert row["id"] == "EXMPL" and row["entry_source"] == "calcolato"
    assert row["sizing"]["weight"] > 0 and table["regole"]["capital_eur"] == 10_000
    r = client.put("/api/v1/instruments/EXMPL/entry-price", json={"prezzo": 1.5, "nota": "mio"})
    assert r.status_code == 200, r.text
    row = client.get("/api/v1/operational").json()["titoli"][0]
    assert row["personal_entry"] == 1.5 and row["entry_source"] == "tuo"
    assert client.put("/api/v1/instruments/ZZZ/entry-price", json={"prezzo": 1}).status_code == 422
    assert (
        client.put("/api/v1/instruments/EXMPL/entry-price", json={"prezzo": -1}).status_code == 422
    )
    body = {"importo_eur": 100, "risposte": {"tesi": "x" * 30, "capisco_azienda": True}}
    chk = client.post("/api/v1/instruments/EXMPL/buy-check", json=body).json()
    assert chk["esito"] == "non_pronto" and chk["salvata_id"] is None
    assert client.get("/api/v1/instruments/EXMPL/buy-checks").json() == []
    saved = client.post("/api/v1/instruments/EXMPL/buy-check", json={**body, "salva": True})
    assert saved.json()["salvata_id"]
    hist = client.get("/api/v1/instruments/EXMPL/buy-checks").json()
    assert len(hist) == 1 and hist[0]["importo_eur"] == 100
    assert client.post("/api/v1/instruments/ZZZ/buy-check", json={}).status_code == 422
    # togliere il prezzo tuo: torna quello calcolato
    client.put("/api/v1/instruments/EXMPL/entry-price", json={"prezzo": None})
    assert client.get("/api/v1/operational").json()["titoli"][0]["entry_source"] == "calcolato"
    with pytest.raises(DBAPIError, match="sola aggiunta"):
        loaded.s.execute(text("DELETE FROM buy_check"))


def test_alerts_endpoint(client: TestClient) -> None:
    r = client.get("/api/v1/alerts")
    assert r.status_code == 200 and r.json()["avvisi"] == []
    assert client.get("/api/v1/alerts?giorni=0").status_code == 422


def test_paper_and_journal_endpoints(client: TestClient) -> None:
    st = client.get("/api/v1/paper").json()
    assert st["start"] is None and st["nav"] == 10_000 and st["benchmark_pesi"]
    r = client.post("/api/v1/paper/orders", json={"titolo": "EXMPL", "lato": "compra",
                                                  "importo_eur": 500})  # fmt: skip
    assert r.status_code == 200, r.text
    assert client.get("/api/v1/paper").json()["trades"][0]["status"] == "in_attesa"
    bad = {"titolo": "ZZZ", "lato": "compra", "importo_eur": 1}
    assert client.post("/api/v1/paper/orders", json=bad).status_code == 422
    assert client.post("/api/v1/paper/orders/99999/cancel").status_code == 422
    assert client.post(f"/api/v1/paper/orders/{r.json()['id']}/cancel").status_code == 200

    j = client.post("/api/v1/journal", json={"titolo": "EXMPL", "azione": "non_compro",
                                             "tesi": "troppo caro"})  # fmt: skip
    assert j.status_code == 200, j.text
    view = client.get("/api/v1/journal").json()
    assert view["decisioni"][0]["azione"] == "non_compro"
    eid = j.json()["id"]
    assert client.post(f"/api/v1/journal/{eid}/review", json={"mesi": 3, "nota": "ok"}).json()
    assert (
        client.post(f"/api/v1/journal/{eid}/review", json={"mesi": 2, "nota": "x"}).status_code
        == 422
    )
    assert (
        client.post(f"/api/v1/journal/{eid}/correction", json={"nota": "refuso"}).status_code == 200
    )
    assert (
        client.post("/api/v1/journal", json={"titolo": "EXMPL", "azione": "x"}).status_code == 422
    )


def test_historical_universe(client: TestClient, loaded: Repository) -> None:  # noqa: F811
    from pathlib import Path  # noqa: PLC0415

    from iip.dal.historical_universe import (  # noqa: PLC0415
        HistoricalPlan,
        HistoricalStock,
        Membership,
    )
    from iip.jobs.historical import save_plan  # noqa: PLC0415

    empty = client.get("/api/v1/historical-universe").json()
    assert empty["pronto"] is False and empty["titoli"] == []
    plan = HistoricalPlan(
        stocks=[
            HistoricalStock(
                ticker="OLD",
                id="OLD",
                status="senza_prezzi",
                listed=False,
                note="nessun prezzo",
                periods=[Membership(ticker="OLD", start=date(2010, 1, 4), end=date(2015, 6, 1))],
            )
        ],
        etfs=["VTI"],
        known_until=date(2026, 8, 18),
    )
    save_plan(loaded, plan, datetime(2026, 12, 1, tzinfo=UTC), datetime(2026, 12, 1, tzinfo=UTC))
    config = Path(__file__).resolve().parents[3] / "config" / "watchlist.json"
    settings = Settings(watchlist_path=str(config))
    main.app.dependency_overrides[main.get_settings] = lambda: settings
    out = client.get("/api/v1/historical-universe").json()
    assert out["pronto"] and out["elenco_aggiornato_al"] == "2026-08-18"
    t = out["titoli"][0]
    assert t["stato"] == "senza_prezzi" and t["nota"] == "nessun prezzo"
    assert t["periodi"] == [{"dal": "2010-01-04", "al": "2015-06-01"}]
    assert len(out["etf"]) == 113 and sum(e["prezzi"] for e in out["etf"]) == 1


def test_general_list_and_additions(
    client: TestClient,
    loaded: Repository,  # noqa: F811
    tmp_path: Any,
) -> None:
    """Elenco generale (ADR 0034): watchlist + universo storico; l'icona aggiunge un titolo
    alla watchlist (file config/watchlist_aggiunti.json) e lo toglie."""
    from iip.dal.historical_universe import (  # noqa: PLC0415
        HistoricalPlan,
        HistoricalStock,
        Membership,
    )
    from iip.jobs.historical import save_plan  # noqa: PLC0415

    (tmp_path / "storico").mkdir()
    (tmp_path / "watchlist.json").write_text(json.dumps(WL.model_dump(mode="json")))
    (tmp_path / "storico" / "etf.json").write_text(
        json.dumps(
            {
                "etf": [
                    {"id": "VTI", "nome": "Mercato USA totale", "categoria": "Azioni USA"},
                    {"id": "XLK", "nome": "Settore tecnologia", "categoria": "Settori USA"},
                ]
            }
        )
    )
    period = [Membership(ticker="NEWCO", start=date(2012, 1, 3))]
    plan = HistoricalPlan(
        stocks=[
            HistoricalStock(
                ticker="NEWCO",
                id="NEWCO",
                status="pronto",
                listed=True,
                cik="CIK0000000042",
                name="New Co",
                sources={"tiingo": "NEWCO", "yfinance": "NEWCO"},
                periods=period,
            ),
            HistoricalStock(ticker="OLD", id="OLD", status="pronto", listed=False, periods=period),
        ],
        etfs=["VTI"],
    )
    save_plan(loaded, plan, datetime(2026, 12, 1, tzinfo=UTC), datetime(2026, 12, 1, tzinfo=UTC))
    settings = Settings(watchlist_path=str(tmp_path / "watchlist.json"))
    main.app.dependency_overrides[main.get_settings] = lambda: settings
    del main.app.dependency_overrides[main.get_watchlist]

    rows = {r["id"]: r for r in client.get("/api/v1/general-list").json()["strumenti"]}
    assert set(rows) == {"EXMPL", "BENCH", "NEWCO", "OLD", "VTI", "XLK"}
    assert rows["EXMPL"]["in_watchlist"] and rows["EXMPL"]["tipo"] == "titolo"
    assert rows["EXMPL"]["dati_al"] is not None
    assert rows["NEWCO"]["aggiungibile"] and not rows["NEWCO"]["in_watchlist"]
    assert not rows["OLD"]["aggiungibile"] and rows["OLD"]["motivo"] == "non piu' quotato"
    assert rows["VTI"]["tipo"] == "indice" and rows["XLK"]["tipo"] == "etf"
    assert rows["XLK"]["nota"] == "prezzi non ancora scaricati"

    # ricerca rapida (ADR 0096): ticker, nome, simbolo della fonte
    found = client.get("/api/v1/search", params={"q": "new co"}).json()["risultati"]
    assert [r["id"] for r in found] == ["NEWCO"] and found[0]["punteggio"] == 3
    found = client.get("/api/v1/search", params={"q": "exmpl"}).json()["risultati"]
    assert found[0]["id"] == "EXMPL" and found[0]["punteggio"] == 0
    found = client.get("/api/v1/search", params={"q": "tecnologia"}).json()["risultati"]
    assert [r["id"] for r in found] == ["XLK"]
    assert client.get("/api/v1/search", params={"q": " "}).json()["risultati"] == []
    assert client.get("/api/v1/search", params={"q": "zzzz"}).json()["risultati"] == []

    # etichette personali (ADR 0097)
    r = client.put("/api/v1/labels/newco", json={"etichette": ["Da studiare", " dividendi "]})
    assert r.status_code == 200 and r.json()["etichette"] == ["Da studiare", "dividendi"]
    r = client.put("/api/v1/labels/EXMPL", json={"etichette": ["DIVIDENDI"]})
    assert r.json()["etichette"] == ["dividendi"]
    assert client.put("/api/v1/labels/ZZZ", json={"etichette": ["x"]}).status_code == 404
    assert client.put("/api/v1/labels/EXMPL", json={"etichette": ["x" * 31]}).status_code == 422
    tags = client.get("/api/v1/labels").json()
    assert tags["etichette"][1] == {
        "nome": "dividendi",
        "conteggio": 2,
        "strumenti": ["EXMPL", "NEWCO"],
    }
    rows = {r["id"]: r for r in client.get("/api/v1/general-list").json()["strumenti"]}
    assert (
        rows["NEWCO"]["etichette"] == ["Da studiare", "dividendi"]
        and rows["VTI"]["etichette"] == []
    )
    client.put("/api/v1/labels/NEWCO", json={"etichette": []})
    assert client.get("/api/v1/labels").json()["strumenti"] == {"EXMPL": ["dividendi"]}

    # pagina apribile anche fuori dalla watchlist (prezzi e bilanci dallo storico)
    info = client.get("/api/v1/instruments/NEWCO/info").json()
    assert info["nome"] == "New Co" and info["valutabile"] and not info["in_watchlist"]
    assert info["dati_al"] is None
    assert client.get("/api/v1/instruments/ZZZ/info").status_code == 404
    browse = main.browse_watchlist(loaded.s, settings, WL)
    newco = browse.instrument("NEWCO")
    assert newco is not None and newco.subject == "CIK0000000042"
    assert browse.instrument("XLK") is not None and browse.instrument("OLD") is None
    assert client.get("/api/v1/instruments/NEWCO/prices").status_code == 200

    assert client.post("/api/v1/watchlist/aggiunti", json={"id": "OLD"}).status_code == 422
    assert client.post("/api/v1/watchlist/aggiunti", json={"id": "ZZZ"}).status_code == 404
    assert client.post("/api/v1/watchlist/aggiunti", json={"id": "EXMPL"}).status_code == 409
    assert client.post("/api/v1/watchlist/aggiunti", json={"id": "newco"}).status_code == 200
    assert client.post("/api/v1/watchlist/aggiunti", json={"id": "VTI"}).status_code == 200
    saved = json.loads((tmp_path / "watchlist_aggiunti.json").read_text())["instruments"]
    assert saved[0]["sources"] == {"yfinance": "NEWCO"} and saved[0]["subject"] == "CIK0000000042"

    wl = {w["id"]: w for w in client.get("/api/v1/watchlist").json()}
    assert wl["NEWCO"]["aggiunto"] and wl["NEWCO"]["tipo"] == "titolo"
    assert wl["VTI"]["tipo"] == "indice" and wl["VTI"]["nome"] == "Mercato USA totale"
    assert not wl["EXMPL"]["aggiunto"]
    rows = {r["id"]: r for r in client.get("/api/v1/general-list").json()["strumenti"]}
    assert rows["NEWCO"]["in_watchlist"] and rows["NEWCO"]["aggiunto"]

    assert client.delete("/api/v1/watchlist/aggiunti/EXMPL").status_code == 404
    assert client.delete("/api/v1/watchlist/aggiunti/NEWCO").status_code == 200
    wl = {w["id"] for w in client.get("/api/v1/watchlist").json()}
    assert "NEWCO" not in wl and "VTI" in wl


def test_analyst_estimates(client: TestClient, loaded: Repository) -> None:  # noqa: F811
    from datetime import UTC, datetime

    from iip.dal.adapters import yahoo, yahoo_estimates

    loaded.upsert_source(yahoo.INFO)
    when = datetime(2025, 12, 1, tzinfo=UTC)
    trend = {
        "trend": [
            {
                "period": "+1y",
                "endDate": "2026-12-31",
                "earningsEstimate": {
                    "avg": {"raw": 5.0},
                    "low": {"raw": 4.0},
                    "high": {"raw": 6.0},
                    "numberOfAnalysts": {"raw": 12},
                    "earningsCurrency": "USD",
                },
            },
            {  # periodo gia' chiuso alla data: non mostrato
                "period": "-1y",
                "endDate": "2024-12-31",
                "earningsEstimate": {"avg": {"raw": 1.0}},
            },
        ]
    }
    res = yahoo_estimates.parse_estimates(
        "EXMPL", "USD", trend, {"mean": 120.0, "low": 90.0}, when.date(), clock=lambda: when
    )
    loaded.add_facts(res.facts)
    e = client.get("/api/v1/instruments/EXMPL/estimates").json()
    assert e["natura"].startswith("stima di terzi")
    assert e["periodi"] == [
        {
            "periodo": "esercizio",
            "inizio": "2026-01-01",
            "fine": "2026-12-31",
            "eps": {"avg": 5.0, "low": 4.0, "high": 6.0, "analisti": 12.0, "valuta": "USD"},
            "ricavi": {},
        }
    ]
    assert e["prezzo_obiettivo"] == {
        "mean": 120.0,
        "low": 90.0,
        "valuta": "USD",
        "data": "2025-12-01",
    }
    assert client.get("/api/v1/instruments/NONE/estimates").status_code == 404


def test_chart_notes(client: TestClient, tmp_path: Any) -> None:
    """Note personali sul grafico (ADR 0098): aggiunta, elenco, cancellazione."""
    settings = Settings(watchlist_path=str(tmp_path / "watchlist.json"))
    main.app.dependency_overrides[main.get_settings] = lambda: settings
    url = "/api/v1/instruments/EXMPL/chart-notes"
    assert client.get(url).json()["note"] == []
    r = client.post(url, json={"data": "2025-06-02", "testo": "comprato qui", "prezzo": 101.5})
    assert r.status_code == 200 and r.json()["prezzo"] == 101.5
    first = r.json()["id"]
    client.post(url, json={"data": "2025-01-10", "testo": "risultati"})
    notes = client.get(url).json()["note"]
    assert [n["testo"] for n in notes] == ["risultati", "comprato qui"]
    assert client.post(url, json={"data": "2025-01-10", "testo": ""}).status_code == 422
    future = {"data": AS_OF.date().replace(year=AS_OF.year + 1).isoformat(), "testo": "x"}
    assert client.post(url, json=future).status_code == 422
    zzz = "/api/v1/instruments/ZZZ/chart-notes"
    assert client.post(zzz, json={"data": "2025-01-10", "testo": "x"}).status_code == 404
    assert client.delete(f"{url}/{first}").status_code == 200
    assert client.delete(f"{url}/{first}").status_code == 404
    assert [n["testo"] for n in client.get(url).json()["note"]] == ["risultati"]


def test_first_run_guide(client: TestClient) -> None:
    """Guida al primo avvio (ADR 0099): senza job registrati mancano i primi dati."""
    out = client.get("/api/v1/first-run").json()
    keys = {p["chiave"]: p for p in out["passi"]}
    assert keys["watchlist"]["fatto"] and keys["ai"]["fatto"]  # chiave di prova
    assert not keys["primi_dati"]["fatto"] and not out["pronto"]
    assert all(v != "test" for p in out["passi"] for v in p.values())  # mai il valore


def test_broker_import(client: TestClient) -> None:
    """Import dal broker (ADR 0121): posizioni, collegamento e specifica del portafoglio."""
    csv_text = (
        "data;tipo;ticker;quantita;prezzo;valuta;commissioni\n"
        "2025-01-10;acquisto;EXMPL;10;100;USD;1\n"
        "2025-02-10;acquisto;NONCE;5;20;USD;0\n"
    )
    out = client.post("/api/v1/broker-import", json={"testo": csv_text}).json()
    assert out["formato"] == "generico" and out["operazioni"] == 2
    pos = {p["chiave"]: p for p in out["posizioni"]}
    assert pos["EXMPL"]["id"] == "EXMPL" and pos["EXMPL"]["prezzo_attuale"] is not None
    assert pos["EXMPL"]["valore"] is not None
    assert out["non_riconosciute"] == ["NONCE"]
    assert out["specifica"]["quantita"] == {"EXMPL": 10}
    bad = client.post("/api/v1/broker-import", json={"testo": "a,b\n1,2\n"})
    assert bad.status_code == 422


def test_what_if(client: TestClient, loaded: Repository) -> None:  # noqa: F811
    """E se avessi... (ADR 0122): titolo contro riferimento, al netto di costi e imposte."""
    fx = Unit(kind=UnitKind.FX_RATE, currency="USD", label="USD per 1 EUR")
    day0 = date(2025, 1, 1)
    loaded.add_facts(
        [
            _rate(
                "FX:EUR/USD", "ecb_reference_rate", "1.10", day0 + timedelta(days=i), "ecb_exr", fx
            )
            for i in range(365)
        ]
    )
    r = client.get(
        "/api/v1/what-if",
        params={"id": "EXMPL", "dal": "2025-02-03", "importo": 1000, "confronto": "BENCH"},
    )
    assert r.status_code == 200, r.text
    out = r.json()
    t, b = out["titolo"], out["riferimento"]
    assert t is not None and b is not None, out["avvisi"]
    assert t["id"] == "EXMPL" and b["id"] == "BENCH"
    assert t["investito"] == 1000 and t["bollo"] > 0
    assert t["netto"] == pytest.approx(
        t["valore_lordo"] - t["commissioni"] / 2 - t["imposte"] - t["bollo"]
    )
    assert (
        client.get("/api/v1/what-if", params={"id": "ZZZ", "dal": "2024-01-02"}).status_code == 404
    )
    future = {"id": "EXMPL", "dal": "2030-01-01"}
    assert client.get("/api/v1/what-if", params=future).status_code == 422


def test_earnings_quality(client: TestClient) -> None:
    """Qualita' dei bilanci (ADR 0123) sui bilanci di prova 2022-2024."""
    out = client.get("/api/v1/instruments/EXMPL/earnings-quality").json()
    assert [r["esercizio"][:4] for r in out["anni"]] == ["2023", "2024"]
    last = out["ultimo"]
    assert 0 <= last["piotroski"]["punteggio"] <= last["piotroski"]["calcolabili"] <= 9
    assert last["sloan"] is not None
    assert last["beneish"]["m_score"] is None and last["beneish"]["mancano"]
    assert client.get("/api/v1/instruments/BENCH/earnings-quality").status_code == 404


def test_seasonality(client: TestClient) -> None:
    """Stagionalita' (ADR 0124): con un anno di prezzi di prova il verdetto chiede piu' anni."""
    out = client.get("/api/v1/instruments/EXMPL/seasonality").json()
    assert len(out["per_mese"]) == 12 and out["mesi_osservati"] >= 1
    assert "servono almeno" in out["verdetto"]
    assert client.get("/api/v1/instruments/ZZZ/seasonality").status_code == 404


def test_bond_calc_endpoint(client: TestClient) -> None:
    r = client.get(
        "/api/v1/bond-calc",
        params={"prezzo": 98, "cedola": 0.03, "scadenza": "2031-06-01", "acquisto": "2026-06-01"},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["rendimento_lordo"] > 0.03 and body["curva_aaa"] is None
    bad = {"prezzo": 98, "cedola": 0.03, "scadenza": "2020-01-01", "acquisto": "2026-06-01"}
    assert client.get("/api/v1/bond-calc", params=bad).status_code == 422


def test_analogs(client: TestClient) -> None:
    """Analoghi storici (ADR 0127): forma, orizzonte e confronto con la base."""
    r = client.get("/api/v1/instruments/EXMPL/analogs", params={"mesi": 6, "dopo": 1})
    assert r.status_code == 200
    out = r.json()
    assert out["titoli_esaminati"] >= 1 and len(out["percorso"]) == 6
    assert out["finestra_mesi"] == 6 and "valutabile" in out["confronto"]
    for a in out["analoghi"]:
        assert a["correlazione"] >= 0.7 and len(a["percorso"]) <= 7
    assert client.get("/api/v1/instruments/ZZZ/analogs").status_code == 404
    too_long = client.get("/api/v1/instruments/EXMPL/analogs", params={"mesi": 60})
    assert too_long.status_code == 422


def test_quarter_report(client: TestClient) -> None:
    """Riassunto trimestrale (ADR 0129): con soli esercizi annuali non c'e' un trimestre."""
    r = client.get("/api/v1/instruments/EXMPL/quarter-report")
    assert r.status_code in (200, 422), r.text
    if r.status_code == 200:
        assert r.json()["voci"]
    assert client.get("/api/v1/instruments/ZZZ/quarter-report").status_code == 404


def test_index_sp500(client: TestClient) -> None:
    """Costituenti S&P 500 (ADR 0133): senza file storico 404, con il file l'elenco."""
    r = client.get("/api/v1/index/sp500")
    assert r.status_code in (200, 404), r.text
    if r.status_code == 200:
        assert r.json()["numero"] > 400


def test_short_interest(client: TestClient) -> None:
    """Posizioni corte (ADR 0134): senza rilevazioni salvate il livello non e' disponibile."""
    out = client.get("/api/v1/instruments/EXMPL/short-interest").json()
    assert out["livello"] == "non disponibile" and out["storico"] == [] and out["vecchio"]
    assert client.get("/api/v1/instruments/ZZZ/short-interest").status_code == 404


def test_look_through(client: TestClient) -> None:
    """Look-through (ADR 0135): posizione diretta + ETF con composizione caricata."""
    csv_text = "ticker;nome;settore;paese;peso\nEXMPL;Example;IT;US;20\nOTHER;Other;Energia;US;80\n"
    body = {
        "posizioni": [
            {"id": "EXMPL", "valore": 1000},
            {"id": "BENCH", "valore": 1000, "composizione_csv": csv_text},
        ]
    }
    r = client.post("/api/v1/look-through", json=body)
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["titoli"][0]["ticker"] == "EXMPL" and out["titoli"][0]["valore"] == 1200
    assert client.post("/api/v1/look-through", json={"posizioni": []}).status_code == 422
