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
    status, details, run_date = store.latest("prova") or ("", {}, None)
    assert status == "failed" and details == {"error": "x"}
    assert run_date == date(2026, 11, 30)
    assert store.latest("mai-eseguito") is None
    # Dopo una data futura non c'e' nulla di nuovo da segnalare.
    future = datetime(2100, 1, 1, tzinfo=UTC)
    assert store.disputed_since(future) == 0
    assert store.quarantined_since(future) == {}


def test_quarantine_counts_only_new_items(engine: Engine) -> None:
    from iip.dal.models import Quarantined

    store = DbRunStore(sessionmaker(engine))
    old = datetime(2026, 12, 1, tzinfo=UTC)
    new = datetime(2026, 12, 8, 20, 0, tzinfo=UTC)
    since = datetime(2026, 12, 8, tzinfo=UTC)

    def q(entity: str, at: datetime) -> Quarantined:
        return Quarantined(
            source_id=stooq.INFO.source_id,
            entity=entity,
            reason="valore",
            payload={},
            detected_at=at,
        )

    with Session(engine) as s, s.begin():
        repo = Repository(s)
        repo.upsert_source(stooq.INFO)
        # Lo stesso valore rimesso in quarantena ogni giorno non e' nuovo; l'altro si'.
        repo.quarantine([q("ripetuto", old), q("ripetuto", new), q("nuovo", new), q("nuovo", new)])
    try:
        assert store.quarantined_since(since) == {stooq.INFO.source_id: 1}
    finally:
        with Session(engine) as s, s.begin():
            s.execute(text("DELETE FROM quarantine WHERE entity IN ('ripetuto', 'nuovo')"))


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
            if start <= date(2026, 12, d) <= end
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


def test_second_source_confirms_stored_history(repo: Repository) -> None:
    """ADR 0018: una seconda fonte aggiunta dopo conferma (o smentisce) a posteriori i
    prezzi gia' salvati, con nuove versioni note da oggi; il passato "alla data" non cambia."""
    from iip.dal.adapters import eodhd

    repo.upsert_source(yahoo.INFO)
    repo.upsert_source(eodhd.INFO)
    only_yahoo = WatchedInstrument(id="SAP", currency="EUR", sources={"yfinance": "SAP.DE"})
    yahoo_fake = FakePrices(
        yahoo.INFO, {1: "200.00", 2: "201.00", 3: "202.00", 4: "203.00"}, PriceAdjustment.SPLIT
    )
    first_run = datetime(2026, 12, 4, tzinfo=UTC)
    ingest_prices(
        repo,
        only_yahoo,
        {"yfinance": yahoo_fake},
        date(2026, 12, 1),
        date(2026, 12, 3),
        lambda: first_run,
    )  # type: ignore[dict-item]
    both = WatchedInstrument(
        id="SAP", currency="EUR", sources={"yfinance": "SAP.DE", "eodhd": "SAP.XETRA"}
    )
    eod_fake = FakePrices(
        eodhd.INFO, {1: "200.10", 2: "190.00", 3: "202.00", 4: "203.00"}, PriceAdjustment.RAW
    )
    out = ingest_prices(
        repo,
        both,
        {"yfinance": yahoo_fake, "eodhd": eod_fake},  # type: ignore[dict-item]
        date(2026, 12, 4),
        date(2026, 12, 4),
        lambda: FIXED_NOW,
        {"eodhd": date(2026, 12, 1)},
    )
    assert out["agreed"] == 1  # il giorno nuovo
    assert out["confirmed_later"] == {"agreed": 2, "disputed": 1, "already_checked": 0}
    now_bars = repo.bars_as_of("SAP", date(2026, 12, 1), date(2026, 12, 4), FIXED_NOW)
    assert [b.trade_date.day for b in now_bars["yfinance"]] == [1, 3, 4]  # il 2 smentito
    recon = repo.bar_reconciliation(
        "SAP", "yfinance", date(2026, 12, 1), date(2026, 12, 4), FIXED_NOW
    )
    assert recon == {"agreed": 3, "disputed": 1}
    # Alla data della prima esecuzione nessuno aveva confrontato quei prezzi.
    before = repo.bar_reconciliation(
        "SAP", "yfinance", date(2026, 12, 1), date(2026, 12, 4), first_run
    )
    assert before == {"single_source": 3}
    # Una seconda esecuzione non riscrive nulla.
    again = ingest_prices(
        repo,
        both,
        {"yfinance": yahoo_fake, "eodhd": eod_fake},  # type: ignore[dict-item]
        date(2026, 12, 4),
        date(2026, 12, 4),
        lambda: FIXED_NOW,
        {"eodhd": date(2026, 12, 1)},
    )
    assert again["confirmed_later"]["already_checked"] == 4  # anche il 4, ormai salvato


def test_backfill_when_preferred_source_has_no_new_day(repo: Repository) -> None:
    """Caso reale (PC, 8/12): Yahoo non ha ancora la seduta di oggi. La fonte preferita
    resta Yahoo e lo storico di EODHD conferma comunque i prezzi gia' salvati."""
    from iip.dal.adapters import eodhd

    repo.upsert_source(yahoo.INFO)
    repo.upsert_source(eodhd.INFO)
    yahoo_fake = FakePrices(yahoo.INFO, {1: "50.00", 2: "51.00"}, PriceAdjustment.SPLIT)
    only_yahoo = WatchedInstrument(id="TTE", currency="EUR", sources={"yfinance": "TTE.PA"})
    ingest_prices(
        repo,
        only_yahoo,
        {"yfinance": yahoo_fake},
        date(2026, 12, 1),
        date(2026, 12, 2),
        lambda: datetime(2026, 12, 3, tzinfo=UTC),
    )  # type: ignore[dict-item]
    both = WatchedInstrument(
        id="TTE", currency="EUR", sources={"yfinance": "TTE.PA", "eodhd": "TTE.PA"}
    )
    eod_fake = FakePrices(eodhd.INFO, {1: "50.00", 2: "51.10"}, PriceAdjustment.RAW)
    out = ingest_prices(
        repo,
        both,
        {"yfinance": yahoo_fake, "eodhd": eod_fake},  # type: ignore[dict-item]
        date(2026, 12, 5),
        date(2026, 12, 5),
        lambda: FIXED_NOW,
        {"eodhd": date(2026, 12, 1)},
    )
    assert "primary" not in out and out["new_days"] == 0
    assert out["confirmed_later"] == {"agreed": 2, "disputed": 0, "already_checked": 0}
    rows = repo.s.execute(
        text(
            "SELECT source_id, reconciliation, count(*) FROM price_bar WHERE instrument = 'TTE'"
            " GROUP BY 1, 2 ORDER BY 1, 2"
        )
    ).all()
    assert [tuple(r) for r in rows] == [
        ("eodhd", "unchecked", 2),
        ("yfinance", "agreed", 2),
        ("yfinance", "single_source", 2),
    ]


def test_redownloaded_history_is_confirmed(repo: Repository) -> None:
    """Caso reale (PC, 8/12): con IIP_HISTORY_YEARS piu' alto Yahoo riscarica giorni gia'
    salvati; la conferma di EODHD su quei giorni non deve perdersi."""
    from iip.dal.adapters import eodhd

    repo.upsert_source(yahoo.INFO)
    repo.upsert_source(eodhd.INFO)
    yahoo_fake = FakePrices(yahoo.INFO, {1: "30.00", 2: "31.00", 3: "32.00"}, PriceAdjustment.SPLIT)
    only_yahoo = WatchedInstrument(id="ASML", currency="EUR", sources={"yfinance": "ASML.AS"})
    ingest_prices(
        repo,
        only_yahoo,
        {"yfinance": yahoo_fake},  # type: ignore[dict-item]
        date(2026, 12, 1),
        date(2026, 12, 2),
        lambda: datetime(2026, 12, 3, tzinfo=UTC),
    )
    both = WatchedInstrument(
        id="ASML", currency="EUR", sources={"yfinance": "ASML.AS", "eodhd": "ASML.AS"}
    )
    eod_fake = FakePrices(eodhd.INFO, {1: "30.00", 2: "31.00", 3: "32.00"}, PriceAdjustment.RAW)
    out = ingest_prices(
        repo,
        both,
        {"yfinance": yahoo_fake, "eodhd": eod_fake},  # type: ignore[dict-item]
        date(2026, 12, 1),  # riscarica tutto, come dopo l'aumento degli anni di storico
        date(2026, 12, 3),
        lambda: FIXED_NOW,
        {"eodhd": date(2026, 12, 1)},
    )
    assert out["agreed"] == 1  # solo il 3 e' nuovo
    assert out["confirmed_later"] == {"agreed": 2, "disputed": 0, "already_checked": 0}
    recon = repo.bar_reconciliation(
        "ASML", "yfinance", date(2026, 12, 1), date(2026, 12, 3), FIXED_NOW
    )
    assert recon == {"agreed": 3}


def test_archive_of_second_source_confirms_without_redownload(repo: Repository) -> None:
    """Lo storico EODHD gia' in archivio conferma i prezzi senza nuove richieste."""
    from iip.dal.adapters import eodhd

    repo.upsert_source(yahoo.INFO)
    repo.upsert_source(eodhd.INFO)
    yahoo_bars = FakePrices(yahoo.INFO, {1: "80.00", 2: "81.00"}, PriceAdjustment.SPLIT)
    eod_bars = FakePrices(eodhd.INFO, {1: "80.00", 2: "81.00"}, PriceAdjustment.RAW)
    kw = {"instrument": "EXSA"}
    repo.add_bars(
        yahoo_bars.daily_bars("", date(2026, 12, 1), date(2026, 12, 2), **kw).bars, "single_source"
    )
    repo.add_bars(
        eod_bars.daily_bars("", date(2026, 12, 1), date(2026, 12, 2), **kw).bars, "unchecked"
    )
    item = WatchedInstrument(
        id="EXSA", currency="EUR", sources={"yfinance": "EXSA.DE", "eodhd": "EXSA.XETRA"}
    )
    new_day = {3: "82.00"}
    out = ingest_prices(
        repo,
        item,
        {
            "yfinance": FakePrices(yahoo.INFO, new_day, PriceAdjustment.SPLIT),
            "eodhd": FakePrices(eodhd.INFO, new_day, PriceAdjustment.RAW),
        },  # type: ignore[dict-item]
        date(2026, 12, 3),
        date(2026, 12, 3),
        lambda: FIXED_NOW,
    )
    assert out["agreed"] == 1
    assert out["confirmed_later"]["agreed"] == 2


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


@pytest.mark.skipif(
    not shutil.which("pg_dump") or not shutil.which("gpg"), reason="pg_dump o gpg assenti"
)
def test_restore_check(engine: Engine, tmp_path: Path) -> None:
    """Prova di ripristino (ADR 0093): database di prova creato, contato e cancellato."""
    assert URL
    secret = tmp_path / "pass"
    secret.write_text("una-passphrase-di-prova\n")
    pg_bin = os.environ.get("IIP_PG_BIN_DIR", "")
    assert backup.latest_backup(tmp_path / "b") is None
    path = backup.create_backup(
        URL, tmp_path / "b", secret, datetime(2026, 12, 6, tzinfo=UTC), pg_bin
    )
    assert backup.latest_backup(tmp_path / "b") == path
    out = backup.restore_check(path, URL, secret, pg_bin)
    assert out["file"] == path.name
    assert out["righe"] == out["righe_oggi"]  # type: ignore[comparison-overlap]
    wrong = tmp_path / "wrong"
    wrong.write_text("sbagliata\n")
    with pytest.raises(backup.BackupError):
        backup.restore_check(path, URL, wrong, pg_bin)
    with engine.connect() as c:
        left = c.execute(
            text("SELECT count(*) FROM pg_database WHERE datname = :n"), {"n": backup.RESTORE_DB}
        ).scalar()
    assert left == 0  # il database di prova non resta


def test_backup_source_when_all_sources_fail(repo: Repository) -> None:
    """Fonte di riserva (ADR 0088): Yahoo non risponde, i prezzi arrivano da EODHD."""
    from iip.dal.adapters import eodhd
    from iip.jobs.tasks import ingest_with_backup

    repo.upsert_source(yahoo.INFO)
    repo.upsert_source(eodhd.INFO)
    item = WatchedInstrument(id="SXR8", currency="EUR", sources={"yfinance": "SXR8.DE"})
    adapters = {
        "yfinance": FakePrices(yahoo.INFO, None, PriceAdjustment.UNKNOWN),
        "eodhd": FakePrices(eodhd.INFO, {1: "500.0", 2: "501.0"}, PriceAdjustment.SPLIT),
    }
    used: list[str] = []
    out = ingest_with_backup(
        repo, item, adapters, date(2026, 12, 1), date(2026, 12, 2), lambda: FIXED_NOW, {}, used
    )  # type: ignore[arg-type]
    assert out["riserva"] == "eodhd" and out["riserva_esito"]["single_source"] == 2
    assert used == ["SXR8"] and repo.bar_date_range("SXR8", "eodhd")[1] == date(2026, 12, 2)
    # prezzi ora recenti: la notte dopo, con Yahoo ancora giu', niente riserva
    again = ingest_with_backup(
        repo, item, adapters, date(2026, 12, 3), date(2026, 12, 3), lambda: FIXED_NOW, {}, used
    )  # type: ignore[arg-type]
    assert "riserva" not in again and used == ["SXR8"]
