"""Backup cifrati del database con rotazione.

- ``pg_dump`` in formato custom, cifrato con GnuPG in modalita' simmetrica (AES-256).
  Si usano strumenti standard di proposito: un backup deve poter essere ripristinato anche
  senza questa piattaforma (``gpg --decrypt file | pg_restore ...``).
- La passphrase sta in un file (``IIP_BACKUP_PASSPHRASE_FILE``), mai nel codice o nei log.
  Va conservata anche fuori dal computer: senza, i backup sono illeggibili.
- ``pg_dump``/``pg_restore`` devono avere la stessa versione principale del server: un client
  piu' recente scrive istruzioni che il server non conosce. ``pg_bin_dir`` permette di
  indicare la cartella dei programmi giusti (``IIP_PG_BIN_DIR``).
- Rotazione: gli ultimi ``keep_daily`` backup, piu' il primo di ogni mese per
  ``keep_monthly`` mesi.
"""

from __future__ import annotations

import os
import shutil
import subprocess  # noqa: S404 - comandi fissi, senza shell
from collections.abc import Sequence
from datetime import date, datetime
from pathlib import Path

PREFIX = "iip-"
SUFFIX = ".dump.gpg"


class BackupError(Exception):
    pass


def libpq_url(sqlalchemy_url: str) -> str:
    """'postgresql+psycopg://...' -> 'postgresql://...' (formato di pg_dump)."""
    scheme, sep, rest = sqlalchemy_url.partition("://")
    if not sep or not scheme.startswith("postgresql"):
        raise BackupError("URL del database non PostgreSQL")
    return "postgresql://" + rest


def _run(cmd: Sequence[str], stdin: bytes | None = None) -> bytes:
    proc = subprocess.run(list(cmd), input=stdin, capture_output=True, check=False)  # noqa: S603
    if proc.returncode != 0:
        # stderr di pg_dump/gpg non contiene la passphrase (passata via file).
        raise BackupError(
            f"{cmd[0]} terminato con codice {proc.returncode}: {proc.stderr[-500:]!r}"
        )
    return proc.stdout


def backup_name(at: datetime) -> str:
    return f"{PREFIX}{at:%Y%m%d-%H%M%S}{SUFFIX}"


def _pg(tool: str, pg_bin_dir: str) -> str:
    return str(Path(pg_bin_dir) / tool) if pg_bin_dir else tool


def create_backup(
    database_url: str,
    target_dir: Path,
    passphrase_file: Path,
    at: datetime,
    pg_bin_dir: str = "",
) -> Path:
    if not passphrase_file.is_file():
        raise BackupError(f"file della passphrase non trovato: {passphrase_file}")
    target_dir.mkdir(parents=True, exist_ok=True)
    out = target_dir / backup_name(at)
    tmp = out.with_suffix(out.suffix + ".part")
    dump = _run(
        [
            _pg("pg_dump", pg_bin_dir),
            "--format=custom",
            "--no-owner",
            f"--dbname={libpq_url(database_url)}",
        ]
    )
    _run(
        [
            "gpg",
            "--batch",
            "--yes",
            "--quiet",
            "--pinentry-mode",
            "loopback",
            "--symmetric",
            "--cipher-algo",
            "AES256",
            "--passphrase-file",
            str(passphrase_file),
            "--output",
            str(tmp),
        ],
        stdin=dump,
    )
    os.replace(tmp, out)  # il file definitivo compare solo se il backup e' completo
    os.chmod(out, 0o600)
    return out


def restore_backup(
    path: Path, database_url: str, passphrase_file: Path, pg_bin_dir: str = ""
) -> None:
    """Ripristina in un database (che deve essere vuoto o da sovrascrivere)."""
    dump = _run(
        [
            "gpg",
            "--batch",
            "--quiet",
            "--pinentry-mode",
            "loopback",
            "--decrypt",
            "--passphrase-file",
            str(passphrase_file),
            str(path),
        ]
    )
    _run(
        [
            _pg("pg_restore", pg_bin_dir),
            "--clean",
            "--if-exists",
            "--no-owner",
            f"--dbname={libpq_url(database_url)}",
        ],
        stdin=dump,
    )


def _backup_date(p: Path) -> date | None:
    try:
        return datetime.strptime(p.name[len(PREFIX) : len(PREFIX) + 8], "%Y%m%d").date()  # noqa: DTZ007
    except ValueError:
        return None


def files_to_delete(
    files: Sequence[Path], keep_daily: int = 14, keep_monthly: int = 12
) -> list[Path]:
    dated = sorted(
        ((d, p) for p in files if p.name.endswith(SUFFIX) and (d := _backup_date(p))),
        key=lambda x: x[1].name,
        reverse=True,
    )
    keep = {p for _, p in dated[:keep_daily]}
    months: dict[tuple[int, int], Path] = {}
    for d, p in sorted(dated, key=lambda x: x[1].name):
        months.setdefault((d.year, d.month), p)  # il primo backup di ogni mese
    for key in sorted(months, reverse=True)[:keep_monthly]:
        keep.add(months[key])
    return [p for _, p in dated if p not in keep]


def rotate(target_dir: Path, keep_daily: int = 14, keep_monthly: int = 12) -> list[Path]:
    victims = files_to_delete(list(target_dir.glob(f"{PREFIX}*{SUFFIX}")), keep_daily, keep_monthly)
    for p in victims:
        p.unlink()
    return victims


def copy_backup(path: Path, copy_dir: Path) -> Path:
    """Copia un backup (gia' cifrato) in una seconda cartella, ad esempio una cartella di
    OneDrive su un altro disco o nel cloud. Il file compare solo quando la copia e' completa."""
    if not copy_dir.is_dir():
        raise BackupError(f"cartella della copia non trovata: {copy_dir}")
    out = copy_dir / path.name
    tmp = out.with_suffix(out.suffix + ".part")
    shutil.copyfile(path, tmp)
    if tmp.stat().st_size != path.stat().st_size:
        tmp.unlink()
        raise BackupError("copia del backup incompleta")
    os.replace(tmp, out)
    return out


# --- prova di ripristino (ADR 0093) ---------------------------------------------------------

RESTORE_DB = "iip_prova_ripristino"
# tabelle contate dopo il ripristino: devono esserci e avere al massimo le righe di oggi
CHECK_TABLES = ("price_bar", "fact", "calc_run", "decision_snapshot", "journal_entry",
                "paper_order", "ai_comment", "alert_log")  # fmt: skip


def latest_backup(target_dir: Path) -> Path | None:
    files = sorted(target_dir.glob(f"{PREFIX}*{SUFFIX}"))
    return files[-1] if files else None


def _with_db(url: str, name: str) -> str:
    base, _, _ = url.rpartition("/")
    return f"{base}/{name}"


def _counts(url: str, tables: Sequence[str]) -> dict[str, int]:
    from sqlalchemy import create_engine, text

    eng = create_engine(url)
    try:
        with eng.connect() as c:
            out = {}
            for t in tables:
                exists = c.execute(text("SELECT to_regclass(:t)"), {"t": t}).scalar()
                out[t] = (
                    -1
                    if exists is None
                    else int(
                        c.execute(text(f"SELECT count(*) FROM {t}")).scalar_one()  # noqa: S608
                    )
                )
            return out
    finally:
        eng.dispose()


def _admin(url: str, sql: str) -> None:
    from sqlalchemy import create_engine, text

    eng = create_engine(_with_db(url, "postgres"), isolation_level="AUTOCOMMIT")
    try:
        with eng.connect() as c:
            c.execute(text(sql))
    finally:
        eng.dispose()


def restore_check(
    path: Path, database_url: str, passphrase_file: Path, pg_bin_dir: str = ""
) -> dict[str, object]:
    """Ripristina ``path`` in un database di prova, conta le righe delle tabelle principali,
    le confronta con il database vero e cancella il database di prova. Solleva BackupError
    se il ripristino fallisce o se mancano dati."""
    live = _counts(database_url, CHECK_TABLES)
    test_url = _with_db(database_url, RESTORE_DB)
    _admin(database_url, f'DROP DATABASE IF EXISTS "{RESTORE_DB}"')
    _admin(database_url, f'CREATE DATABASE "{RESTORE_DB}"')
    try:
        restore_backup(path, test_url, passphrase_file, pg_bin_dir)
        restored = _counts(test_url, CHECK_TABLES)
    finally:
        _admin(database_url, f'DROP DATABASE IF EXISTS "{RESTORE_DB}"')
    problems = [
        f"{t}: tabella assente nel backup" for t, n in restored.items() if n < 0 <= live[t]
    ] + [
        f"{t}: {restored[t]} righe nel backup contro {live[t]} oggi"
        for t in CHECK_TABLES
        if restored[t] > live[t] >= 0
    ]
    if live["price_bar"] > 0 and restored["price_bar"] <= 0:
        problems.append("price_bar: nessun prezzo nel backup")
    if problems:
        raise BackupError("prova di ripristino non superata: " + "; ".join(problems))
    return {"file": path.name, "righe": restored, "righe_oggi": live}
