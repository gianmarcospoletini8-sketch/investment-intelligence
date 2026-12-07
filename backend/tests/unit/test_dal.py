from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from iip.core.provenance import License, Nature, Provenance, SourceTier
from iip.dal import quality
from iip.dal.adapters import sec_edgar
from iip.dal.asof import facts_as_of
from iip.dal.contracts import Domain, ProviderError, ProviderInfo
from iip.dal.models import CorporateAction, CorporateActionKind, PriceAdjustment, PriceBar
from iip.dal.ratelimit import RateLimiter
from iip.dal.reconcile import reconcile_closes
from iip.dal.registry import NoProviderAvailable, Registry
from iip.dal.validation import validate_price_series
from tests.conftest import FIXED_NOW, load_json

NY_AFTER = lambda y, m, d: datetime(y, m, d, 12, tzinfo=UTC)  # noqa: E731


class TestAsOf:
    """Prevenzione del look-ahead bias: la vista 'as of' vede solo cio' che era depositato."""

    @pytest.fixture
    def facts(self, clock: object) -> list:  # type: ignore[type-arg]
        return sec_edgar.parse_company_facts(
            load_json("sec_companyfacts_example.json"),
            clock,  # type: ignore[arg-type]
        ).facts

    def _fy23_revenue(self, facts: list, t: datetime) -> list[Decimal]:  # type: ignore[type-arg]
        return [
            f.value
            for f in facts_as_of(facts, t)
            if f.metric == "us-gaap:Revenues" and f.period.end == date(2023, 12, 31)
        ]

    def test_before_first_filing_nothing_is_known(self, facts: list) -> None:  # type: ignore[type-arg]
        assert self._fy23_revenue(facts, NY_AFTER(2024, 1, 31)) == []

    def test_filing_day_itself_is_not_usable(self, facts: list) -> None:  # type: ignore[type-arg]
        # Depositato il 2024-02-01: alla chiusura di quel giorno non e' ancora utilizzabile.
        assert self._fy23_revenue(facts, datetime(2024, 2, 1, 21, tzinfo=UTC)) == []

    def test_original_value_before_restatement(self, facts: list) -> None:  # type: ignore[type-arg]
        assert self._fy23_revenue(facts, NY_AFTER(2024, 6, 1)) == [Decimal(1000000)]

    def test_restated_value_after_restatement(self, facts: list) -> None:  # type: ignore[type-arg]
        assert self._fy23_revenue(facts, NY_AFTER(2025, 6, 1)) == [Decimal(1010000)]

    def test_future_data_invisible(self, facts: list) -> None:  # type: ignore[type-arg]
        visible = facts_as_of(facts, NY_AFTER(2024, 6, 1))
        assert all(f.provenance.known_at <= NY_AFTER(2024, 6, 1) for f in visible)
        assert not any(f.period.end == date(2024, 12, 31) for f in visible)

    def test_naive_rejected(self, facts: list) -> None:  # type: ignore[type-arg]
        with pytest.raises(ValueError):
            facts_as_of(facts, datetime(2025, 1, 1))  # noqa: DTZ001


def bar(d: int, close: str, source: str = "a", **kw: str) -> PriceBar:
    day = date(2026, 11, d)
    return PriceBar(
        instrument="EXMPL",
        trade_date=day,
        open=Decimal(kw.get("open", close)),
        high=Decimal(kw.get("high", close)),
        low=Decimal(kw.get("low", close)),
        close=Decimal(close),
        volume=Decimal(kw.get("volume", "100")),
        currency=kw.get("currency", "USD"),
        adjustment=PriceAdjustment(kw.get("adjustment", "raw")),
        provenance=Provenance(
            source_id=source,
            nature=Nature.OBSERVED,
            known_at=FIXED_NOW - timedelta(days=30),
            retrieved_at=FIXED_NOW,
        ),
    )


class TestValidation:
    def test_good_series(self) -> None:
        out = validate_price_series([bar(2, "10"), bar(3, "10.5")], [], FIXED_NOW)
        assert len(out.accepted) == 2 and not out.quarantined

    @pytest.mark.parametrize(
        ("kw", "reason"),
        [
            ({"high": "9", "low": "11"}, "massimo inferiore"),
            ({"low": "10.5", "high": "12"}, "chiusura fuori"),
            ({"volume": "-1"}, "volume negativo"),
        ],
    )
    def test_bad_bar(self, kw: dict[str, str], reason: str) -> None:
        out = validate_price_series([bar(2, "10", **kw)], [], FIXED_NOW)
        assert not out.accepted and reason in out.quarantined[0].reason

    def test_jump_without_split_is_quarantined(self) -> None:
        out = validate_price_series([bar(2, "100"), bar(3, "40")], [], FIXED_NOW)
        assert len(out.quarantined) == 1 and "senza split" in out.quarantined[0].reason

    def test_jump_with_split_is_accepted(self) -> None:
        split = CorporateAction(
            instrument="EXMPL",
            ex_date=date(2026, 11, 3),
            kind=CorporateActionKind.SPLIT,
            value=Decimal(2),
            currency=None,
            provenance=bar(3, "50").provenance,
        )
        out = validate_price_series([bar(2, "100"), bar(3, "50")], [split], FIXED_NOW)
        assert len(out.accepted) == 2


class TestReconcile:
    def test_agree_disagree_single(self) -> None:
        primary = [bar(2, "100"), bar(3, "101"), bar(4, "102")]
        secondary = [bar(2, "100.2", "b"), bar(3, "105", "b"), bar(5, "103", "b")]
        r = reconcile_closes(primary, secondary, FIXED_NOW)
        assert [b.trade_date.day for b in r.agreed] == [2]
        assert [q.entity for q in r.quarantined] == ["EXMPL@2026-11-03"]
        assert sorted(b.trade_date.day for b in r.single_source) == [4, 5]
        assert r.coverage_agreed == pytest.approx(1 / 4)

    def test_unknown_adjustment_is_not_compared(self) -> None:
        r = reconcile_closes([bar(2, "100")], [bar(2, "50", "b", adjustment="unknown")], FIXED_NOW)
        assert r.not_comparable == 1 and not r.quarantined and len(r.single_source) == 1

    def test_raw_vs_split_adjusted(self) -> None:
        split = CorporateAction(
            instrument="EXMPL",
            ex_date=date(2026, 11, 4),
            kind=CorporateActionKind.SPLIT,
            value=Decimal(2),
            currency=None,
            provenance=bar(4, "50").provenance,
        )
        primary = [bar(3, "100"), bar(5, "51")]  # grezzi: prima e dopo lo split
        secondary = [bar(3, "50", "b", adjustment="split"), bar(5, "51", "b", adjustment="split")]
        r = reconcile_closes(primary, secondary, FIXED_NOW, splits=[split])
        # Il 3 novembre (prima dello split) il grezzo diviso per 2 coincide con il rettificato.
        assert [b.trade_date.day for b in r.agreed] == [3, 5]
        assert r.not_comparable == 0 and not r.quarantined

    def test_raw_vs_split_adjusted_counts_duplicate_split_once(self) -> None:
        split = CorporateAction(
            instrument="EXMPL",
            ex_date=date(2026, 11, 4),
            kind=CorporateActionKind.SPLIT,
            value=Decimal(10),
            currency=None,
            provenance=bar(4, "50").provenance,
        )
        twice = [split, split.model_copy(update={"provenance": bar(4, "50", "b").provenance})]
        primary = [bar(3, "1200")]
        secondary = [bar(3, "120", "b", adjustment="split")]
        r = reconcile_closes(primary, secondary, FIXED_NOW, splits=twice)
        assert len(r.agreed) == 1 and not r.quarantined

    def test_raw_vs_split_adjusted_wrong_level_is_quarantined(self) -> None:
        split = CorporateAction(
            instrument="EXMPL",
            ex_date=date(2026, 11, 4),
            kind=CorporateActionKind.SPLIT,
            value=Decimal(2),
            currency=None,
            provenance=bar(4, "50").provenance,
        )
        r = reconcile_closes(
            [bar(3, "100")], [bar(3, "60", "b", adjustment="split")], FIXED_NOW, splits=[split]
        )
        assert len(r.quarantined) == 1

    def test_currency_mismatch(self) -> None:
        r = reconcile_closes([bar(2, "100")], [bar(2, "100", "b", currency="EUR")], FIXED_NOW)
        assert "valute diverse" in r.quarantined[0].reason


class TestQuality:
    def test_official_fresh_agreed_is_one(self) -> None:
        assert quality.quality_score(Nature.OFFICIAL, SourceTier.OFFICIAL, 2, 0, False) == 1.0

    @given(
        nature=st.sampled_from(list(Nature)),
        tier=st.sampled_from(list(SourceTier)),
        agree=st.integers(0, 5),
        age=st.floats(0, 5000),
        est=st.booleans(),
    )
    def test_bounds_and_monotonic_in_age(
        self, nature: Nature, tier: SourceTier, agree: int, age: float, est: bool
    ) -> None:
        q = quality.quality_score(nature, tier, agree, age, est)
        assert 0.0 <= q <= 1.0
        assert quality.quality_score(nature, tier, agree, age + 100, est) <= q

    def test_disagreement_lowers_score(self) -> None:
        args = (Nature.OBSERVED, SourceTier.THIRD_PARTY)
        assert quality.quality_score(*args, 0, 0, False) < quality.quality_score(*args, 2, 0, False)


class FakeProvider:
    def __init__(self, sid: str, fail: bool):
        self._info = ProviderInfo(
            source_id=sid,
            name=sid,
            tier=SourceTier.THIRD_PARTY,
            license=License.PERSONAL,
            domains=frozenset({Domain.PRICES_US}),
            max_requests_per_second=1,
            homepage="https://example.test",
        )
        self.fail = fail

    @property
    def info(self) -> ProviderInfo:
        return self._info

    def ping(self) -> str:
        if self.fail:
            raise ProviderError("giu'")
        return self._info.source_id


class TestRegistry:
    def test_fallback(self) -> None:
        reg = Registry({Domain.PRICES_US: ["p1", "p2"]})
        reg.register(FakeProvider("p1", fail=True))
        reg.register(FakeProvider("p2", fail=False))
        res = reg.call(Domain.PRICES_US, lambda p: p.ping())  # type: ignore[attr-defined]
        assert res.value == "p2" and [a.ok for a in res.attempts] == [False, True]

    def test_all_fail(self) -> None:
        reg = Registry({Domain.PRICES_US: ["p1"]})
        reg.register(FakeProvider("p1", fail=True))
        with pytest.raises(NoProviderAvailable, match="giu'"):
            reg.call(Domain.PRICES_US, lambda p: p.ping())  # type: ignore[attr-defined]

    def test_wrong_domain_not_routed(self) -> None:
        reg = Registry({Domain.FX: ["p1"]})
        reg.register(FakeProvider("p1", fail=False))
        assert reg.route(Domain.FX) == []

    def test_duplicate(self) -> None:
        reg = Registry({})
        reg.register(FakeProvider("p1", fail=False))
        with pytest.raises(ValueError):
            reg.register(FakeProvider("p1", fail=False))


def test_rate_limiter_spaces_calls() -> None:
    t = [0.0]
    waits: list[float] = []

    def sleep(s: float) -> None:
        waits.append(s)
        t[0] += s

    rl = RateLimiter(2.0, clock=lambda: t[0], sleep=sleep)
    for _ in range(3):
        rl.acquire()
    assert waits == [0.5, 0.5]
