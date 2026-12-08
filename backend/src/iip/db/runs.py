"""Registro delle esecuzioni dei job nel database (tabella job_run)."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, aliased

from iip.db.schema import JobRunRow, PriceBarRow, QuarantineRow


class DbRunStore:
    def __init__(self, session_factory: Callable[[], Session]):
        self._sf = session_factory

    def last_ok(self, job: str) -> date | None:
        with self._sf() as s:
            q = select(func.max(JobRunRow.run_date)).where(
                JobRunRow.job == job, JobRunRow.status == "ok"
            )
            return s.execute(q).scalar_one_or_none()

    def record(
        self,
        job: str,
        day: date,
        status: Any,
        started_at: datetime,
        finished_at: datetime,
        details: dict[str, Any],
    ) -> None:
        with self._sf() as s, s.begin():
            s.add(
                JobRunRow(
                    job=job,
                    run_date=day,
                    status=str(status),
                    started_at=started_at,
                    finished_at=finished_at,
                    details=details,
                )
            )

    def latest(self, job: str) -> tuple[str, dict[str, Any], date] | None:
        """Stato e dettagli dell'ultima esecuzione registrata (per il controllo di salute)."""
        with self._sf() as s:
            q = (
                select(JobRunRow.status, JobRunRow.details, JobRunRow.run_date)
                .where(JobRunRow.job == job)
                .order_by(JobRunRow.finished_at.desc(), JobRunRow.id.desc())
                .limit(1)
            )
            row = s.execute(q).first()
            return (row[0], row[1], row[2]) if row else None

    def disputed_since(self, since: datetime) -> int:
        """Prezzi smentiti a posteriori da una seconda fonte, salvati dopo ``since``."""
        with self._sf() as s:
            q = select(func.count()).where(
                PriceBarRow.reconciliation == "disputed", PriceBarRow.retrieved_at >= since
            )
            return int(s.execute(q).scalar_one())

    def quarantined_since(self, since: datetime) -> dict[str, int]:
        """Dati messi in quarantena dopo ``since``, non risolti e davvero nuovi, per fonte.

        Le fonti scaricate per intero a ogni esecuzione (bilanci, serie macro) rimettono in
        quarantena ogni volta gli stessi valori: si contano solo le coppie entita'/motivo che
        prima di ``since`` non erano gia' state segnalate."""
        older = aliased(QuarantineRow)
        seen_before = (
            select(older.id)
            .where(
                older.source_id == QuarantineRow.source_id,
                older.entity == QuarantineRow.entity,
                older.reason == QuarantineRow.reason,
                older.detected_at < since,
            )
            .exists()
        )
        with self._sf() as s:
            q = (
                select(
                    QuarantineRow.source_id,
                    func.count(
                        func.distinct(func.concat(QuarantineRow.entity, "|", QuarantineRow.reason))
                    ),
                )
                .where(
                    QuarantineRow.detected_at >= since,
                    QuarantineRow.resolved_at.is_(None),
                    ~seen_before,
                )
                .group_by(QuarantineRow.source_id)
            )
            return {src: int(n) for src, n in s.execute(q).all()}
