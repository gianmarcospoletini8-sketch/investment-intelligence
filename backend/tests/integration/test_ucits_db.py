"""Equivalenti UCITS via API sul database (ADR 0045)."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import sessionmaker

from iip.api import main
from iip.config import Settings
from iip.core.watchlist import WatchedInstrument, Watchlist
from iip.dal.adapters import yahoo
from iip.dal.contracts import ProviderError
from iip.dal.models import FetchResult
from iip.db.repository import Repository
from iip.engines.etf import equivalents
from iip.jobs import tasks
from tests.integration.conftest import URL  # noqa: F401
from tests.integration.test_paper_db import END, WL, market  # noqa: F401

CONFIG = Path(__file__).resolve().parents[3] / "config"

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not URL, reason="IIP_TEST_DATABASE_URL non impostata"),
]


def test_ucits_api(
    market: Repository,  # noqa: F811
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(equivalents, "MIN_MONTHS", 6)  # il mercato di prova copre un anno
    pairs = [
        {"usa": "SPY", "ucits": "EXSA", "isin": "X", "ter": 0.001},
        {"usa": "SPY", "ucits": "ZZZ", "isin": "Y", "ter": 0.001},
    ]
    (tmp_path / "ucits.json").write_text(json.dumps({"verificato": "oggi", "coppie": pairs}))
    settings = Settings(watchlist_path=str(tmp_path / "watchlist.json"))
    main.app.dependency_overrides = {
        main.get_session: lambda: market.s,
        main.get_watchlist: lambda: WL,
        main.get_settings: lambda: settings,
    }
    original = main.now
    main.now = lambda: END
    try:
        res = TestClient(main.app).get("/api/v1/ucits").json()
    finally:
        main.now = original
        main.app.dependency_overrides = {}
    ok, missing = res["coppie"]
    assert res["verificato"] == "oggi"
    assert ok["confronto"] is not None and ok["confronto"]["mesi"] >= 10
    assert isinstance(ok["note_dati"], list)
    assert missing["confronto"] is None and "ZZZ" in missing["motivo"]


def test_ucits_catalog_list_page_and_star(
    market: Repository,  # noqa: F811
    tmp_path: Path,
) -> None:
    """Elenco dei 100 ETF (ADR 0151): lista, elenco generale, scheda e aggiunta."""
    row = {
        "nome": "Fondo di prova",
        "isin": "IE00BK5BQT80",
        "indice": "Indice di prova",
        "categoria": "Mondo",
        "paese": "Mondo",
        "ter": 0.0014,
        "dimensione_mln_eur": 500,
        "replica": "fisica",
        "dividendi": "accumulazione",
        "valuta_fondo": "USD",
        "dal": "2019-07-23",
        "xetra": "NUOVO",
        "yahoo": "NUOVO.DE",
        "dati_al": "2026-10-27",
        "fonte": "https://example.org/IE00BK5BQT80",
    }
    etfs = [{"id": "EXSA", **row}, {"id": "NUOVO", **row}]
    (tmp_path / "etf_ucits.json").write_text(json.dumps({"criteri": ["costo"], "etf": etfs}))
    (tmp_path / "watchlist.json").write_text("{}")
    settings = Settings(watchlist_path=str(tmp_path / "watchlist.json"), sec_user_agent="")
    main.app.dependency_overrides = {
        main.get_session: lambda: market.s,
        main.get_watchlist: lambda: WL,
        main.get_settings: lambda: settings,
    }
    try:
        client = TestClient(main.app)
        res = client.get("/api/v1/ucits/elenco").json()
        general = client.get("/api/v1/general-list").json()["strumenti"]
        found = client.get("/api/v1/search", params={"q": "IE00BK5BQT80"}).json()["risultati"]
        info = client.get("/api/v1/instruments/NUOVO/info").json()
        added = client.post("/api/v1/watchlist/aggiunti", json={"id": "NUOVO"})
    finally:
        main.app.dependency_overrides = {}
    known, new = res["etf"]
    assert res["criteri"] == ["costo"]
    assert known["in_watchlist"] and known["prezzi_al"] is not None
    assert not new["in_watchlist"] and new["prezzi_al"] is None
    assert [r["origine"] for r in general if r["id"] == "NUOVO"] == ["etf_europei"]
    assert "NUOVO" in [r["id"] for r in found]
    assert info["gruppo"] == "ETF europei: Mondo" and info["aggiungibile"]
    assert added.status_code == 200
    saved = json.loads((tmp_path / "watchlist_aggiunti.json").read_text())["instruments"]
    assert saved[0]["sources"] == {"yfinance": "NUOVO.DE"} and saved[0]["riferimento"]


def test_ucits_prices_job_goes_on_after_a_bad_symbol(
    engine: Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    etf = json.loads((CONFIG / "etf_ucits.json").read_text(encoding="utf-8"))
    by_id = {e["id"]: e for e in etf["etf"]}
    etf["etf"] = [by_id["VWCE"], by_id["LYP6"], by_id["SXR8"]]
    (tmp_path / "etf_ucits.json").write_text(json.dumps(etf))
    asked: list[str] = []

    class FakeYahoo:
        info = yahoo.INFO

        def daily_bars(self, symbol: str, start: date, end: date, instrument: str) -> FetchResult:
            asked.append(symbol)
            if symbol == "LYP6.DE":
                raise ProviderError("simbolo sconosciuto")
            return FetchResult()

    monkeypatch.setattr(tasks.yahoo, "YahooAdapter", FakeYahoo)
    wl = Watchlist(
        instruments=[
            WatchedInstrument(id="SXR8", currency="EUR", sources={"yfinance": "SXR8.DE"})
        ]
    )
    settings = Settings(watchlist_path=str(tmp_path / "watchlist.json"))
    jobs, _ = tasks.build_jobs(settings, wl, sessionmaker(engine), lambda: END)
    out = next(j for j in jobs if j.name == "ucits_prices").run(END.date())
    assert asked == ["VWCE.DE", "LYP6.DE"]  # SXR8 lo aggiorna gia' la watchlist
    assert out["etf"] == 2 and out["aggiornati"] == 1 and list(out["errori"]) == ["LYP6"]
