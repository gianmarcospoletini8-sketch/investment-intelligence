from datetime import UTC, date, datetime, timedelta

import pytest

from iip.core.periods import (
    NEW_YORK,
    Period,
    PeriodType,
    classify_duration,
    next_day_start,
    period_from_start,
)
from iip.core.provenance import Nature, Provenance, SourceTier, check_nature_against_tier
from iip.core.units import Unit, UnitKind, parse_fred_unit, parse_xbrl_unit

NOW = datetime(2026, 12, 6, tzinfo=UTC)


class TestProvenance:
    def test_valid(self) -> None:
        p = Provenance(source_id="x", nature=Nature.OFFICIAL, known_at=NOW, retrieved_at=NOW)
        assert p.known_at_is_estimated is False

    def test_naive_datetime_rejected(self) -> None:
        with pytest.raises(ValueError, match="fuso orario"):
            Provenance(
                source_id="x",
                nature=Nature.OFFICIAL,
                known_at=datetime(2026, 1, 1),  # noqa: DTZ001
                retrieved_at=NOW,
            )

    def test_known_after_retrieved_rejected(self) -> None:
        with pytest.raises(ValueError, match="successivo"):
            Provenance(
                source_id="x",
                nature=Nature.OFFICIAL,
                known_at=NOW + timedelta(days=1),
                retrieved_at=NOW,
            )

    def test_empty_source_rejected(self) -> None:
        with pytest.raises(ValueError, match="source_id"):
            Provenance(source_id=" ", nature=Nature.OFFICIAL, known_at=NOW, retrieved_at=NOW)

    def test_official_requires_official_tier(self) -> None:
        check_nature_against_tier(Nature.OFFICIAL, SourceTier.OFFICIAL)
        check_nature_against_tier(Nature.OBSERVED, SourceTier.UNOFFICIAL)
        with pytest.raises(ValueError):
            check_nature_against_tier(Nature.OFFICIAL, SourceTier.THIRD_PARTY)


class TestUnits:
    @pytest.mark.parametrize(
        ("raw", "kind", "currency"),
        [
            ("USD", UnitKind.MONEY, "USD"),
            ("EUR", UnitKind.MONEY, "EUR"),
            ("USD/shares", UnitKind.MONEY_PER_SHARE, "USD"),
            ("shares", UnitKind.SHARES, None),
            ("pure", UnitKind.RATIO, None),
            ("Years", UnitKind.OTHER, None),
        ],
    )
    def test_xbrl(self, raw: str, kind: UnitKind, currency: str | None) -> None:
        u = parse_xbrl_unit(raw)
        assert (u.kind, u.currency) == (kind, currency)

    def test_money_requires_currency(self) -> None:
        with pytest.raises(ValueError, match="valuta"):
            Unit(kind=UnitKind.MONEY, label="x")

    def test_unknown_currency_rejected(self) -> None:
        with pytest.raises(ValueError, match="non riconosciuta"):
            Unit(kind=UnitKind.MONEY, currency="XXQ", label="x")

    @pytest.mark.parametrize(
        ("raw", "kind", "currency", "scale"),
        [
            ("Billions of Dollars", UnitKind.MONEY, "USD", 1e9),
            ("Billions of Chained 2017 Dollars", UnitKind.MONEY, "USD", 1e9),
            ("Percent", UnitKind.PERCENT, None, 1.0),
            ("Index 2015=100", UnitKind.INDEX, None, 1.0),
            ("U.S. Dollars to One Euro", UnitKind.FX_RATE, "USD", 1.0),
            ("Thousands of Persons", UnitKind.OTHER, None, 1e3),
        ],
    )
    def test_fred(self, raw: str, kind: UnitKind, currency: str | None, scale: float) -> None:
        u = parse_fred_unit(raw)
        assert (u.kind, u.currency, u.scale) == (kind, currency, scale)


class TestPeriods:
    @pytest.mark.parametrize(
        ("start", "end", "expected"),
        [
            (None, date(2024, 12, 31), PeriodType.INSTANT),
            (date(2024, 1, 1), date(2024, 12, 31), PeriodType.YEAR),
            (date(2024, 7, 1), date(2024, 9, 30), PeriodType.QUARTER),
            (date(2024, 1, 1), date(2024, 6, 30), PeriodType.HALF_YEAR),
            (date(2024, 2, 1), date(2024, 2, 29), PeriodType.MONTH),
            (date(2024, 1, 1), date(2024, 3, 15), PeriodType.OTHER),
        ],
    )
    def test_classify(self, start: date | None, end: date, expected: PeriodType) -> None:
        assert classify_duration(start, end) is expected

    def test_instant_has_no_start(self) -> None:
        with pytest.raises(ValueError):
            Period(type=PeriodType.INSTANT, start=date(2024, 1, 1), end=date(2024, 1, 1))

    def test_quarter_from_start(self) -> None:
        p = period_from_start(date(2024, 10, 1), "Q")
        assert (p.type, p.end) == (PeriodType.QUARTER, date(2024, 12, 31))

    def test_next_day_start_is_after_close(self) -> None:
        t = next_day_start(date(2024, 2, 1), NEW_YORK)
        assert t.astimezone(UTC) == datetime(2024, 2, 2, 5, 0, tzinfo=UTC)
