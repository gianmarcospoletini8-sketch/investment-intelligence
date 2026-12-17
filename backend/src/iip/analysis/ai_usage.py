"""Consumo dell'API di Claude dal database (ADR 0056)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from zoneinfo import ZoneInfo

from iip.config import Settings
from iip.db.repository import Repository
from iip.engines import ai_usage as usage
from iip.engines.alerts.rules import Alert, ai_budget_alert

ROME = ZoneInfo("Europe/Rome")
MONTHS = 12


def _month_start(t: datetime, back: int = 0) -> datetime:
    n = t.astimezone(UTC)
    m = n.month - 1 - back
    return datetime(n.year + m // 12, m % 12 + 1, 1, tzinfo=UTC)


def usage_view(
    repo: Repository, settings: Settings, now: datetime, months: int = MONTHS
) -> dict[str, Any]:
    """Pagina Consumo AI: mese in corso per funzione e modello, ultimi mesi, limite."""
    start = _month_start(now)
    raw = repo.ai_usage_rows(_month_start(now, months - 1))
    rows = [usage.UsageRow.model_validate(r) for r in raw]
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
        "modelli": {
            "abituale": settings.ai_model_routine,
            "approfondito": settings.ai_model_deep,
            "notizie": settings.ai_model_news,
        },
        "soglia_avviso": usage.WARN_SHARE,
        "regole": [
            "Istruzioni fisse in cache: si pagano una volta e poi si rileggono a prezzo ridotto.",
            "Lavori non urgenti in blocco (Batch API, meta' prezzo).",
            "Nessuna chiamata se i dati della scheda non sono cambiati.",
            "Commenti alle schede ogni 14 giorni, report settimanale il sabato.",
        ],
        "versione_modello": usage.MODEL_VERSION,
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
    return [ai_budget_alert(start.strftime("%Y-%m"), state.spent_usd, state.budget_usd,
                            state.projected_usd)]  # fmt: skip
