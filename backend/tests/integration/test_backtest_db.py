"""Backtest letto dal database: versioni dei prezzi, uscite dal listino, registro delle prove
e della cassaforte in calc_run (ADR 0016)."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import numpy as np
import pytest

from iip.analysis.backtest import run_backtest
from iip.core.periods import NEW_YORK, next_day_start
from iip.core.provenance import Nature, Provenance
from iip.core.watchlist import WatchedInstrument, Watchlist
from iip.dal.adapters import esma_firds
from iip.dal.models import PriceAdjustment, PriceBar
from iip.dal.universe import ListingEvent, ListingEventType
from iip.db.repository import Repository
from iip.engines.backtest.study import StudySpec
from tests.integration.conftest import URL  # noqa: F401

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not URL, reason="IIP_TEST_DATABASE_URL non impostata"),
]

AS_OF = datetime(2026, 11, 30, 23, tzinfo=UTC)
DAYS = [d for d in (date(2023, 1, 2) + timedelta(days=i) for i in range(1430)) if d.weekday() < 5]
DAYS = [d for d in DAYS if d <= date(2026, 11, 27)]
ISINS = {"A": "IT0000000011", "B": "FR0000000022", "C": "ES0000000033", "D": "DE0000000044"}


def _now() -> datetime:
    return AS_OF


def _bar(inst: str, d: date, close: float, known: datetime | None = None) -> PriceBar:
    return PriceBar(
        instrument=inst, trade_date=d, open=Decimal(str(round(close * 0.999, 4))), high=None,
        low=None, close=Decimal(str(round(close, 4))), volume=Decimal(200_000), currency="EUR",
        adjustment=PriceAdjustment.RAW,
        provenance=Provenance(source_id="tiingo", nature=Nature.OBSERVED,
                              known_at=known or next_day_start(d, NEW_YORK), retrieved_at=AS_OF),
    )  # fmt: skip


@pytest.fixture
def loaded(repo: Repository) -> tuple[Repository, Watchlist]:
    repo.upsert_source(esma_firds.INFO)
    rng = np.random.default_rng(11)
    bars = []
    for k, inst in enumerate(ISINS):
        level = 40.0
        last = DAYS[-1] if inst != "D" else date(2025, 6, 30)  # D esce dal listino
        for d in DAYS:
            if d > last:
                break
            level *= 1 + rng.normal(0.0002 * k, 0.012)
            bars.append(_bar(inst, d, level))
    # correzione tardiva di una barra di A: il backtest la vede solo da quando e' nota
    bars.append(_bar("A", DAYS[100], 999.0, known=next_day_start(DAYS[400], NEW_YORK)))
    repo.add_bars(bars, "single_source")
    prov = Provenance(
        source_id="esma_firds",
        nature=Nature.OFFICIAL,
        known_at=datetime(2025, 7, 2, tzinfo=UTC),
        retrieved_at=AS_OF,
    )
    repo.add_listing_events(
        [
            ListingEvent(instrument=f"ISIN:{ISINS['D']}", venue="XETR",
                         event_type=ListingEventType.LISTED, event_date=date(2001, 1, 2),
                         provenance=prov.model_copy(
                             update={"known_at": datetime(2001, 1, 3, tzinfo=UTC)})),
            ListingEvent(instrument=f"ISIN:{ISINS['D']}", venue="XETR",
                         event_type=ListingEventType.DELISTED, event_date=date(2025, 7, 1),
                         provenance=prov),
        ]
    )  # fmt: skip
    wl = Watchlist(
        instruments=[
            WatchedInstrument(id=i, currency="EUR", sources={"tiingo": i}, isin=isin)
            for i, isin in ISINS.items()
        ]
    )
    return repo, wl


SPEC = {
    "nome": "integrazione",
    "strategia": "momentum",
    "parametri": {"salta_mesi": 1},
    "griglia": {"lookback_mesi": [3, 6], "numero_titoli": [2, 3]},
    "dal": "2023-07-03",
    "walk_forward": {"mesi_stima": 12, "mesi_prova": 6},
}


def test_bar_versions_keep_corrections(loaded: tuple[Repository, Watchlist]) -> None:
    repo, _ = loaded
    v = repo.bar_versions("A", "tiingo", DAYS[100], DAYS[100], AS_OF)
    assert [float(b.close) for b in v][-1] == 999.0 and len(v) == 2
    early = repo.bar_versions(
        "A", "tiingo", DAYS[100], DAYS[100], next_day_start(DAYS[200], NEW_YORK)
    )
    assert len(early) == 1


def test_backtest_registers_trials_and_vault(loaded: tuple[Repository, Watchlist]) -> None:
    repo, wl = loaded
    spec = StudySpec.model_validate(SPEC)
    first = run_backtest(repo, wl, spec, AS_OF, _now)
    assert first["deflated"]["trials"] == 4
    assert first["cassaforte"]["aperta"] is False
    assert first["coverage"]["listing_events_official"] == 2
    assert "D" not in first["coverage"]["instruments_without_listing"]
    assert any("survivorship" in w for w in first["avvisi"])
    # D era nel portafoglio o no: in ogni caso l'uscita e' gestita senza prezzi dopo luglio
    assert first["fonti"]["A"]["fonte"] == "tiingo"
    second = run_backtest(repo, wl, spec, AS_OF, _now)
    assert second["deflated"]["trials"] == 8  # contano anche le prove precedenti
    opened = run_backtest(repo, wl, spec, AS_OF, _now, open_vault=True)
    assert opened["vault"] is not None and opened["cassaforte"]["aperta"] is True
    assert not opened["cassaforte"]["aperture_precedenti"]
    again = run_backtest(repo, wl, spec, AS_OF, _now, open_vault=True)
    assert len(again["cassaforte"]["aperture_precedenti"]) == 1
    assert any("gia' aperta" in w for w in again["avvisi"])
    saved = repo.calc_run(again["calc_run_id"])
    assert saved is not None and saved.params["configurazioni"] == 4
    assert saved.params["specifica"]["nome"] == "integrazione"
