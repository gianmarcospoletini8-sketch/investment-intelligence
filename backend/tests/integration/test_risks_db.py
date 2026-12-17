"""Nuovi rischi nel 10-K sul database reale (ADR 0072): lettura, riassunto, vista, API."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, date, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient

from iip.ai.llm import Reply, Request, Usage
from iip.analysis.risks import ingest_risks, risks_view, summarize
from iip.api import main
from iip.config import Settings
from iip.core.provenance import Nature, Provenance
from iip.dal.adapters import sec_risks
from iip.dal.adapters.sec_risks import RiskSection
from iip.db.repository import Repository
from tests.integration.conftest import URL
from tests.integration.test_segments_db import WL

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not URL, reason="IIP_TEST_DATABASE_URL non impostata"),
]

NOW = datetime(2026, 12, 12, 22, 0, tzinfo=UTC)
SETTINGS = Settings(anthropic_api_key="test", ai_monthly_budget_usd=16.0)
OLD = [
    "We face intense competition in all markets and our margins could decline over time",
    "Our supply chain depends on a small number of suppliers located in Asia today",
]
NEW = [OLD[0], "New export controls on advanced chips could block sales to customers in China"]


class FakeAdapter:
    def __init__(self) -> None:
        self.reads: list[str] = []

    def filings(self, cik: str) -> list[dict[str, Any]]:
        return [
            {"accession": a, "form": "10-K", "filed": d, "report_date": d, "primary": "x.htm",
             "accepted": None}
            for a, d in (("c", date(2026, 2, 1)), ("b", date(2025, 2, 1)), ("a", date(2024, 2, 1)))
        ]  # fmt: skip

    def read(self, cik: str, subject: str, f: dict[str, Any]) -> RiskSection:
        self.reads.append(f["accession"])
        paras = NEW if f["accession"] == "c" else OLD
        return RiskSection(
            subject=subject, accession=f["accession"], report_date=f["report_date"],
            paragraphs=tuple(paras), words=sum(len(p.split()) for p in paras),
            provenance=Provenance(
                source_id="sec_risks", source_ref=f"10-K {f['accession']}",
                nature=Nature.OFFICIAL, known_at=datetime(f["filed"].year, 2, 1, tzinfo=UTC),
                retrieved_at=NOW,
            ),
        )  # fmt: skip


class FakeClaude:
    def __init__(self) -> None:
        self.calls = 0

    def call(self, req: Request) -> Reply:
        self.calls += 1
        out = {
            "sintesi": "Compare il rischio dei controlli sulle esportazioni.",
            "nuovi": [{"titolo": "Export di chip", "spiegazione": "Limiti verso la Cina.",
                       "paragrafi": [1]}],
        }  # fmt: skip
        return Reply(
            output=out,
            stop_reason="end_turn",
            model=req.model,
            usage=Usage(input_tokens=500, output_tokens=80),
        )


@pytest.fixture
def rrepo(repo: Repository) -> Repository:
    repo.upsert_source(sec_risks.INFO)
    return repo


def test_ingest_summarize_view(rrepo: Repository) -> None:
    assert risks_view(rrepo, WL, "XYZ", NOW)["stato"] == "non_valutabile"
    fake = FakeAdapter()
    ingest_risks(rrepo, WL, fake, lambda: NOW)  # type: ignore[arg-type]
    assert fake.reads == ["c", "b"]  # primo giro: gli ultimi due
    fake2 = FakeAdapter()
    ingest_risks(rrepo, WL, fake2, lambda: NOW)  # type: ignore[arg-type]
    assert fake2.reads == []
    v = risks_view(rrepo, WL, "XYZ", NOW)
    assert v["stato"] == "ok" and v["quanti_nuovi"] == 1 and v["quanti_rimossi"] == 1
    assert v["nuovi"][0]["n"] == 2 and v["riassunto"] is None
    claude = FakeClaude()
    out = summarize(rrepo, claude, SETTINGS, WL, lambda: NOW)  # type: ignore[arg-type]
    assert out == {"XYZ": "validated"} and claude.calls == 1
    summarize(rrepo, claude, SETTINGS, WL, lambda: NOW)  # type: ignore[arg-type]
    assert claude.calls == 1  # stessa coppia di 10-K: niente seconda chiamata
    v = risks_view(rrepo, WL, "XYZ", NOW)
    assert v["riassunto"]["nuovi"][0]["titolo"] == "Export di chip"
    assert "SEC" in risks_view(rrepo, WL, "SAP", NOW)["motivo"]


@pytest.fixture
def client(rrepo: Repository) -> Iterator[TestClient]:
    main.app.dependency_overrides = {
        main.get_session: lambda: rrepo.s,
        main.get_watchlist: lambda: WL,
    }
    original = main.now
    main.now = lambda: NOW
    yield TestClient(main.app)
    main.now = original
    main.app.dependency_overrides = {}


def test_api(client: TestClient, rrepo: Repository) -> None:
    ingest_risks(rrepo, WL, FakeAdapter(), lambda: NOW)  # type: ignore[arg-type]
    r = client.get("/api/v1/instruments/XYZ/risks")
    assert r.status_code == 200 and r.json()["quanti_nuovi"] == 1
    assert client.get("/api/v1/instruments/NOPE/risks").status_code == 404
