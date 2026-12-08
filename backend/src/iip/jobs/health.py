"""Controllo di salute degli aggiornamenti automatici (ADR 0020).

Dopo ogni esecuzione dei job il worker controlla che la piattaforma stia davvero lavorando
da sola e lo riassume in un messaggio breve, in italiano:

- ogni job attivo e' andato a buon fine di recente (non fermo da piu' di un giorno
  lavorativo) e la sua ultima esecuzione non e' fallita;
- i job non attivabili (chiave mancante, file assente) sono elencati con il motivo;
- l'ultimo backup cifrato ha al massimo ``MAX_BACKUP_AGE_DAYS`` giorni;
- i prezzi smentiti da una seconda fonte e i dati messi in quarantena nelle ultime ore
  sono segnalati, perche' vanno guardati da una persona.

Qui solo logica pura: le letture dal database e dalla cartella dei backup stanno nel CLI.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from iip.jobs.backup import PREFIX, SUFFIX

MAX_BACKUP_AGE_DAYS = 2
MAX_ERROR_CHARS = 160


@dataclass(frozen=True)
class JobState:
    """Ultima esecuzione registrata di un job e ultimo giorno andato a buon fine."""

    job: str
    last_status: str | None  # 'ok' | 'failed' | 'unrecoverable' | None se mai eseguito
    last_ok: date | None
    last_error: str | None = None
    weekdays_only: bool = True
    last_run_date: date | None = None  # giorno a cui si riferisce l'ultima esecuzione


@dataclass
class HealthReport:
    at: datetime
    problems: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    ok_jobs: list[str] = field(default_factory=list)
    # Job non attivabili (chiave o file mancante): stato voluto o noto, non un guasto.
    inactive: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.problems


def previous_business_day(d: date) -> date:
    d -= timedelta(days=1)
    while d.weekday() >= 5:
        d -= timedelta(days=1)
    return d


def _short(text: str) -> str:
    text = " ".join(text.split())
    return text if len(text) <= MAX_ERROR_CHARS else text[: MAX_ERROR_CHARS - 3] + "..."


def backup_date(name: str) -> date | None:
    if not (name.startswith(PREFIX) and name.endswith(SUFFIX)):
        return None
    try:
        return datetime.strptime(name[len(PREFIX) : len(PREFIX) + 8], "%Y%m%d").date()  # noqa: DTZ007
    except ValueError:
        return None


def check_health(
    at: datetime,
    today: date,
    jobs: Iterable[JobState],
    disabled: Iterable[str] = (),
    backup_names: Iterable[str] | None = None,
    disputed_prices: int = 0,
    new_quarantine: dict[str, int] | None = None,
    copy_names: Iterable[str] | None = None,
) -> HealthReport:
    """``today`` e' la data italiana del controllo. ``backup_names`` None = job di backup non
    attivo (gia' riportato tra i ``disabled``); ``copy_names`` None = copia non configurata."""
    rep = HealthReport(at=at)
    for js in jobs:
        # Un job e' in regola se l'ultimo giorno riuscito e' oggi o l'ultimo giorno utile prima.
        if js.weekdays_only:
            oldest_fine = previous_business_day(today)
        else:
            oldest_fine = today - timedelta(days=1)
        if js.last_status is None or js.last_ok is None:
            if js.last_status == "failed":
                rep.problems.append(
                    f"{js.job}: non e' mai andato a buon fine ({_short(js.last_error or '')})"
                )
            else:
                rep.problems.append(f"{js.job}: mai eseguito")
            continue
        # Un errore seguito (o preceduto, per lo stesso giorno) da un'esecuzione riuscita
        # non e' un problema: il dato di quel giorno c'e'.
        failed_open = js.last_status == "failed" and (
            js.last_run_date is None or js.last_ok < js.last_run_date
        )
        if failed_open:
            rep.problems.append(
                f"{js.job}: ultima esecuzione fallita ({_short(js.last_error or '')})"
            )
        elif js.last_ok < oldest_fine:
            rep.problems.append(
                f"{js.job}: fermo, ultimo aggiornamento riuscito il {js.last_ok:%d/%m/%Y}"
            )
        else:
            rep.ok_jobs.append(js.job)
    rep.inactive = list(disabled)
    for label, names in (("backup", backup_names), ("copia dei backup", copy_names)):
        if names is None:
            continue
        dates = [d for n in names if (d := backup_date(n))]
        if not dates:
            rep.problems.append(f"{label}: nessun backup trovato")
        elif (today - max(dates)).days > MAX_BACKUP_AGE_DAYS:
            rep.problems.append(f"{label}: l'ultimo e' del {max(dates):%d/%m/%Y}")
    if disputed_prices:
        rep.warnings.append(
            f"{disputed_prices} prezzi smentiti da una seconda fonte: "
            "esclusi dai calcoli, da guardare"
        )
    if new_quarantine:
        total = sum(new_quarantine.values())
        by_source = ", ".join(
            f"{src} {n}" for src, n in sorted(new_quarantine.items(), key=lambda x: -x[1])
        )
        rep.warnings.append(
            f"{total} dati nuovi in quarantena (formato o valore sospetto): {by_source}"
        )
    return rep


def format_message(rep: HealthReport, show_inactive: bool = True) -> str:
    """Testo del messaggio: prima l'esito, poi i problemi e gli avvisi. I job non attivi
    (sempre gli stessi finche' non si aggiunge una chiave) si possono omettere dal messaggio
    quotidiano, per non ripeterli ogni sera."""
    when = f"{rep.at:%d/%m/%Y %H:%M}"
    if rep.ok:
        n = len(rep.ok_jobs)
        head = f"Investment Intelligence, {when}: tutto in ordine ({n} aggiornamenti riusciti)."
    else:
        head = f"Investment Intelligence, {when}: {len(rep.problems)} problemi da guardare."
    lines = [head]
    if rep.problems:
        lines.append("")
        lines.append("Problemi:")
        lines += [f"- {p}" for p in rep.problems]
    if rep.warnings:
        lines.append("")
        lines.append("Avvisi:")
        lines += [f"- {w}" for w in rep.warnings]
    if show_inactive and rep.inactive:
        lines.append("")
        lines.append("Non attivi (chiave o file mancante):")
        lines += [f"- {r}" for r in rep.inactive]
    if not rep.ok:
        lines.append("")
        lines.append("I giorni falliti vengono ritentati da soli al prossimo aggiornamento.")
    return "\n".join(lines)
