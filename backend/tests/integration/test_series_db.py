"""Serie as-of lette dal database: fonte, eventi, concordanza, capitalizzazione, TTM."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest

from iip.analysis.series import series_report
from iip.core.periods import Period, PeriodType
from iip.core.provenance import Nature, Provenance, SourceTier
from iip.core.units import Unit, UnitKind
from iip.dal.adapters import ecb_fx, stooq, yahoo
from iip.dal.models import CorporateAction, CorporateActionKind, Fact, PriceAdjustment, PriceBar
from iip.db.repository import Repository
from tests.integration.conftest import URL  # noqa: F401
from tests.unit.engines_helpers import US, us_year

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not URL, reason="IIP_TEST_DATABASE_URL non impostata"),
]

AS_OF = datetime(2026, 3, 31, 23, 0, tzinfo=UTC)
DAYS = [d for d in (date(2026, 1, 5) + timedelta(days=i) for i in range(80)) if d.weekday() < 5]


def _t(d: date) -> datetime:
    return datetime(d.year, d.month, d.day, 22, tzinfo=UTC)


def _bar(d: date, close: float, source: str, adj: PriceAdjustment) -> PriceBar:
    return PriceBar(
        instrument="EXMPL",
        trade_date=d,
        open=None,
        high=None,
        low=None,
        close=Decimal(str(close)),
        volume=None,
        currency="USD",
        adjustment=adj,
        provenance=Provenance(
            source_id=source, nature=Nature.OBSERVED, known_at=_t(d), retrieved_at=_t(d)
        ),
    )


def loaded_actions(repo: Repository, instrument: str) -> list[CorporateAction]:
    return repo.actions_as_of(instrument, AS_OF)


@pytest.fixture
def loaded(repo: Repository) -> Repository:
    repo.upsert_source(stooq.INFO)
    repo.upsert_source(ecb_fx.INFO)
    repo.upsert_source(yahoo.INFO)
    split_day = date(2026, 2, 2)
    closes = [(d, 100.0 + i if d < split_day else (100.0 + i) / 2) for i, d in enumerate(DAYS)]
    repo.add_bars([_bar(d, c, "tiingo", PriceAdjustment.RAW) for d, c in closes], "agreed")
    repo.add_bars([_bar(d, 1.0, "stooq", PriceAdjustment.UNKNOWN) for d in DAYS], "single_source")
    prov = Provenance(
        source_id="tiingo",
        nature=Nature.OBSERVED,
        known_at=_t(split_day),
        retrieved_at=_t(split_day),
    )
    repo.add_actions(
        [
            CorporateAction(
                instrument="EXMPL",
                ex_date=split_day,
                kind=CorporateActionKind.SPLIT,
                value=Decimal(2),
                currency=None,
                provenance=prov,
            ),
            CorporateAction(
                instrument="EXMPL",
                ex_date=date(2026, 3, 2),
                kind=CorporateActionKind.CASH_DIVIDEND,
                value=Decimal("0.5"),
                currency="USD",
                provenance=prov.model_copy(
                    update={
                        "known_at": _t(date(2026, 2, 20)),
                        "retrieved_at": _t(date(2026, 2, 20)),
                    }
                ),
            ),
        ]
    )
    # gli stessi eventi riportati da yfinance con lo stesso istante di conoscenza (come
    # lo split Nvidia del 10/6/2024): la serie di Tiingo deve continuare a vederli
    tiingo_events = [a for a in loaded_actions(repo, "EXMPL") if a.provenance.source_id == "tiingo"]
    repo.add_actions(
        [
            a.model_copy(
                update={"provenance": a.provenance.model_copy(update={"source_id": "yfinance"})}
            )
            for a in tiingo_events
        ]
    )
    filed = datetime(2026, 1, 25, tzinfo=UTC)
    shares = Fact(
        subject=US,
        metric="dei:EntityCommonStockSharesOutstanding",
        value=Decimal(1000),
        unit=Unit(kind=UnitKind.SHARES, label="shares"),
        period=Period(type=PeriodType.INSTANT, end=date(2026, 1, 20)),
        provenance=Provenance(
            source_id="sec_edgar",
            source_ref="10-K",
            nature=Nature.OFFICIAL,
            known_at=filed,
            retrieved_at=filed,
        ),
    )
    repo.add_facts([*us_year(2024), *us_year(2025), shares])
    return repo


def test_series_report(loaded: Repository) -> None:
    rep = series_report(loaded, "EXMPL", ["stooq", "tiingo"], US, AS_OF)
    assert rep["fonte"] == "tiingo"  # stooq ha rettifica sconosciuta
    assert any("stooq" in a for a in rep["avvisi"])
    assert rep["split"] == [{"data": "2026-02-02", "rapporto": 2.0}]
    assert rep["dividendi"] == [{"data": "2026-03-02", "per_azione": 0.5}]
    assert rep["buchi"] == []
    assert rep["qualita"]["factors"]["fonte"] == pytest.approx(0.9 * 0.85)
    last = loaded.bars_as_of("EXMPL", DAYS[-1], DAYS[-1], AS_OF)["tiingo"][0]
    mc = rep["capitalizzazione"]
    assert mc["split_factor"] == 2 and mc["value"] == pytest.approx(2000 * float(last.close))
    assert rep["ttm"]["al"] == "2025-12-31"  # solo esercizi annuali: TTM = ultimo esercizio
    price_cum = rep["rendimento_prezzo_cumulato"]
    first_close = 100.0 / 2  # livello rettificato del primo giorno
    assert price_cum == pytest.approx(float(last.close) / first_close - 1)


def test_series_as_of_before_split_is_not_adjusted(loaded: Repository) -> None:
    early = datetime(2026, 1, 30, 23, tzinfo=UTC)
    rep = series_report(loaded, "EXMPL", ["tiingo"], US, early)
    assert rep["split"] == [] and rep["al"] == "2026-01-30"
    assert rep["capitalizzazione"]["split_factor"] == 1


def test_repository_helpers(loaded: Repository) -> None:
    assert loaded.source_tier("tiingo") is SourceTier.THIRD_PARTY
    assert loaded.source_tier("nessuna") is None
    acts = loaded.actions_as_of("EXMPL", AS_OF)
    assert sorted((a.kind.value, a.provenance.source_id) for a in acts) == [
        ("cash_dividend", "tiingo"),
        ("cash_dividend", "yfinance"),
        ("split", "tiingo"),
        ("split", "yfinance"),
    ]
    counts = loaded.bar_reconciliation("EXMPL", "tiingo", DAYS[0], DAYS[-1], AS_OF)
    assert counts == {"agreed": len(DAYS)}


def test_technical_report(loaded: Repository) -> None:
    from iip.analysis.technical import technical_report
    from iip.core.watchlist import WatchedInstrument, Watchlist

    wl = Watchlist(
        instruments=[
            WatchedInstrument(
                id="EXMPL", currency="USD", sources={"tiingo": "EXMPL"}, benchmark="BENCH"
            )
        ]
    )
    rep = technical_report(loaded, wl, "EXMPL", AS_OF)
    assert rep["fonte"] == "tiingo" and rep["benchmark"] is None
    assert "BENCH" in rep["indicators"][-1]["reason"]
    sma20 = next(i for i in rep["indicators"] if i["name"] == "sma_20")
    # prezzi rettificati per lo split: nessun salto a meta' febbraio nella media
    assert rep["close"][0] == pytest.approx(50.0)
    assert sma20["latest_stable"]
