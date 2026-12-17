"""Revisione della quarantena sul database reale (ADR 0086)."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from iip.analysis import quarantine
from iip.api import main
from iip.core.periods import NEW_YORK, next_day_start
from iip.core.provenance import Nature, Provenance
from iip.dal.adapters import fred, yahoo
from iip.dal.models import PriceAdjustment, PriceBar, Quarantined
from iip.db.repository import Repository
from tests.integration.conftest import URL

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not URL, reason="IIP_TEST_DATABASE_URL non impostata"),
]
NOW = datetime(2026, 12, 17, 22, tzinfo=UTC)


def _bar(d: date, close: float) -> dict:  # type: ignore[type-arg]
    return PriceBar(
        instrument="AAA", trade_date=d, open=None, high=None, low=None, close=close,
        volume=None, currency="USD", adjustment=PriceAdjustment.RAW,
        provenance=Provenance(source_id="yfinance", nature=Nature.OBSERVED,
                              known_at=next_day_start(d, NEW_YORK), retrieved_at=NOW),
    ).model_dump(mode="json")  # fmt: skip


@pytest.fixture
def qrepo(repo: Repository) -> Repository:
    repo.upsert_source(yahoo.INFO)
    repo.upsert_source(fred.INFO)
    items = [
        Quarantined(source_id="yfinance", entity=f"AAA@{d}", reason=f"salto del {60 + i}%",
                    payload=_bar(d, 100.0 + i), detected_at=NOW - timedelta(days=2))
        for i, d in enumerate((date(2026, 12, 1), date(2026, 12, 2)))
    ] + [Quarantined(source_id="fred", entity="DGS10@2026-12-01", reason="valore non numerico",
                     payload={"value": "."}, detected_at=NOW - timedelta(days=2))]  # fmt: skip
    repo.quarantine(items)
    return repo


def test_view_and_resolve(qrepo: Repository) -> None:
    v = quarantine.view(qrepo)
    assert v["righe_aperte"] == 3 and [g["righe"] for g in v["gruppi"]] == [2, 1]
    price, macro = v["gruppi"]
    with pytest.raises(ValueError, match="solo scartare"):
        quarantine.resolve(qrepo, macro["chiave"], "accetta", NOW)
    with pytest.raises(ValueError):
        quarantine.resolve(qrepo, macro["chiave"], "boh", NOW)
    out = quarantine.resolve(qrepo, price["chiave"], "accetta", NOW)
    assert out["righe"] == 2 and out["prezzi_salvati"] == 2
    assert quarantine.resolve(qrepo, macro["chiave"], "scarta", NOW)["righe"] == 1
    assert quarantine.view(qrepo)["righe_aperte"] == 0
    with pytest.raises(LookupError):
        quarantine.resolve(qrepo, macro["chiave"], "scarta", NOW)
    # la fonte ripropone lo stesso dato: gia' deciso, non torna
    qrepo.quarantine([Quarantined(source_id="fred", entity="DGS10@2026-12-01",
                                  reason="valore non numerico", payload={"value": "."},
                                  detected_at=NOW)])  # fmt: skip
    assert quarantine.view(qrepo)["righe_aperte"] == 0
    qrepo.s.flush()
    assert (
        qrepo.s.execute(text("SELECT count(*) FROM price_bar WHERE instrument='AAA'")).scalar_one()
        == 2
    )


@pytest.fixture
def client(qrepo: Repository) -> Iterator[TestClient]:
    main.app.dependency_overrides = {main.get_session: lambda: qrepo.s}
    original = main.now
    main.now = lambda: NOW
    yield TestClient(main.app)
    main.now = original
    main.app.dependency_overrides = {}


def test_api(client: TestClient) -> None:
    gs = client.get("/api/v1/quarantine").json()["gruppi"]
    key = gs[1]["chiave"]
    r = client.post("/api/v1/quarantine/resolve", json={"chiave": key, "azione": "scarta"})
    assert r.status_code == 200 and r.json()["righe"] == 1
    r = client.post("/api/v1/quarantine/resolve", json={"chiave": key, "azione": "scarta"})
    assert r.status_code == 404
