"""Serie as-of: rendimenti totali dagli eventi, buchi, cambi, qualita' (ADR 0013)."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from iip.core.provenance import Nature, Provenance
from iip.dal.models import (
    CorporateAction,
    CorporateActionKind,
    PriceAdjustment,
    PriceBar,
    unique_splits,
)
from iip.engines.market import split_adjusted_closes
from iip.engines.series.returns import (
    ReturnKind,
    build_return_series,
    to_eur,
    weekdays_between,
)

NOW = datetime(2026, 12, 7, tzinfo=UTC)


def _ts(d: date, hours: int = 0) -> datetime:
    return datetime(d.year, d.month, d.day, tzinfo=UTC) + timedelta(hours=hours)


def bar(
    d: date,
    close: float,
    *,
    adj: PriceAdjustment = PriceAdjustment.RAW,
    source: str = "tiingo",
    currency: str = "USD",
    known: datetime | None = None,
    retrieved: datetime = NOW,
) -> PriceBar:
    known = known or _ts(d + timedelta(days=1))
    return PriceBar(
        instrument="X",
        trade_date=d,
        open=None,
        high=None,
        low=None,
        close=Decimal(str(close)),
        volume=None,
        currency=currency,
        adjustment=adj,
        provenance=Provenance(
            source_id=source,
            nature=Nature.OBSERVED,
            known_at=known,
            retrieved_at=max(retrieved, known),
        ),
    )


def action(
    d: date,
    kind: CorporateActionKind,
    value: float,
    *,
    source: str = "tiingo",
    currency: str | None = "USD",
    known: datetime | None = None,
) -> CorporateAction:
    known = known or _ts(d)
    return CorporateAction(
        instrument="X",
        ex_date=d,
        kind=kind,
        value=Decimal(str(value)),
        currency=currency if kind is CorporateActionKind.CASH_DIVIDEND else None,
        provenance=Provenance(
            source_id=source, nature=Nature.OBSERVED, known_at=known, retrieved_at=max(NOW, known)
        ),
    )


SPLIT, DIV = CorporateActionKind.SPLIT, CorporateActionKind.CASH_DIVIDEND


class TestKnownValues:
    def test_apple_four_for_one_split_2020(self) -> None:
        # Chiusure grezze AAPL: 28/8/2020 499,23 USD; 31/8/2020 129,04 USD (split 4:1).
        # Rendimento reale del 31/8/2020: +3,39%.
        s = build_return_series(
            [bar(date(2020, 8, 28), 499.23), bar(date(2020, 8, 31), 129.04)],
            [action(date(2020, 8, 31), SPLIT, 4)],
            NOW,
        )
        p = s.points[-1]
        assert p.split == 4
        assert p.price_return == pytest.approx(129.04 * 4 / 499.23 - 1, abs=1e-12)
        assert p.price_return == pytest.approx(0.0339, abs=1e-4)
        assert p.total_return == p.price_return

    def test_dividend_counts_in_total_return_only(self) -> None:
        s = build_return_series(
            [bar(date(2026, 3, 2), 100), bar(date(2026, 3, 3), 99)],
            [action(date(2026, 3, 3), DIV, 1.5)],
            NOW,
        )
        p = s.points[-1]
        assert p.price_return == pytest.approx(-0.01)
        assert p.total_return == pytest.approx(0.005)
        assert p.dividend == 1.5

    def test_split_and_dividend_same_day_dividend_is_per_new_share(self) -> None:
        s = build_return_series(
            [bar(date(2026, 3, 2), 100), bar(date(2026, 3, 3), 50)],
            [action(date(2026, 3, 3), SPLIT, 2), action(date(2026, 3, 3), DIV, 0.5)],
            NOW,
        )
        assert s.points[-1].total_return == pytest.approx(2 * (50 + 0.5) / 100 - 1)

    def test_event_on_missing_day_applies_to_next_session(self) -> None:
        s = build_return_series(
            [bar(date(2026, 3, 2), 100), bar(date(2026, 3, 4), 51)],
            [action(date(2026, 3, 3), SPLIT, 2)],
            NOW,
        )
        assert s.points[-1].price_return == pytest.approx(0.02)

    def test_levels_rebuilt_backwards_from_last_close(self) -> None:
        bars = [bar(date(2026, 3, 2), 100), bar(date(2026, 3, 3), 50), bar(date(2026, 3, 4), 55)]
        s = build_return_series(bars, [action(date(2026, 3, 3), SPLIT, 2)], NOW)
        lv = s.levels(ReturnKind.PRICE)
        assert lv[-1] == (date(2026, 3, 4), 55)
        assert lv[0][1] == pytest.approx(50)  # 100 / 2
        total = s.levels(ReturnKind.TOTAL)
        assert total == lv  # nessun dividendo

    def test_to_eur_known_value(self) -> None:
        s = build_return_series([bar(date(2026, 3, 2), 100), bar(date(2026, 3, 3), 100)], [], NOW)
        # Il dollaro si rafforza: da 1,10 a 1,00 USD per EUR -> +10% in euro.
        out, warns = to_eur(s, [(date(2026, 3, 2), 1.10), (date(2026, 3, 3), 1.00)])
        assert out == [(date(2026, 3, 3), pytest.approx(0.10))]
        assert warns == []

    def test_to_eur_missing_rate_excluded(self) -> None:
        s = build_return_series([bar(date(2026, 3, 2), 100), bar(date(2026, 3, 3), 100)], [], NOW)
        out, warns = to_eur(s, [(date(2026, 2, 1), 1.10)])
        assert out == [] and "cambio" in warns[0]


class TestNoLookAhead:
    def test_split_known_after_as_of_is_ignored(self) -> None:
        bars = [bar(date(2026, 3, 2), 100), bar(date(2026, 3, 3), 50)]
        late = [action(date(2026, 3, 3), SPLIT, 2, known=_ts(date(2026, 3, 20)))]
        as_of = _ts(date(2026, 3, 10))
        s = build_return_series(bars, late, as_of)
        assert s.points[-1].price_return == pytest.approx(-0.5)
        assert s.points[-1].flag is not None  # segnalato, non corretto in silenzio
        s2 = build_return_series(bars, late, NOW)
        assert s2.points[-1].price_return == pytest.approx(0)

    def test_bars_known_after_as_of_are_ignored(self) -> None:
        bars = [bar(date(2026, 3, 2), 100), bar(date(2026, 3, 3), 110)]
        s = build_return_series(bars, [], _ts(date(2026, 3, 3), 23))
        assert [p.trade_date for p in s.points] == [date(2026, 3, 2)]

    def test_actions_from_other_sources_are_ignored(self) -> None:
        bars = [bar(date(2026, 3, 2), 100), bar(date(2026, 3, 3), 99)]
        other = [action(date(2026, 3, 3), DIV, 1, source="yfinance")]
        assert build_return_series(bars, other, NOW).points[-1].dividend is None

    @settings(max_examples=60, deadline=None)
    @given(
        closes=st.lists(st.floats(10, 500), min_size=5, max_size=40),
        events=st.lists(
            st.tuples(st.integers(1, 39), st.sampled_from(["split", "div"]), st.floats(0.1, 4)),
            max_size=4,
        ),
        cut=st.integers(1, 38),
        noise=st.floats(0.5, 2.0),
    )
    def test_results_up_to_t_do_not_depend_on_later_data(
        self,
        closes: list[float],
        events: list[tuple[int, str, float]],
        cut: int,
        noise: float,
    ) -> None:
        """Cambiare tutti i dati successivi a T non cambia nulla fino a T."""
        days = [date(2025, 1, 6) + timedelta(days=i) for i in range(400)]
        days = [d for d in days if d.weekday() < 5][: len(closes)]
        cut = min(cut, len(days) - 1)
        t = days[cut]
        as_of = _ts(t + timedelta(days=1), 1)
        acts = [
            action(days[i], SPLIT if k == "split" else DIV, round(v, 2) if k == "div" else 2)
            for i, k, v in events
            if i < len(days)
        ]
        bars = [bar(d, round(c, 2)) for d, c in zip(days, closes, strict=True)]
        changed = [
            bar(d, round(c * noise, 2)) if d > t else bar(d, round(c, 2))
            for d, c in zip(days, closes, strict=True)
        ]
        changed_acts = [a for a in acts if a.ex_date <= t] + [
            action(d, DIV, 3.0) for d in days if d > t
        ]
        a = build_return_series(bars, acts, as_of)
        b = build_return_series(changed, changed_acts, as_of)
        assert a.points == b.points
        # e la serie as-of T coincide con quella completa troncata a T (rendimenti)
        full = build_return_series(bars, acts, NOW)
        assert a.returns() == [(d, r) for d, r in full.returns() if d <= t]


class TestGapsAndChecks:
    def test_holiday_kept_long_gap_excluded(self) -> None:
        bars = [
            bar(date(2026, 4, 2), 100),  # giovedi'
            bar(date(2026, 4, 7), 101),  # martedi': venerdi' e lunedi' festivi (2 giorni)
            bar(date(2026, 4, 15), 102),  # 5 giorni feriali mancanti
        ]
        s = build_return_series(bars, [], NOW)
        assert s.points[1].excluded is None and s.points[1].missing_weekdays == 2
        assert s.points[2].excluded is not None
        assert len(s.gaps) == 1 and s.gaps[0].missing_weekdays == 5
        assert [d for d, _ in s.returns()] == [date(2026, 4, 7)]
        assert s.quality.factors["buchi"] == 0.5

    def test_weekdays_between(self) -> None:
        assert weekdays_between(date(2026, 3, 6), date(2026, 3, 9)) == 0  # ven -> lun
        assert weekdays_between(date(2026, 3, 2), date(2026, 3, 6)) == 3

    def test_unknown_adjustment_rejected(self) -> None:
        with pytest.raises(ValueError, match="sconosciuta"):
            build_return_series([bar(date(2026, 3, 2), 1, adj=PriceAdjustment.UNKNOWN)], [], NOW)

    def test_mixed_sources_rejected(self) -> None:
        bars = [bar(date(2026, 3, 2), 1), bar(date(2026, 3, 3), 1, source="yfinance")]
        with pytest.raises(ValueError, match="fonti diverse"):
            build_return_series(bars, [], NOW)

    def test_foreign_currency_dividend_not_added(self) -> None:
        bars = [bar(date(2026, 3, 2), 100), bar(date(2026, 3, 3), 100)]
        s = build_return_series(bars, [action(date(2026, 3, 3), DIV, 1, currency="EUR")], NOW)
        assert s.points[-1].total_return == 0
        assert any("non sommato" in w for w in s.warnings)

    def test_split_adjusted_source_does_not_reapply_splits(self) -> None:
        y = PriceAdjustment.SPLIT
        bars = [
            bar(date(2026, 3, 2), 50, adj=y, source="yfinance"),
            bar(date(2026, 3, 3), 51, adj=y, source="yfinance"),
        ]
        acts = [action(date(2026, 3, 3), SPLIT, 2, source="yfinance")]
        s = build_return_series(bars, acts, NOW)
        assert s.points[-1].price_return == pytest.approx(0.02)
        assert s.quality.factors["rettifica"] == 0.9

    def test_dividend_adjusted_source_has_no_price_return(self) -> None:
        a = PriceAdjustment.SPLIT_DIVIDEND
        bars = [bar(date(2026, 3, 2), 50, adj=a), bar(date(2026, 3, 3), 51, adj=a)]
        s = build_return_series(bars, [], NOW)
        assert s.points[-1].price_return is None
        assert s.points[-1].total_return == pytest.approx(0.02)
        with pytest.raises(ValueError):
            s.levels(ReturnKind.PRICE)

    def test_quality_full_for_clean_recent_series(self) -> None:
        days = [date(2026, 11, 2) + timedelta(days=i) for i in range(35)]
        bars = [bar(d, 100 + i) for i, d in enumerate(days) if d.weekday() < 5]
        s = build_return_series(bars, [], _ts(date(2026, 12, 7)), agreeing_sources=2)
        assert s.quality.coverage == 1.0
        assert s.quality.score == pytest.approx(0.9 * 0.85)  # natura observed x terza parte
        stale = build_return_series(bars, [], _ts(date(2027, 1, 30)), agreeing_sources=2)
        assert stale.quality.factors["aggiornamento"] == 0.8


class TestSameEventFromTwoSources:
    """Lo split Nvidia del 10/6/2024 e' riportato da Tiingo e da yfinance con lo stesso
    istante di conoscenza: l'archivio ora restituisce entrambe le righe (ADR 0013)."""

    def test_raw_series_uses_its_own_split(self) -> None:
        # Chiusure grezze NVDA: 7/6/2024 1208,88 USD; 10/6/2024 121,79 USD (split 10:1).
        s = build_return_series(
            [bar(date(2024, 6, 7), 1208.88), bar(date(2024, 6, 10), 121.79)],
            [
                action(date(2024, 6, 10), SPLIT, 10, source="yfinance"),
                action(date(2024, 6, 10), SPLIT, 10, source="tiingo"),
            ],
            NOW,
        )
        assert s.points[1].total_return == pytest.approx(121.79 * 10 / 1208.88 - 1)
        assert s.points[1].split == 10  # non 100

    def test_split_users_count_each_event_once(self) -> None:
        both = [
            action(date(2024, 6, 10), SPLIT, 10, source="yfinance"),
            action(date(2024, 6, 10), SPLIT, 10, source="tiingo"),
        ]
        closes = split_adjusted_closes(
            [bar(date(2024, 6, 7), 1208.88), bar(date(2024, 6, 10), 121.79)], both
        )
        assert closes[0][1] == pytest.approx(120.888)
        assert len(unique_splits(both)) == 1
