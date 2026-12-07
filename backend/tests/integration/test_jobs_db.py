"""Job, registro delle esecuzioni e backup sul database reale."""

from __future__ import annotations

import os
import shutil
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session, sessionmaker

from iip.core.provenance import Nature, Provenance
from iip.dal.adapters import stooq, yahoo
from iip.dal.contracts import ProviderError, ProviderInfo
from iip.dal.models import FetchResult, PriceAdjustment, PriceBar
from iip.db.repository import Repository
from iip.db.runs import DbRunStore
from iip.jobs import backup
from iip.jobs.scheduler import RunStatus
from iip.jobs.tasks import ingest_prices
from iip.jobs.watchlist import WatchedInstrument
from tests.conftest import FIXED_NOW
from tests.integration.conftest import URL

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not URL, reason="IIP_TEST_DATABASE_URL non impostata"),
]


def test_run_store(engine: Engine) -> None:
    store = DbRunStore(sessionmaker(engine))
    assert store.last_ok("prova") is None
    t = datetime(2026, 12, 1, tzinfo=UTC)
    store.record("prova", date(2026, 11, 27), RunStatus.OK, t, t, {"n": 1})
    store.record("prova", date(2026, 11, 30), RunStatus.FAILED, t, t, {"error": "x"})
    assert store.last_ok("prova") == date(2026, 11, 27)


class FakePrices:
    def __init__(self, info: ProviderInfo, closes: dict[int, str] | None, adj: PriceAdjustment):
        self._info, self.closes, self.adj = info, closes, adj

    @property
    def info(self) -> ProviderInfo:
        return self._info

    def daily_bars(self, symbol: str, start: date, end: date, **kw: Any) -> FetchResult:
        if self.closes is None:
            raise ProviderError("non raggiungibile")
        bars = [
            PriceBar(
                instrument=kw["instrument"],
                trade_date=date(2026, 12, d),
                open=None,
                high=None,
                low=None,
                close=Decimal(c),
                volume=None,
                currency="EUR",
                adjustment=self.adj,
                provenance=Provenance(
                    source_id=self._info.source_id,
                    nature=Nature.OBSERVED,
                    known_at=datetime(2026, 12, d + 1, tzinfo=UTC),
                    retrieved_at=FIXED_NOW,
                ),
            )
            for d, c in self.closes.items()
        ]
        return FetchResult(bars=bars)


def test_ingest_prices_reconciles_and_archives(repo: Repository) -> None:
    repo.upsert_source(stooq.INFO)
    repo.upsert_source(yahoo.INFO)
    item = WatchedInstrument(
        id="ENI", currency="EUR", sources={"stooq": "eni.it", "yfinance": "ENI.MI"}
    )
    adapters = {
        "stooq": FakePrices(
            stooq.INFO, {1: "10.00", 2: "10.10", 3: "10.20"}, PriceAdjustment.SPLIT
        ),
        "yfinance": FakePrices(yahoo.INFO, {1: "10.01", 2: "11.00"}, PriceAdjustment.SPLIT),
    }
    out = ingest_prices(
        repo, item, adapters, date(2026, 12, 1), date(2026, 12, 3), lambda: FIXED_NOW
    )  # type: ignore[arg-type]
    assert (out["agreed"], out["single_source"], out["disagreements"]) == (1, 1, 1)
    rows = repo.s.execute(
        text(
            "SELECT source_id, reconciliation, count(*) FROM price_bar GROUP BY 1, 2 ORDER BY 1, 2"
        )
    ).all()
    assert [tuple(r) for r in rows] == [
        ("stooq", "agreed", 1),
        ("stooq", "single_source", 1),
        ("yfinance", "unchecked", 2),  # archivio della seconda fonte
    ]
    q = repo.s.execute(text("SELECT reason FROM quarantine")).scalars().all()
    assert any("discordanti" in r for r in q)
    # Il job successivo riparte dal giorno dopo l'ultimo salvato.
    assert repo.bar_date_range("ENI") == (date(2026, 12, 1), date(2026, 12, 3))
    assert repo.bar_date_range("ALTRO") == (None, None)


def test_ingest_prices_survives_source_failure(repo: Repository) -> None:
    repo.upsert_source(stooq.INFO)
    repo.upsert_source(yahoo.INFO)
    item = WatchedInstrument(
        id="ENI", currency="EUR", sources={"stooq": "eni.it", "yfinance": "ENI.MI"}
    )
    adapters = {
        "stooq": FakePrices(stooq.INFO, None, PriceAdjustment.UNKNOWN),
        "yfinance": FakePrices(yahoo.INFO, {1: "10.01"}, PriceAdjustment.SPLIT),
    }
    out = ingest_prices(
        repo, item, adapters, date(2026, 12, 1), date(2026, 12, 1), lambda: FIXED_NOW
    )  # type: ignore[arg-type]
    assert out["primary"] == "yfinance" and "stooq" in out["errors"]


@pytest.mark.skipif(
    not shutil.which("pg_dump") or not shutil.which("gpg"), reason="pg_dump o gpg assenti"
)
def test_backup_roundtrip(engine: Engine, tmp_path: Path) -> None:
    assert URL
    with Session(engine) as s, s.begin():
        r = Repository(s)
        r.upsert_source(stooq.INFO)
    secret = tmp_path / "pass"
    secret.write_text("una-passphrase-di-prova\n")
    pg_bin = os.environ.get("IIP_PG_BIN_DIR", "")
    path = backup.create_backup(
        URL, tmp_path / "b", secret, datetime(2026, 12, 6, tzinfo=UTC), pg_bin
    )
    assert path.exists() and path.stat().st_size > 0
    assert b"stooq" not in path.read_bytes()  # contenuto cifrato
    with engine.begin() as c:
        c.execute(text("DELETE FROM data_source WHERE id = 'stooq'"))
    backup.restore_backup(path, URL, secret, pg_bin)
    with engine.connect() as c:
        assert c.execute(text("SELECT count(*) FROM data_source WHERE id='stooq'")).scalar() == 1
    wrong = tmp_path / "wrong"
    wrong.write_text("sbagliata\n")
    with pytest.raises(backup.BackupError):
        backup.restore_backup(path, URL, wrong, pg_bin)
