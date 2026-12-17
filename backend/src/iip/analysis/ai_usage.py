"""Consumo dell'API di Claude dal database (ADR 0056)."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

from iip.analysis.ai_quality import quality_view
from iip.config import Settings
from iip.db.repository import Repository
from iip.engines import ai_usage as usage
from iip.engines.alerts.rules import Alert, ai_budget_alert, ai_key_alert, ai_month_alert

ROME = ZoneInfo("Europe/Rome")
MONTHS = 12
REVIEW_DAYS = 7  # il bilancio del mese chiuso parte nei primi giorni del mese nuovo


def _month_start(t: datetime, back: int = 0) -> datetime:
    n = t.astimezone(UTC)
    m = n.month - 1 - back
    return datetime(n.year + m // 12, m % 12 + 1, 1, tzinfo=UTC)


def usage_view(
    repo: Repository, settings: Settings, now: datetime, months: int = MONTHS
) -> dict[str, Any]:
    """Pagina Consumo AI: mese in corso per funzione e modello, ultimi mesi, limite."""
    start = _month_start(now)
    raw = repo.ai_usage_rows(_month_start(now, max(months - 1, 2)))
    every = [usage.UsageRow.model_validate(r) for r in raw]
    first = _month_start(now, months - 1)
    rows = [r for r in every if r.created_at >= first]
    month = [r for r in rows if r.created_at >= start]
    state = usage.budget_state(
        repo.ai_spend_since(start), settings.ai_monthly_budget_usd, now.astimezone(ROME).date()
    )
    return {
        "as_of": now.isoformat(),
        "limite": state.model_dump(mode="json"),
        "mese": {
            "totale": usage.bucket("mese", "Mese in corso", month).model_dump(mode="json"),
            "per_funzione": [b.model_dump(mode="json") for b in usage.group(month, "feature")],
            "per_modello": [b.model_dump(mode="json") for b in usage.group(month, "model")],
        },
        "per_mese": [b.model_dump(mode="json") for b in usage.group(rows, "month")],
        "mese_scorso": last_review(every, settings, now).model_dump(mode="json"),
        "qualita": quality_view(repo, settings, now),
        "modelli": {
            "abituale": settings.ai_model_routine,
            "approfondito": settings.ai_model_deep,
            "notizie": settings.ai_model_news,
            "report": settings.ai_model_report,
        },
        "riduzione": _reduction(state.spent_usd, settings),
        "soglia_avviso": usage.WARN_SHARE,
        "regole": [
            "Istruzioni fisse in cache: si pagano una volta e poi si rileggono a prezzo ridotto.",
            "Lavori non urgenti in blocco (Batch API, meta' prezzo).",
            "Nessuna chiamata se i dati della scheda non sono cambiati.",
            "Commenti alle schede ogni 14 giorni, report settimanale il sabato.",
            "Vicino al limite i lavori automatici passano al modello piu' economico; "
            "le richieste fatte con un pulsante no.",
        ],
        "versione_modello": usage.MODEL_VERSION,
    }


def last_review(
    rows: list[usage.UsageRow], settings: Settings, now: datetime
) -> usage.MonthlyReview:
    """Bilancio costo contro uso del mese chiuso (ADR 0058), confrontato col mese prima."""
    start, prev_start = _month_start(now, 1), _month_start(now, 2)
    end = _month_start(now)
    month = [r for r in rows if start <= r.created_at < end]
    prev = [r for r in rows if prev_start <= r.created_at < start]
    return usage.monthly_review(
        start.strftime("%Y-%m"), month, prev, settings.ai_monthly_budget_usd
    )


def _reduction(spent: float, settings: Settings) -> dict[str, Any]:
    """Riduzione automatica dei modelli di routine (ADR 0057): soglia, se e' attiva ora e
    quale modello userebbero commenti in blocco e report."""
    budget = settings.ai_monthly_budget_usd
    share = settings.ai_downgrade_share
    jobs = {"commenti": settings.ai_model_routine, "report": settings.ai_model_report}
    now = {
        k: usage.routine_model(m, Decimal(str(spent)), budget, share)[0] for k, m in jobs.items()
    }
    return {
        "soglia": share,
        "spenta": share >= 1 or budget <= 0,
        "attiva": any(now[k] != jobs[k] for k in jobs),
        "da_usd": share * budget if budget > 0 else None,
        "modelli": [{"lavoro": k, "normale": jobs[k], "ora": now[k]} for k in jobs],
    }


def budget_alerts(repo: Repository, settings: Settings, now: datetime) -> list[Alert]:
    """Avviso Telegram quando la spesa del mese passa l'80% del limite (una volta al mese)."""
    if settings.ai_monthly_budget_usd <= 0:
        return []
    start = _month_start(now)
    state = usage.budget_state(
        repo.ai_spend_since(start), settings.ai_monthly_budget_usd, now.astimezone(ROME).date()
    )
    if state.level == "ok":
        return []
    reduced = bool(_reduction(state.spent_usd, settings)["attiva"])
    return [ai_budget_alert(start.strftime("%Y-%m"), state.spent_usd, state.budget_usd,
                            state.projected_usd, reduced)]  # fmt: skip


def month_review_alerts(repo: Repository, settings: Settings, now: datetime) -> list[Alert]:
    """Nei primi giorni del mese, il bilancio del mese chiuso su Telegram (una volta)."""
    if now.astimezone(ROME).day > REVIEW_DAYS:
        return []
    raw = repo.ai_usage_rows(_month_start(now, 2))
    rows = [usage.UsageRow.model_validate(r) for r in raw]
    rev = last_review(rows, settings, now)
    if rev.calls == 0:
        return []
    top = [(ln.label, ln.cost_usd) for ln in rev.lines[:3]]
    return [ai_month_alert(rev.month, rev.total_usd, rev.budget_usd, rev.prev_total_usd,
                           rev.calls, top, rev.advice)]  # fmt: skip


def key_days_left(settings: Settings, now: datetime) -> int | None:
    if settings.ai_key_expires is None or not settings.anthropic_api_key:
        return None
    return (settings.ai_key_expires - now.astimezone(ROME).date()).days


def key_alerts(settings: Settings, now: datetime) -> list[Alert]:
    """Avviso Telegram 30, 14, 7, 3, 1 giorni prima della scadenza della chiave (ADR 0087)."""
    days = key_days_left(settings, now)
    if days is None or settings.ai_key_expires is None:
        return []
    alert = ai_key_alert(settings.ai_key_expires, days)
    return [alert] if alert else []
