"""Compensi contro risultati sul database reale (ADR 0074): salvataggio, as-of, job, API."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient

from iip.analysis.pay import ingest_pay, pay_view
from iip.api import main
from iip.core.provenance import Nature, Provenance
from iip.core.watchlist import Watchlist
from iip.dal.adapters import sec_pay
from iip.dal.adapters.sec_pay import PayFact, PayResult
from iip.dal.contracts import ProviderError
from iip.db.repository import Repository
from tests.integration.conftest import URL

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not URL, reason="IIP_TEST_DATABASE_URL non impostata"),
]

NOW = datetime(2026, 12, 12, 22, 0, tzinfo=UTC)
SUBJ = "CIK0000000001"
WL = Watchlist.model_validate(
    {
        "instruments": [
            {"id": "XYZ", "currency": "USD", "sources": {"tiingo": "XYZ"}, "subject": SUBJ},
            {"id": "SAP", "currency": "EUR", "sources": {"yfinance": "SAP.DE"}, "subject": "LEI1"},
        ]
    }
)


def result(accn: str, known: datetime, rows: dict[int, dict[str, float]]) -> PayResult:
    prov = Provenance(
        source_id="sec_pay", source_ref=f"DEF 14A {accn}", nature=Nature.OFFICIAL,
        known_at=known, retrieved_at=NOW,
    )  # fmt: skip
    return PayResult(
        facts=[
            PayFact(
                subject=SUBJ,
                accession=accn,
                concept=k,
                period_end=date(y, 12, 31),
                value=Decimal(str(v)),
                provenance=prov,
            )  # fmt: skip
            for y, vals in rows.items()
            for k, v in vals.items()
        ]
    )


TABLE = {
    2021: {"peo_totale": 10, "peo_pagato": 8, "tsr": 100},
    2022: {"peo_totale": 10, "peo_pagato": 12, "tsr": 120},
    2023: {"peo_totale": 10, "peo_pagato": 6, "tsr": 90},
}


class FakeAdapter:
    def __init__(self, fail: bool = False) -> None:
        self.read_calls: list[str] = []
        self.fail = fail

    def filings(self, cik: str) -> list[dict[str, Any]]:
        if self.fail:
            raise ProviderError("503")
        return [
            {"accession": "b", "form": "DEF 14A", "filed": date(2024, 3, 1), "report_date": None,
             "accepted": None},
            {"accession": "a", "form": "DEF 14A", "filed": date(2023, 3, 1), "report_date": None,
             "accepted": None},
        ]  # fmt: skip

    def read(self, cik: str, subject: str, f: dict[str, Any]) -> PayResult:
        self.read_calls.append(f["accession"])
        return result(f["accession"], datetime(2024, 3, 1, 12, tzinfo=UTC), TABLE)


@pytest.fixture
def prepo(repo: Repository) -> Repository:
    repo.upsert_source(sec_pay.INFO)
    return repo


def test_store_view_and_job(prepo: Repository) -> None:
    v = pay_view(prepo, WL, "XYZ", NOW)
    assert v["anni"] == [] and "nessuna tabella" in v["motivo"]
    assert "SEC" in pay_view(prepo, WL, "SAP", NOW)["motivo"]
    fake = FakeAdapter()
    out = ingest_pay(prepo, WL, fake, lambda: NOW)  # type: ignore[arg-type]
    assert fake.read_calls == ["b"] and out["titoli"]["XYZ"] == {"deleghe": 1, "fatti": 9}
    assert prepo.pay_accessions(SUBJ) == {"b"}
    fake2 = FakeAdapter()
    ingest_pay(prepo, WL, fake2, lambda: NOW)  # type: ignore[arg-type]
    assert fake2.read_calls == []
    # la stessa delega una seconda volta non aggiunge nulla
    assert prepo.add_pay(SUBJ, "b", result("b", NOW, TABLE), NOW, NOW) == 0
    v = pay_view(prepo, WL, "XYZ", NOW)
    assert [r["anno"] for r in v["anni"]] == ["2021-12-31", "2022-12-31", "2023-12-31"]
    assert v["giudizio"] == "allineati"
    # nel passato la delega non era ancora nota
    assert pay_view(prepo, WL, "XYZ", datetime(2024, 1, 1, tzinfo=UTC))["anni"] == []
    with pytest.raises(LookupError):
        pay_view(prepo, WL, "NOPE", NOW)


def test_job_fails_only_if_all_fail(prepo: Repository) -> None:
    with pytest.raises(ProviderError):
        ingest_pay(prepo, WL, FakeAdapter(fail=True), lambda: NOW)  # type: ignore[arg-type]


@pytest.fixture
def client(prepo: Repository) -> Iterator[TestClient]:
    main.app.dependency_overrides = {
        main.get_session: lambda: prepo.s,
        main.get_watchlist: lambda: WL,
    }
    original = main.now
    main.now = lambda: NOW
    yield TestClient(main.app)
    main.now = original
    main.app.dependency_overrides = {}


def test_api(client: TestClient, prepo: Repository) -> None:
    prepo.add_pay(SUBJ, "b", result("b", datetime(2024, 3, 1, tzinfo=UTC), TABLE), NOW, NOW)
    r = client.get("/api/v1/instruments/XYZ/pay")
    assert r.status_code == 200 and r.json()["giudizio"] == "allineati"
    assert client.get("/api/v1/instruments/NOPE/pay").status_code == 404
