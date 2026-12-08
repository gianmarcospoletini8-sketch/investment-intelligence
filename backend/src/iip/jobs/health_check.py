"""Raccoglie i dati del controllo di salute (database e cartella dei backup) e invia il
messaggio (ADR 0020). La logica delle regole sta in ``iip.jobs.health``."""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path

from sqlalchemy.orm import Session

from iip.config import Settings
from iip.dal import notify
from iip.db.runs import DbRunStore
from iip.jobs.backup import PREFIX, SUFFIX
from iip.jobs.health import HealthReport, JobState, check_health, format_message
from iip.jobs.scheduler import ROME, JobSpec

log = logging.getLogger("iip")

# Finestra per prezzi smentiti e quarantena: poco piu' di un giorno, cosi' un controllo al
# giorno non perde nulla tra un aggiornamento e il successivo.
RECENT = timedelta(hours=26)


def _names(folder: Path) -> list[str]:
    return [p.name for p in folder.glob(f"{PREFIX}*{SUFFIX}")] if folder.is_dir() else []


def collect(
    settings: Settings,
    session_factory: Callable[[], Session],
    specs: list[JobSpec],
    disabled: list[str],
    now: datetime,
) -> HealthReport:
    store = DbRunStore(session_factory)
    states = []
    for spec in specs:
        latest = store.latest(spec.name)
        status, details, run_date = latest if latest else (None, {}, None)
        states.append(
            JobState(
                job=spec.name,
                last_status=status,
                last_ok=store.last_ok(spec.name),
                last_error=str(details.get("error", "")) or None,
                weekdays_only=spec.weekdays_only,
                last_run_date=run_date,
            )
        )
    backup_active = any(s.name == "backup" for s in specs)
    names = _names(Path(settings.backup_dir)) if backup_active else None
    copies = None
    if backup_active and settings.backup_copy_dir:
        copies = _names(Path(settings.backup_copy_dir))
    since = now - RECENT
    local = now.astimezone(ROME)
    return check_health(
        at=local,
        today=local.date(),
        jobs=states,
        disabled=disabled,
        backup_names=names,
        disputed_prices=store.disputed_since(since),
        new_quarantine=store.quarantined_since(since),
        copy_names=copies,
    )


def deliver(settings: Settings, report: HealthReport, force: bool = False) -> str:
    """Scrive il messaggio nel log e, se configurato, lo invia su Telegram.
    Restituisce una riga sull'esito dell'invio. Non solleva mai eccezioni."""
    log.info("controllo di salute:\n%s", format_message(report))
    # Ogni sera solo cio' che cambia; i job non attivi si mostrano se qualcosa non va.
    text = format_message(report, show_inactive=not report.ok)
    if not settings.telegram_bot_token or not settings.telegram_chat_id:
        return "messaggio non inviato: bot Telegram non configurato"
    if not force and settings.notify_mode == "problemi" and report.ok:
        return "messaggio non inviato: tutto in ordine e IIP_NOTIFY_MODE=problemi"
    try:
        notify.send_telegram(settings.telegram_bot_token, settings.telegram_chat_id, text)
    except notify.NotifyError as exc:
        log.warning("invio su Telegram non riuscito: %s", exc)
        return f"invio su Telegram non riuscito: {exc}"
    return "messaggio inviato su Telegram"
