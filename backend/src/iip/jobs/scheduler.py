"""Pianificazione con recupero delle esecuzioni saltate (computer spento o fonte non
raggiungibile).

Ogni job dichiara come si recupera un giorno perso:

- ``PER_DAY``: la fonte permette di chiedere un giorno passato (prezzi, cambi, file ESMA):
  si recupera ogni giorno lavorativo mancante, fino a ``max_backfill_days``.
- ``LATEST``: ogni esecuzione scarica tutto lo storico disponibile (bilanci, serie macro con
  le loro versioni): basta un'esecuzione per recuperare tutti i giorni persi.
- ``SNAPSHOT``: la fonte mostra solo lo stato di oggi (elenco corrente dei titoli SEC): i
  giorni persi non si recuperano e vengono registrati come tali, senza inventare nulla.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from enum import StrEnum
from typing import Any, Protocol
from zoneinfo import ZoneInfo

ROME = ZoneInfo("Europe/Rome")
# Dopo la chiusura delle borse USA (22:00 ora italiana) e la pubblicazione dei dati europei.
DEFAULT_RUN_TIME = time(23, 0)


class Mode(StrEnum):
    PER_DAY = "per_day"
    LATEST = "latest"
    SNAPSHOT = "snapshot"


class RunStatus(StrEnum):
    OK = "ok"
    FAILED = "failed"
    UNRECOVERABLE = "unrecoverable"  # giorno perso che la fonte non permette di recuperare


@dataclass(frozen=True)
class JobSpec:
    name: str
    mode: Mode
    run: Callable[[date], dict[str, Any]]  # restituisce dettagli da registrare
    max_backfill_days: int = 30
    weekdays_only: bool = True


@dataclass
class Plan:
    to_run: list[date] = field(default_factory=list)
    unrecoverable: list[date] = field(default_factory=list)


class RunStore(Protocol):
    def last_ok(self, job: str) -> date | None: ...

    def record(
        self,
        job: str,
        day: date,
        status: RunStatus,
        started_at: datetime,
        finished_at: datetime,
        details: dict[str, Any],
    ) -> None: ...


def business_days(start: date, end: date, weekdays_only: bool = True) -> list[date]:
    days = []
    d = start
    while d <= end:
        if not weekdays_only or d.weekday() < 5:
            days.append(d)
        d += timedelta(days=1)
    return days


def plan(spec: JobSpec, last_ok: date | None, today: date) -> Plan:
    """Quali giorni eseguire e quali dichiarare persi."""
    if last_ok is not None and last_ok >= today:
        return Plan()
    if last_ok is None:
        # Prima esecuzione: solo oggi. Lo storico si carica con un comando esplicito.
        return Plan(to_run=[today])
    missed = business_days(last_ok + timedelta(days=1), today, spec.weekdays_only)
    if today not in missed:
        missed.append(today)  # anche nei fine settimana si aggiorna lo stato corrente
    if spec.mode is Mode.LATEST:
        return Plan(to_run=[today])
    if spec.mode is Mode.SNAPSHOT:
        return Plan(to_run=[today], unrecoverable=[d for d in missed if d != today])
    keep = missed[-spec.max_backfill_days :]
    lost = missed[: -spec.max_backfill_days] if len(missed) > spec.max_backfill_days else []
    return Plan(to_run=keep, unrecoverable=lost)


@dataclass
class JobReport:
    job: str
    ran: list[date] = field(default_factory=list)
    failed: dict[date, str] = field(default_factory=dict)
    unrecoverable: list[date] = field(default_factory=list)


def run_due(
    specs: list[JobSpec],
    store: RunStore,
    now: Callable[[], datetime],
    tz: ZoneInfo = ROME,
    force: bool = False,
) -> list[JobReport]:
    """Esegue ogni job per i giorni dovuti. Un errore ferma il recupero di quel job (i giorni
    successivi restano da fare e verranno ritentati alla prossima esecuzione), non degli altri.
    Con ``force`` ogni job gira comunque per oggi, anche se oggi e' gia' andato a buon fine."""
    reports = []
    for spec in specs:
        today = now().astimezone(tz).date()
        p = plan(spec, store.last_ok(spec.name), today)
        if force and today not in p.to_run:
            p.to_run.append(today)
        rep = JobReport(job=spec.name)
        for d in p.unrecoverable:
            t = now()
            store.record(spec.name, d, RunStatus.UNRECOVERABLE, t, t, {"mode": spec.mode.value})
            rep.unrecoverable.append(d)
        for d in p.to_run:
            started = now()
            try:
                details = spec.run(d)
            except Exception as exc:  # noqa: BLE001 - un job non deve fermare gli altri
                store.record(spec.name, d, RunStatus.FAILED, started, now(), {"error": str(exc)})
                rep.failed[d] = str(exc)
                break
            store.record(spec.name, d, RunStatus.OK, started, now(), details)
            rep.ran.append(d)
        reports.append(rep)
    return reports


def next_run_at(now: datetime, run_time: time = DEFAULT_RUN_TIME, tz: ZoneInfo = ROME) -> datetime:
    local = now.astimezone(tz)
    candidate = datetime.combine(local.date(), run_time, tzinfo=tz)
    if candidate <= local:
        candidate = datetime.combine(local.date() + timedelta(days=1), run_time, tzinfo=tz)
    return candidate


class MemoryRunStore:
    """Registro in memoria, per i test."""

    def __init__(self) -> None:
        self.rows: list[tuple[str, date, RunStatus, dict[str, Any]]] = []

    def last_ok(self, job: str) -> date | None:
        days = [d for j, d, s, _ in self.rows if j == job and s is RunStatus.OK]
        return max(days) if days else None

    def record(
        self,
        job: str,
        day: date,
        status: RunStatus,
        started_at: datetime,
        finished_at: datetime,
        details: dict[str, Any],
    ) -> None:
        self.rows.append((job, day, status, details))
