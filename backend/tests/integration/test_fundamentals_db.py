"""Dal database ai bilanci normalizzati: lettura as-of e ricostruzione dei Fact."""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal

import pytest

from iip.db.repository import Repository
from iip.engines.fundamentals.concepts import ALL_CONCEPTS, Item
from iip.engines.fundamentals.ratios import compute_ratios
from iip.engines.fundamentals.statements import build_history
from tests.integration.conftest import URL  # noqa: F401
from tests.unit.engines_helpers import NOW, US, fact, us_year

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not URL, reason="IIP_TEST_DATABASE_URL non impostata"),
]


def test_subject_facts_roundtrip_and_as_of(repo: Repository) -> None:
    restated = fact("us-gaap:Revenues", 1050, 2024, filed=date(2026, 2, 20), ref="10-K/A")
    facts = us_year(2023) + us_year(2024) + [restated]
    facts.append(fact("us-gaap:Revenues", 7, 2024, subject="CIK0000000002"))
    assert repo.add_facts(facts) == len(facts)

    early = datetime(2025, 6, 1, tzinfo=UTC)
    loaded = repo.subject_facts_as_of(US, ALL_CONCEPTS, early)
    assert {f.subject for f in loaded} == {US}
    h = build_history(loaded, US, early)
    assert h.years[-1].get(Item.REVENUE) == Decimal("1100.0")
    assert h.years[-1].values[Item.REVENUE].known_at == datetime(2025, 2, 15, tzinfo=UTC)

    later = build_history(repo.subject_facts_as_of(US, ALL_CONCEPTS, NOW), US, NOW)
    assert later.years[-1].get(Item.REVENUE) == Decimal(1050)
    roe = next(
        r for r in compute_ratios(later) if r.name == "roe" and r.fiscal_year_end.year == 2024
    )
    assert roe.value is not None


def test_naive_as_of_rejected(repo: Repository) -> None:
    with pytest.raises(ValueError, match="fuso"):
        repo.subject_facts_as_of(US, ["us-gaap:Revenues"], datetime(2025, 1, 1))  # noqa: DTZ001
