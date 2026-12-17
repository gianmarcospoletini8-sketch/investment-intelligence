"""Segmenti di bilancio sul database reale (ADR 0069): salvataggio, as-of, job, API."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient

from iip.analysis.segments import ingest_segments, segments_view
from iip.api import main
from iip.core.provenance import Nature, Provenance
from iip.core.watchlist import Watchlist
from iip.dal.adapters import sec_segments
from iip.dal.contracts import ProviderError
from iip.dal.segments import SegmentFact, SegmentFiling, SegmentResult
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
AX = "us-gaap:StatementBusinessSegmentsAxis"
REV = "us-gaap:Revenues"


def prov(accn: str, known: datetime) -> Provenance:
    return Provenance(
        source_id="sec_segments",
        source_ref=f"10-K {accn}",
        nature=Nature.OFFICIAL,
        known_at=known,
        retrieved_at=NOW,
    )


def result(accn: str, known: datetime, values: dict[tuple[str, int], float]) -> SegmentResult:
    facts = [
        SegmentFact(
            subject=SUBJ, accession=accn, axis=AX, member=m, concept=REV,
            period_start=date(y, 1, 1), period_end=date(y, 12, 31), value=Decimal(str(v)),
            currency="USD", provenance=prov(accn, known),
        )
        for (m, y), v in values.items()
    ]  # fmt: skip
    filing = SegmentFiling(
        subject=SUBJ, accession=accn, form="10-K", report_date=None, facts=len(facts),
        provenance=prov(accn, known),
    )  # fmt: skip
    return SegmentResult(facts=facts, filings=[filing])


class FakeAdapter:
    def __init__(self, fail: bool = False) -> None:
        self.read_calls: list[str] = []
        self.fail = fail

    def filings(self, cik: str) -> list[dict[str, Any]]:
        if self.fail:
            raise ProviderError("503")
        return [
            {"accession": "b", "form": "10-K", "filed": date(2025, 2, 1), "report_date": None,
             "accepted": None},
            {"accession": "a", "form": "10-K", "filed": date(2022, 2, 1), "report_date": None,
             "accepted": None},
        ]  # fmt: skip

    def read(self, cik: str, subject: str, f: dict[str, Any]) -> SegmentResult:
        self.read_calls.append(f["accession"])
        known = datetime(f["filed"].year, 2, 1, 12, tzinfo=UTC)
        year = f["filed"].year - 1
        return result(
            f["accession"],
            known,
            {("x:CloudMember", year): 40.0, ("x:CloudMember", year - 1): 30.0},
        )


@pytest.fixture
def srepo(repo: Repository) -> Repository:
    repo.upsert_source(sec_segments.INFO)
    return repo


def test_store_view_and_job(srepo: Repository) -> None:
    v = segments_view(srepo, WL, "XYZ", NOW)
    assert v["assi"] == [] and "nessun dato" in v["motivo"]
    assert "SEC" in segments_view(srepo, WL, "SAP", NOW)["motivo"]
    fake = FakeAdapter()
    out = ingest_segments(srepo, WL, fake, lambda: NOW)  # type: ignore[arg-type]
    assert fake.read_calls == ["b", "a"] and out["titoli"]["XYZ"]["bilanci"] == 2
    assert srepo.segment_accessions(SUBJ) == {"a", "b"}
    # seconda notte: niente da rileggere
    fake2 = FakeAdapter()
    ingest_segments(srepo, WL, fake2, lambda: NOW)  # type: ignore[arg-type]
    assert fake2.read_calls == []
    assert srepo.add_segments(result("b", datetime(2025, 2, 1, 12, tzinfo=UTC), {})) == {
        "fatti": 0,
        "bilanci": 0,
    }
    v = segments_view(srepo, WL, "XYZ", NOW)
    (ax,) = v["assi"]
    assert ax["esercizi"] == ["2020-12-31", "2021-12-31", "2023-12-31", "2024-12-31"]
    cloud = ax["membri"][0]
    assert cloud["nome"] == "Cloud" and cloud["ultimo"] == 40.0
    # vista nel passato: solo il deposito del 2022
    old = segments_view(srepo, WL, "XYZ", datetime(2023, 1, 1, tzinfo=UTC))
    assert old["assi"][0]["esercizi"] == ["2020-12-31", "2021-12-31"]
    with pytest.raises(LookupError):
        segments_view(srepo, WL, "NOPE", NOW)


def test_job_fails_only_if_all_fail(srepo: Repository) -> None:
    with pytest.raises(ProviderError):
        ingest_segments(srepo, WL, FakeAdapter(fail=True), lambda: NOW)  # type: ignore[arg-type]


@pytest.fixture
def client(srepo: Repository) -> Iterator[TestClient]:
    main.app.dependency_overrides = {
        main.get_session: lambda: srepo.s,
        main.get_watchlist: lambda: WL,
    }
    original = main.now
    main.now = lambda: NOW
    yield TestClient(main.app)
    main.now = original
    main.app.dependency_overrides = {}


def test_api(client: TestClient, srepo: Repository) -> None:
    srepo.add_segments(result("b", datetime(2025, 2, 1, tzinfo=UTC), {("x:AMember", 2024): 5.0}))
    r = client.get("/api/v1/instruments/XYZ/segments")
    assert r.status_code == 200 and r.json()["assi"][0]["membri"][0]["nome"] == "A"
    assert client.get("/api/v1/instruments/NOPE/segments").status_code == 404
