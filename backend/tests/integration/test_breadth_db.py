"""Salute del mercato sul database reale (ADR 0075): calcolo, salvataggio, API."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from iip.analysis import breadth
from iip.analysis.calibration import HISTORICAL_MODEL
from iip.api import main
from iip.core.periods import NEW_YORK, next_day_start
from iip.core.provenance import Nature, Provenance
from iip.core.watchlist import Watchlist
from iip.dal.adapters import tiingo, yahoo
from iip.dal.historical_universe import HistoricalPlan, HistoricalStock, Membership
from iip.dal.models import PriceAdjustment, PriceBar
from iip.db.repository import Repository
from iip.engines.regime import breadth as engine
from tests.integration.conftest import URL

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not URL, reason="IIP_TEST_DATABASE_URL non impostata"),
]

NOW = datetime(2026, 12, 12, 22, 0, tzinfo=UTC)
DAYS = [date(2025, 6, 2) + timedelta(days=i) for i in range(300)]
WL = Watchlist.model_validate(
    {
        "instruments": [
            {"id": "SPY", "currency": "USD", "sources": {"yfinance": "SPY"}, "riferimento": True}
        ]
    }  # fmt: skip
)


def _bar(inst: str, src: str, d: date, close: float) -> PriceBar:
    return PriceBar(
        instrument=inst, trade_date=d, open=None, high=None, low=None,
        close=Decimal(str(round(close, 4))), volume=None, currency="USD",
        adjustment=PriceAdjustment.RAW,
        provenance=Provenance(source_id=src, nature=Nature.OBSERVED,
                              known_at=next_day_start(d, NEW_YORK), retrieved_at=NOW),
    )  # fmt: skip


@pytest.fixture
def brepo(repo: Repository, monkeypatch: pytest.MonkeyPatch) -> Repository:
    monkeypatch.setattr(engine, "MIN_STOCKS", 2)
    repo.upsert_source(tiingo.INFO)
    repo.upsert_source(yahoo.INFO)
    return repo


def _seed(repo: Repository) -> None:
    bars = []
    for i, (inst, up) in enumerate([("A", True), ("B", True), ("C", False)]):
        src = "tiingo" if inst == "C" else "yfinance"
        bars += [_bar(inst, src, d, 50 + (k if up else -k * 0.1) + i) for k, d in enumerate(DAYS)]
    bars += [_bar("SPY", "yfinance", d, 400 + k) for k, d in enumerate(DAYS)]
    bars += [_bar("RSP", "yfinance", d, 150.0) for d in DAYS]
    repo.add_bars(bars, "single_source")
    stocks = [
        HistoricalStock(
            ticker=t,
            id=t,
            status="pronto",
            listed=t != "C",
            sources={"yfinance": t} if t != "C" else {"tiingo": t},
            periods=[Membership(ticker=t, start=date(2010, 1, 1))],
        )  # fmt: skip
        for t in ("A", "B", "C")
    ]
    plan = HistoricalPlan(stocks=stocks)
    repo.save_calc_run(HISTORICAL_MODEL, "1", {}, {}, {"piano": plan.model_dump(mode="json")},
                       NOW, NOW)  # fmt: skip


def test_compute_and_view(brepo: Repository) -> None:
    assert breadth.view(brepo)["stato"] == "non_valutabile"
    assert "universo storico" in breadth.compute(brepo, WL, NOW)["motivo"]
    _seed(brepo)
    plan = breadth.load_historical_plan(brepo)
    assert plan is not None and [s.id for s in breadth.current_members(plan)] == ["A", "B"]
    out = breadth.run(brepo, WL, lambda: NOW)
    assert out["titoli"] == 3 and out["sopra_200"] == pytest.approx(2 / 3)
    v = breadth.view(brepo)
    assert v["massimi_52s"] == 2 and v["minimi_52s"] == 1
    # SPY sale, RSP fermo: rialzo trainato da pochi
    assert v["trainato_da_pochi"] is True and v["pesi_uguali_12m"] == pytest.approx(0)
    assert v["calcolata_il"]


@pytest.fixture
def client(brepo: Repository) -> Iterator[TestClient]:
    main.app.dependency_overrides = {
        main.get_session: lambda: brepo.s,
        main.get_watchlist: lambda: WL,
    }
    yield TestClient(main.app)
    main.app.dependency_overrides = {}


def test_api(client: TestClient) -> None:
    r = client.get("/api/v1/market-breadth")
    assert r.status_code == 200 and r.json()["stato"] == "non_valutabile"
    # verifica dei numeri dell'AI (ADR 0081): nessun testo
    r = client.get("/api/v1/ai/number-check")
    assert r.status_code == 200 and r.json()["lavori"] == [] and r.json()["giorni"] == 90
    # liquidita' delle banche centrali (ADR 0080)
    r = client.get("/api/v1/central-bank-liquidity")
    assert r.status_code == 200 and "WALCL" in r.json()["motivo"]
    # premio al rischio implicito (ADR 0076): senza CAPE non e' valutabile
    r = client.get("/api/v1/risk-premium")
    assert r.status_code == 200 and "Shiller" in r.json()["motivo"]
    # probabilita' di recessione (ADR 0077): senza serie FRED non e' valutabile
    r = client.get("/api/v1/recession-probability")
    assert r.status_code == 200 and r.json()["stato"] == "non_valutabile"
