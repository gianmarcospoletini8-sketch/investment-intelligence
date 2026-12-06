"""Comandi della piattaforma: ``iip <comando>``.

- ``check-sources``: verifica le fonti reali (primo avvio).
- ``run-jobs``: esegue una volta i job dovuti, recuperando i giorni persi.
- ``worker``: esegue i job all'avvio e poi ogni sera alle 23:00 (ora italiana).
- ``backup`` / ``restore FILE``: backup cifrato e ripristino.
"""

from __future__ import annotations

import argparse
import logging
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from iip.config import Settings
from iip.db.runs import DbRunStore
from iip.jobs import backup
from iip.jobs.check_sources import check_all
from iip.jobs.scheduler import next_run_at, run_due
from iip.jobs.tasks import build_jobs
from iip.jobs.watchlist import load_watchlist

log = logging.getLogger("iip")


def _now() -> datetime:
    return datetime.now(UTC)


def _run_once(settings: Settings) -> int:
    engine = create_engine(settings.database_url, pool_pre_ping=True)
    sf = sessionmaker(engine)
    jobs, disabled = build_jobs(settings, load_watchlist(Path(settings.watchlist_path)), sf)
    for reason in disabled:
        log.warning("job non attivo: %s", reason)
    failures = 0
    for rep in run_due(jobs, DbRunStore(sf), _now):
        log.info(
            "%s: eseguiti %s, falliti %s, giorni non recuperabili %s",
            rep.job,
            [d.isoformat() for d in rep.ran],
            rep.failed,
            [d.isoformat() for d in rep.unrecoverable],
        )
        failures += len(rep.failed)
    engine.dispose()
    return 1 if failures else 0


def _worker(settings: Settings) -> None:
    _run_once(settings)  # recupero all'avvio del computer
    while True:
        target = next_run_at(_now())
        log.info("prossima esecuzione: %s", target.isoformat())
        # Attese brevi: se il computer va in sospensione, al risveglio si recupera subito.
        while _now() < target:
            time.sleep(60)
        _run_once(settings)


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    parser = argparse.ArgumentParser(prog="iip")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check-sources")
    sub.add_parser("run-jobs")
    sub.add_parser("worker")
    sub.add_parser("backup")
    r = sub.add_parser("restore")
    r.add_argument("file", type=Path)
    args = parser.parse_args(argv)
    settings = Settings()
    if args.cmd == "check-sources":
        results = check_all(settings, _now().date())
        for c in results:
            print(f"{'OK ' if c.ok else 'ERR'} {c.source:14} {c.detail}")  # noqa: T201
        return 0 if all(c.ok for c in results) else 1
    if args.cmd == "run-jobs":
        return _run_once(settings)
    if args.cmd == "worker":
        _worker(settings)
        return 0
    pf = Path(settings.backup_passphrase_file)
    if args.cmd == "backup":
        path = backup.create_backup(
            settings.database_url, Path(settings.backup_dir), pf, _now(), settings.pg_bin_dir
        )
        print(path)  # noqa: T201
        return 0
    backup.restore_backup(args.file, settings.database_url, pf, settings.pg_bin_dir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
