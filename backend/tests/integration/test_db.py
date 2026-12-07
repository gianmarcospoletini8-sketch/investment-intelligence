"""Test sul database reale: migrazione, vincoli di tracciabilita', sola aggiunta, vista as-of.

Richiede IIP_TEST_DATABASE_URL (database vuoto dedicato ai test). In CI e' un servizio
PostgreSQL 16; in locale si puo' usare il container di docker compose.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, IntegrityError

from iip.core.periods import Period, PeriodType
from iip.core.provenance import License, Nature, Provenance, SourceTier
from iip.core.units import parse_xbrl_unit
from iip.dal.adapters import sec_edgar, tiingo
from iip.dal.contracts import Domain, ProviderInfo
from iip.dal.models import Fact
from iip.db.repository import Repository
from tests.conftest import load_json
from tests.integration.conftest import URL  # noqa: F401

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not URL, reason="IIP_TEST_DATABASE_URL non impostata"),
]


def raw_insert(repo: Repository, **overrides: object) -> None:
    values: dict[str, object] = dict(
        subject="S",
        metric="m",
        value=1,
        unit_kind="money",
        unit_label="USD",
        unit_scale=1,
        currency="USD",
        period_type="year",
        period_start=date(2024, 1, 1),
        period_end=date(2024, 12, 31),
        nature="official",
        source_id="sec_edgar",
        source_ref="r",
        known_at=datetime(2025, 1, 1, tzinfo=UTC),
        known_at_is_estimated=False,
        retrieved_at=datetime(2025, 1, 2, tzinfo=UTC),
    )
    values.update(overrides)
    cols = ", ".join(values)
    params = ", ".join(f":{k}" for k in values)
    repo.s.execute(text(f"INSERT INTO fact ({cols}) VALUES ({params})"), values)  # noqa: S608


@pytest.mark.parametrize(
    ("overrides", "constraint"),
    [
        ({"currency": None}, "fact_money_has_currency"),
        ({"known_at": datetime(2025, 2, 1, tzinfo=UTC)}, "fact_known_before_retrieved"),
        ({"nature": "derived"}, "fact_derived_has_run"),
        ({"nature": "guess"}, "fact_nature_check"),
        ({"period_type": "instant"}, "fact_instant_shape"),
        ({"source_id": "sconosciuta"}, "fact_source_id_fkey"),
    ],
)
def test_constraints(repo: Repository, overrides: dict[str, object], constraint: str) -> None:
    with pytest.raises(IntegrityError, match=constraint):
        raw_insert(repo, **overrides)


def test_append_only(repo: Repository) -> None:
    raw_insert(repo)
    with pytest.raises(DBAPIError, match="sola aggiunta"):
        repo.s.execute(text("UPDATE fact SET value = 2"))


def test_ingest_is_idempotent_and_as_of_respects_restatement(repo: Repository) -> None:
    facts = sec_edgar.parse_company_facts(load_json("sec_companyfacts_example.json")).facts
    assert repo.add_facts(facts) == 7
    assert repo.add_facts(facts) == 0  # stesse versioni: nulla di nuovo

    def fy23(t: datetime) -> list[Decimal]:
        rows = repo.facts_as_of("CIK0000000001", "us-gaap:Revenues", t)
        return [r["value"] for r in rows if r["period_end"] == date(2023, 12, 31)]  # type: ignore[misc]

    assert fy23(datetime(2024, 1, 15, tzinfo=UTC)) == []
    assert fy23(datetime(2024, 6, 1, tzinfo=UTC)) == [Decimal(1000000)]
    assert fy23(datetime(2025, 6, 1, tzinfo=UTC)) == [Decimal(1010000)]


def test_official_nature_refused_for_third_party_source(repo: Repository) -> None:
    now = datetime(2026, 1, 1, tzinfo=UTC)
    fact = Fact(
        subject="X",
        metric="m",
        value=Decimal(1),
        unit=parse_xbrl_unit("USD"),
        period=Period(type=PeriodType.INSTANT, end=date(2025, 1, 1)),
        provenance=Provenance(
            source_id="tiingo", nature=Nature.OFFICIAL, known_at=now, retrieved_at=now
        ),
    )
    with pytest.raises(ValueError, match="official"):
        repo.add_facts([fact])


def test_unregistered_source_refused(repo: Repository) -> None:
    info = ProviderInfo(
        source_id="nuova",
        name="n",
        tier=SourceTier.UNOFFICIAL,
        license=License.PERSONAL,
        domains=frozenset({Domain.PRICES_EU}),
        max_requests_per_second=1,
        homepage="h",
    )
    bars = tiingo.parse_prices("EXMPL", load_json("tiingo_prices_example.json"), "USD").bars
    moved = [
        b.model_copy(
            update={"provenance": b.provenance.model_copy(update={"source_id": info.source_id})}
        )
        for b in bars
    ]
    with pytest.raises(ValueError, match="non registrata"):
        repo.add_bars(moved, "unchecked")
    assert repo.add_bars(bars, "single_source") == 3


def test_listing_events_and_point_in_time_universe(repo: Repository) -> None:
    from iip.dal.adapters import esma_firds
    from iip.dal.universe import universe_as_of
    from tests.conftest import FIXTURES

    repo.upsert_source(esma_firds.INFO)
    content = (FIXTURES / "FULINS_E_20261205_01of01.zip").read_bytes()
    events = esma_firds.events_from_records(
        list(esma_firds.records_from_zip(content)), date(2026, 12, 5), "FULINS_E_x"
    )
    assert repo.add_listing_events(events) == 3
    assert repo.add_listing_events(events) == 0
    t = datetime(2026, 12, 7, tzinfo=UTC)
    loaded = repo.listing_events_known_at(t)
    assert universe_as_of(loaded, t) == {("ISIN:XX0000000001", "XMIL")}
    # Prima della pubblicazione del file nulla era noto.
    assert repo.listing_events_known_at(datetime(2026, 12, 5, tzinfo=UTC)) == []
    with pytest.raises(DBAPIError, match="sola aggiunta"):
        repo.s.execute(text("DELETE FROM listing_event"))


def test_missing_event_must_be_estimated(repo: Repository) -> None:
    with pytest.raises(IntegrityError, match="listing_missing_is_estimated"):
        repo.s.execute(
            text(
                "INSERT INTO listing_event (instrument, venue, event_type, event_date, "
                "source_id, nature, known_at, known_at_is_estimated, retrieved_at) VALUES "
                "('X','V','missing','2026-01-01','sec_edgar','official',now(),false,now())"
            )
        )


def test_large_batches_are_split(repo: Repository) -> None:
    # Bilanci come quelli di Apple superano il limite di 65535 parametri di PostgreSQL
    # se inseriti in un'unica istruzione: si inserisce a blocchi.
    repo.upsert_source(sec_edgar.INFO)
    now = datetime(2026, 1, 1, tzinfo=UTC)
    facts = [
        Fact(
            subject="CIK1",
            metric=f"m{i % 7}",
            value=Decimal(i),
            unit=parse_xbrl_unit("USD"),
            period=Period(type=PeriodType.INSTANT, end=date(2000, 1, 1) + timedelta(days=i)),
            provenance=Provenance(
                source_id="sec_edgar", nature=Nature.OFFICIAL, known_at=now, retrieved_at=now
            ),
        )
        for i in range(5000)
    ]
    assert repo.add_facts(facts) == 5000
    assert repo.add_facts(facts) == 0  # gia' presenti: nessun duplicato
    assert repo.fact_end_range("CIK1", "m0") == (
        date(2000, 1, 1),
        date(2000, 1, 1) + timedelta(days=4998),
    )
    assert repo.fact_end_range("CIK1", "nessuna") == (None, None)
