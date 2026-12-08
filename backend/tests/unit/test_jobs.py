from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from iip.dal.adapters import stooq
from iip.dal.contracts import ProviderError
from iip.dal.models import PriceAdjustment
from iip.jobs import backup
from iip.jobs.check_sources import CheckResult, infer_adjustment
from iip.jobs.scheduler import (
    ROME,
    JobSpec,
    MemoryRunStore,
    Mode,
    RunStatus,
    business_days,
    next_run_at,
    plan,
    run_due,
)
from iip.jobs.watchlist import load_watchlist

MON = date(2026, 11, 30)  # lunedi'


def spec(mode: Mode, fn: Any = None, max_days: int = 30) -> JobSpec:
    return JobSpec("j", mode, fn or (lambda d: {}), max_backfill_days=max_days)


def at_mon_23() -> datetime:
    return datetime(2026, 11, 30, 23, 0, tzinfo=ROME)


def seeded_store(last_ok: date) -> MemoryRunStore:
    store = MemoryRunStore()
    t = datetime.now(UTC)
    store.record("j", last_ok, RunStatus.OK, t, t, {})
    return store


class TestPlan:
    def test_first_run_only_today(self) -> None:
        assert plan(spec(Mode.PER_DAY), None, MON).to_run == [MON]

    def test_up_to_date(self) -> None:
        p = plan(spec(Mode.PER_DAY), MON, MON)
        assert p.to_run == [] and p.unrecoverable == []

    def test_per_day_backfills_business_days(self) -> None:
        # Ultimo ok giovedi' 26/11, oggi lunedi' 30/11: computer spento venerdi'.
        p = plan(spec(Mode.PER_DAY), date(2026, 11, 26), MON)
        assert p.to_run == [date(2026, 11, 27), MON]

    def test_per_day_limit_declares_older_days_lost(self) -> None:
        p = plan(spec(Mode.PER_DAY, max_days=2), date(2026, 11, 20), MON)
        assert p.to_run == [date(2026, 11, 27), MON]
        assert p.unrecoverable == [
            date(2026, 11, 23),
            date(2026, 11, 24),
            date(2026, 11, 25),
            date(2026, 11, 26),
        ]

    def test_latest_runs_once(self) -> None:
        p = plan(spec(Mode.LATEST), date(2026, 11, 2), MON)
        assert p.to_run == [MON] and p.unrecoverable == []

    def test_snapshot_declares_missed_days_lost(self) -> None:
        p = plan(spec(Mode.SNAPSHOT), date(2026, 11, 26), MON)
        assert p.to_run == [MON] and p.unrecoverable == [date(2026, 11, 27)]

    def test_weekend_runs_today(self) -> None:
        sat = date(2026, 12, 5)
        assert plan(spec(Mode.PER_DAY), date(2026, 12, 4), sat).to_run == [sat]


def test_business_days() -> None:
    got = business_days(date(2026, 12, 4), date(2026, 12, 7))
    assert got == [date(2026, 12, 4), date(2026, 12, 7)]


class TestRunDue:
    def test_records_and_catches_up(self) -> None:
        store = seeded_store(date(2026, 11, 26))
        ran: list[date] = []

        def job(d: date) -> dict[str, Any]:
            ran.append(d)
            return {"n": 1}

        reps = run_due([spec(Mode.PER_DAY, job)], store, at_mon_23)
        assert ran == [date(2026, 11, 27), MON]
        assert reps[0].ran == ran and store.last_ok("j") == MON

    def test_failure_stops_backfill_and_is_retried(self) -> None:
        store = seeded_store(date(2026, 11, 26))

        def boom(d: date) -> dict[str, Any]:
            raise RuntimeError("fonte giu'")

        other = JobSpec("other", Mode.LATEST, lambda d: {})
        rep = run_due([spec(Mode.PER_DAY, boom), other], store, at_mon_23)
        assert list(rep[0].failed) == [date(2026, 11, 27)]  # il lunedi' non viene tentato
        assert store.last_ok("j") == date(2026, 11, 26)  # sara' ritentato
        assert rep[1].ran == [MON]  # gli altri job proseguono

    def test_force_reruns_today(self) -> None:
        store = seeded_store(MON)
        ran: list[date] = []
        job = spec(Mode.PER_DAY, lambda d: ran.append(d) or {})
        run_due([job], store, at_mon_23)
        assert ran == []  # oggi e' gia' fatto
        run_due([job], store, at_mon_23, force=True)
        assert ran == [MON]

    def test_snapshot_gaps_are_recorded(self) -> None:
        store = seeded_store(date(2026, 11, 26))
        run_due([spec(Mode.SNAPSHOT)], store, at_mon_23)
        statuses = [(d, s) for _, d, s, _ in store.rows[1:]]
        assert statuses == [
            (date(2026, 11, 27), RunStatus.UNRECOVERABLE),
            (MON, RunStatus.OK),
        ]


def test_next_run_at() -> None:
    before = datetime(2026, 12, 6, 20, 0, tzinfo=ROME)
    after = datetime(2026, 12, 6, 23, 30, tzinfo=ROME)
    assert next_run_at(before) == datetime(2026, 12, 6, 23, 0, tzinfo=ROME)
    assert next_run_at(after) == datetime(2026, 12, 7, 23, 0, tzinfo=ROME)


class TestBackupRotation:
    def names(self, days: list[date]) -> list[Path]:
        return [Path(backup.backup_name(datetime.combine(d, datetime.min.time()))) for d in days]

    def test_keeps_recent_and_monthly(self) -> None:
        days = [date(2026, 1, 1) + timedelta(days=i) for i in range(120)]
        files = self.names(days)
        victims = backup.files_to_delete(files, keep_daily=14, keep_monthly=12)
        kept = {p.name for p in files} - {p.name for p in victims}
        # dal 1/1 al 30/4: i 14 piu' recenti (17-30 aprile) + il primo di ogni mese
        assert len(kept) == 14 + 4
        assert backup.backup_name(datetime(2026, 2, 1)) in kept  # noqa: DTZ001

    def test_ignores_foreign_files(self) -> None:
        assert backup.files_to_delete([Path("altro.txt")]) == []

    def test_libpq_url(self) -> None:
        assert backup.libpq_url("postgresql+psycopg://u:p@h/db") == "postgresql://u:p@h/db"
        with pytest.raises(backup.BackupError):
            backup.libpq_url("sqlite:///x")

    def test_missing_passphrase_file(self, tmp_path: Path) -> None:
        with pytest.raises(backup.BackupError, match="passphrase"):
            backup.create_backup("postgresql://x/y", tmp_path, tmp_path / "nope", datetime.now(UTC))


class TestInferAdjustment:
    raw = {date(2026, 1, d): Decimal(100 + d) for d in range(1, 21)}
    adj = {d: v * Decimal("0.98") for d, v in raw.items()}

    def test_raw(self) -> None:
        assert infer_adjustment(dict(self.raw), self.raw, self.adj) is PriceAdjustment.RAW

    def test_adjusted(self) -> None:
        got = infer_adjustment(dict(self.adj), self.raw, self.adj)
        assert got is PriceAdjustment.SPLIT_DIVIDEND

    def test_no_dividend_days_is_unknown(self) -> None:
        got = infer_adjustment(dict(self.raw), self.raw, dict(self.raw))
        assert got is PriceAdjustment.UNKNOWN


def test_skipped_source_is_not_an_error() -> None:
    assert CheckResult("stooq", True, "x", skipped=True).label == "-- "
    assert CheckResult("fred", True, "x").label == "OK "
    assert CheckResult("fred", False, "x").label == "ERR"


def test_stooq_antibot_page_is_reported() -> None:
    # Forma della risposta osservata il 6/12/2026 da un client che non e' un browser.
    page = (
        '<!DOCTYPE html><html><head><meta charset="utf-8"></head><body><noscript>'
        "This site requires JavaScript to verify your browser.</noscript></body></html>"
    )
    with pytest.raises(ProviderError, match="anti-robot"):
        stooq.parse_csv(page, "AAPL", "USD")


def test_example_watchlist_is_valid() -> None:
    wl = load_watchlist(Path(__file__).resolve().parents[3] / "config" / "watchlist.json")
    assert wl.instruments and all(i.sources for i in wl.instruments)


def test_fetch_start_loads_history_then_only_new_days() -> None:
    from iip.jobs.tasks import fetch_start

    day = date(2026, 12, 7)
    full = (date(2021, 12, 8), date(2026, 12, 4))
    assert fetch_start((None, None), day, 5) == date(2021, 12, 7)
    assert fetch_start(full, day, 5) == date(2026, 12, 5)
    assert fetch_start((full[0], day), day, 5) > day  # gia' aggiornato: niente da scaricare
    # Solo il giorno di oggi salvato (es. da una versione precedente): si scarica lo storico.
    assert fetch_start((day, day), day, 5) == date(2021, 12, 7)


def test_sec_links_and_relabel_keep_only_ifrs_and_cover() -> None:
    """ADR 0018: i fatti del 20-F di un emittente europeo vanno sotto il suo LEI, solo IFRS
    e copertina, con fonte e deposito invariati."""
    from iip.core.periods import Period, PeriodType
    from iip.core.provenance import Nature, Provenance
    from iip.core.units import Unit, UnitKind
    from iip.dal.models import Fact, FetchResult
    from iip.jobs.tasks import relabel_subject
    from iip.jobs.watchlist import WatchedInstrument

    wl = load_watchlist(Path(__file__).resolve().parents[3] / "config" / "watchlist.json")
    links = wl.sec_links()
    assert links["CIK0000879764"] == "LEI:529900S21EQ1BO4ESM68"  # TotalEnergies
    assert links["CIK0001002242"] == "LEI:BUCRF72VH5RBN7X3VL35"  # ENI
    assert not set(links) & {f"CIK{int(c):010d}" for c in wl.sec_ciks}
    with pytest.raises(ValueError):
        WatchedInstrument(id="X", currency="EUR", sources={}, sec_cik="879764")

    def f(metric: str) -> Fact:
        return Fact(
            subject="CIK0000879764",
            metric=metric,
            value=Decimal(1),
            unit=Unit(kind=UnitKind.SHARES, label="shares"),
            period=Period(type=PeriodType.INSTANT, end=date(2025, 12, 31)),
            provenance=Provenance(
                source_id="sec_edgar",
                source_ref="20-F 0001104659-26-000001",
                nature=Nature.OFFICIAL,
                known_at=datetime(2026, 3, 28, tzinfo=UTC),
                retrieved_at=datetime(2026, 12, 6, tzinfo=UTC),
            ),
        )

    res = FetchResult(
        facts=[
            f("dei:EntityCommonStockSharesOutstanding"),
            f("ifrs-full:Revenue"),
            f("us-gaap:Revenues"),
        ]
    )
    out = relabel_subject(res, "LEI:529900S21EQ1BO4ESM68")
    assert [x.metric for x in out.facts] == [
        "dei:EntityCommonStockSharesOutstanding",
        "ifrs-full:Revenue",
    ]
    assert {x.subject for x in out.facts} == {"LEI:529900S21EQ1BO4ESM68"}
    assert out.facts[0].provenance.source_ref == "20-F 0001104659-26-000001"


class TestBackupCopy:
    def test_copy(self, tmp_path: Path) -> None:
        src = tmp_path / "a" / "iip-20261208-230000.dump.gpg"
        src.parent.mkdir()
        src.write_bytes(b"cifrato")
        dest = tmp_path / "b"
        dest.mkdir()
        out = backup.copy_backup(src, dest)
        assert out.read_bytes() == b"cifrato" and not list(dest.glob("*.part"))

    def test_missing_folder(self, tmp_path: Path) -> None:
        src = tmp_path / "iip-20261208-230000.dump.gpg"
        src.write_bytes(b"x")
        with pytest.raises(backup.BackupError, match="cartella"):
            backup.copy_backup(src, tmp_path / "manca")
