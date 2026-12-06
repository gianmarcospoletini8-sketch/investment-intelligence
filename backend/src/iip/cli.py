"""Comandi della piattaforma: ``iip <comando>``.

- ``check-sources``: verifica le fonti reali (primo avvio).
- ``run-jobs``: esegue una volta i job dovuti, recuperando i giorni persi.
- ``worker``: esegue i job all'avvio e poi ogni sera alle 23:00 (ora italiana).
- ``backup`` / ``restore FILE``: backup cifrato e ripristino.
- ``fondamentali SOGGETTO [--as-of AAAA-MM-GG]``: bilanci normalizzati, indici e valori
  storici di riferimento in JSON, con i soli dati noti alla data indicata.
- ``valuta TITOLO [--as-of AAAA-MM-GG]``: WACC, DCF Bear/Base/Bull, sensitivita', DCF
  inverso e DDM con i dati noti alla data; il calcolo viene registrato in ``calc_run``.
- ``multipli TITOLO [--peers A,B,C] [--as-of AAAA-MM-GG]``: multipli del titolo e dei
  concorrenti, valori impliciti alla mediana e ai quartili; registrato in ``calc_run``.
- ``sotp FILE``: somma delle parti da un file JSON di segmenti (vedi config/sotp_esempio.json).
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import time
from datetime import UTC, date, datetime
from datetime import time as dtime
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from iip.analysis.comparables import Company, run_comparables
from iip.analysis.valuation import ValuationRequest, run_valuation
from iip.config import Settings
from iip.db.repository import Repository
from iip.db.runs import DbRunStore
from iip.engines.fundamentals.concepts import ALL_CONCEPTS
from iip.engines.fundamentals.ratios import compute_ratios
from iip.engines.fundamentals.statements import build_history
from iip.engines.valuation.bridge import reference_metrics
from iip.engines.valuation.sotp import SotpInput, run_sotp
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


def fundamentals_report(settings: Settings, subject: str, as_of: datetime) -> dict[str, object]:
    engine = create_engine(settings.database_url, pool_pre_ping=True)
    try:
        with sessionmaker(engine)() as session:
            facts = Repository(session).subject_facts_as_of(subject, ALL_CONCEPTS, as_of)
    finally:
        engine.dispose()
    history = build_history(facts, subject, as_of)
    return {
        "avvertenza": "Strumento di ricerca, non consulenza finanziaria.",
        "bilanci": history.model_dump(mode="json"),
        "indici": [r.model_dump(mode="json") for r in compute_ratios(history)],
        "riferimenti_storici": reference_metrics(history).model_dump(mode="json"),
    }


def valuation_report(
    settings: Settings, instrument: str, as_of: datetime, subject: str | None, benchmark: str | None
) -> dict[str, object]:
    item = load_watchlist(Path(settings.watchlist_path)).instrument(instrument)
    subject = subject or (item.subject if item else None)
    if not subject:
        raise SystemExit(f"emittente di {instrument} sconosciuto: indicare --subject o 'subject'")
    req = ValuationRequest(
        subject=subject,
        instrument=instrument,
        benchmark=benchmark or (item.benchmark if item else None),
        as_of=as_of,
        equity_risk_premium=settings.equity_risk_premium,
        price_sources=tuple(item.sources) if item else (),
    )
    engine = create_engine(settings.database_url, pool_pre_ping=True)
    try:
        with sessionmaker(engine)() as session, session.begin():
            report = run_valuation(Repository(session), req, _now)
    finally:
        engine.dispose()
    return report.model_dump(mode="json")


def comparables_report(
    settings: Settings, instrument: str, as_of: datetime, peers: list[str] | None
) -> dict[str, object]:
    wl = load_watchlist(Path(settings.watchlist_path))

    def company(iid: str) -> Company:
        item = wl.instrument(iid)
        if item is None or not item.subject:
            raise ValueError(f"{iid}: titolo non in watchlist o senza 'subject' (CIK o LEI)")
        return Company(instrument=iid, subject=item.subject, price_sources=tuple(item.sources))

    target_item = wl.instrument(instrument)
    peer_ids = peers if peers is not None else (target_item.peers if target_item else [])
    if not peer_ids:
        raise ValueError("nessun concorrente: indicare --peers o 'peers' nella watchlist")
    target = company(instrument)
    peer_list = []
    for p in peer_ids:
        peer_list.append(company(p))
    engine = create_engine(settings.database_url, pool_pre_ping=True)
    try:
        with sessionmaker(engine)() as session, session.begin():
            report = run_comparables(Repository(session), target, peer_list, as_of, _now)
    finally:
        engine.dispose()
    return report.model_dump(mode="json")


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
    f = sub.add_parser("fondamentali")
    f.add_argument("subject", help="es. CIK0000320193 oppure il LEI per gli emittenti ESEF")
    f.add_argument("--as-of", type=date.fromisoformat, default=None)
    v = sub.add_parser("valuta")
    v.add_argument("instrument", help="id del titolo nella watchlist, es. AAPL")
    v.add_argument("--as-of", type=date.fromisoformat, default=None)
    v.add_argument("--subject", default=None, help="CIK o LEI, se non e' nella watchlist")
    v.add_argument("--benchmark", default=None, help="id dell'indice per il beta")
    mu = sub.add_parser("multipli")
    mu.add_argument("instrument", help="id del titolo nella watchlist")
    mu.add_argument("--peers", default=None, help="concorrenti separati da virgola")
    mu.add_argument("--as-of", type=date.fromisoformat, default=None)
    so = sub.add_parser("sotp")
    so.add_argument("file", type=Path, help="file JSON con i segmenti")
    args = parser.parse_args(argv)
    settings = Settings()
    if args.cmd == "check-sources":
        results = check_all(settings, _now().date())
        for c in results:
            print(f"{c.label} {c.source:14} {c.detail}")  # noqa: T201
        return 0 if all(c.ok for c in results) else 1
    if args.cmd == "sotp":
        try:
            sotp_in = SotpInput.model_validate_json(args.file.read_text())
        except ValueError as exc:
            print(f"file SOTP non valido: {exc}", file=sys.stderr)  # noqa: T201
            return 1
        out = run_sotp(sotp_in).model_dump(mode="json")
        print(json.dumps(out, indent=2, ensure_ascii=False))  # noqa: T201
        return 0
    if args.cmd in ("fondamentali", "valuta", "multipli"):
        # Fine della giornata indicata: vale cio' che era noto entro quel giorno.
        as_of = (
            datetime.combine(args.as_of, dtime(23, 59, 59), tzinfo=UTC) if args.as_of else _now()
        )
        if args.cmd == "fondamentali":
            report = fundamentals_report(settings, args.subject, as_of)
        elif args.cmd == "multipli":
            peers = [p.strip() for p in args.peers.split(",")] if args.peers else None
            try:
                report = comparables_report(settings, args.instrument, as_of, peers)
            except ValueError as exc:
                print(f"confronto non possibile: {exc}", file=sys.stderr)  # noqa: T201
                return 1
        else:
            try:
                report = valuation_report(
                    settings, args.instrument, as_of, args.subject, args.benchmark
                )
            except ValueError as exc:
                print(f"valutazione non possibile: {exc}", file=sys.stderr)  # noqa: T201
                return 1
        print(json.dumps(report, indent=2, ensure_ascii=False))  # noqa: T201
        return 0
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
