"""Periodo di riflessione per gli acquisti fuori piano (ADR 0060). Funzioni pure.

Un "compro" scritto nel diario quando la scheda non dice di comprare (o non c'e' una scheda
valutabile) non diventa subito una decisione: resta in attesa per 48 ore. Passate le ore,
si conferma (la decisione si registra col prezzo di quel momento) o si lascia perdere.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

MODEL_VERSION = "1.0"
COOLING_HOURS = 48
PLAN_BUY = "compra"
NOT_EVALUABLE = "non_valutabile"


def off_plan_reasons(card: dict[str, Any] | None) -> list[str]:
    """Perche' un acquisto e' fuori piano; lista vuota se il piano dice di comprare."""
    if card is None:
        return ["nessuna scheda decisionale per questo titolo"]
    if card.get("judgment") == NOT_EVALUABLE:
        return ["la scheda non e' valutabile"]
    plan = card.get("piano") or {}
    action = plan.get("action")
    if action != PLAN_BUY:
        label = plan.get("label") or action or "nessuna azione"
        return [f"il piano della scheda dice: {label}"]
    return []


def ready_at(created: datetime, hours: int = COOLING_HOURS) -> datetime:
    return created + timedelta(hours=hours)


def wait_state(created: datetime, now: datetime, hours: int = COOLING_HOURS) -> dict[str, Any]:
    """Quando finisce l'attesa e quante ore mancano (0 se finita)."""
    end = ready_at(created, hours)
    left = max(0.0, (end - now).total_seconds() / 3600)
    return {"pronto_dal": end.isoformat(), "pronto": left == 0, "ore_mancanti": round(left, 1)}
