"""Concorrenti automatici sul database reale (ADR 0073)."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from iip.analysis.peers import ingest_profiles, suggest
from iip.api import main
from iip.core.watchlist import Watchlist
from iip.dal.adapters import sec_profile
from iip.dal.adapters.sec_profile import CompanyProfile
from iip.dal.contracts import ProviderError
from iip.db.repository import Repository
from tests.integration.conftest import URL

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not URL, reason="IIP_TEST_DATABASE_URL non impostata"),
]

NOW = datetime(2026, 12, 12, 22, 0, tzinfo=UTC)
SIC = {"CIK1": "7372", "CIK2": "7372", "CIK3": "7371", "CIK4": "2834"}
WL = Watchlist.model_validate(
    {
        "instruments": [
            {"id": f"T{i}", "currency": "USD", "sources": {"tiingo": f"T{i}"}, "subject": f"CIK{i}"}
            for i in range(1, 5)
        ]
        + [{"id": "EU", "currency": "EUR", "sources": {"yfinance": "EU.DE"}, "subject": "LEI9"}]
    }
)


class FakeProfiles:
    def __init__(self, fail: bool = False) -> None:
        self.calls: list[str] = []
        self.fail = fail

    def profile(self, cik: str, subject: str) -> CompanyProfile:
        self.calls.append(subject)
        if self.fail:
            raise ProviderError("503")
        return CompanyProfile(
            subject=subject, name=f"Societa {subject}", sic=SIC[subject],
            sic_description="Software", retrieved_at=NOW - timedelta(days=1),
        )  # fmt: skip


@pytest.fixture
def prepo(repo: Repository) -> Repository:
    repo.upsert_source(sec_profile.INFO)
    return repo


def test_profiles_and_suggest(prepo: Repository) -> None:
    assert suggest(prepo, WL, "T1", NOW)["concorrenti"] == []
    fake = FakeProfiles()
    out = ingest_profiles(prepo, WL.instruments, fake, lambda: NOW)  # type: ignore[arg-type]
    assert out == {"nuove": 4, "errori": 0} and "LEI9" not in fake.calls
    again = FakeProfiles()
    ingest_profiles(prepo, WL.instruments, again, lambda: NOW)  # type: ignore[arg-type]
    assert again.calls == []  # gia' aggiornate da meno di un anno
    s = suggest(prepo, WL, "T1", NOW)
    assert s["settore"]["sic"] == "7372" and s["candidati"] == 2
    assert [p["id"] for p in s["concorrenti"]] == ["T2", "T3"]
    # nel passato l'anagrafica non era ancora nota
    assert suggest(prepo, WL, "T1", NOW - timedelta(days=30))["concorrenti"] == []
    with pytest.raises(LookupError):
        suggest(prepo, WL, "NOPE", NOW)


def test_profiles_fail(prepo: Repository) -> None:
    with pytest.raises(ProviderError):
        ingest_profiles(prepo, WL.instruments, FakeProfiles(fail=True), lambda: NOW)  # type: ignore[arg-type]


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
    ingest_profiles(prepo, WL.instruments, FakeProfiles(), lambda: NOW)  # type: ignore[arg-type]
    r = client.get("/api/v1/instruments/T1/peers")
    assert r.status_code == 200 and r.json()["concorrenti"][0]["id"] == "T2"
    assert client.get("/api/v1/instruments/NOPE/peers").status_code == 404
