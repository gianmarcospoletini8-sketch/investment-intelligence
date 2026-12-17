"""Scadenze del debito (ADR 0071): quanto debito va rimborsato e quando, rispetto alla cassa
e al flusso di cassa libero. Dati della nota al bilancio, nessuna stima."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from iip.engines.fundamentals.concepts import Item
from iip.engines.fundamentals.statements import FinancialHistory

MODEL_VERSION = "1.0"
BUCKETS = (
    (Item.DEBT_DUE_Y1, "entro 12 mesi"),
    (Item.DEBT_DUE_Y2, "secondo anno"),
    (Item.DEBT_DUE_Y3, "terzo anno"),
    (Item.DEBT_DUE_Y4, "quarto anno"),
    (Item.DEBT_DUE_Y5, "quinto anno"),
    (Item.DEBT_DUE_LATER, "oltre cinque anni"),
)
WALL_SHARE = 0.25  # un anno con oltre un quarto delle scadenze e' un "muro"


def schedule(history: FinancialHistory) -> dict[str, Any]:
    base: dict[str, Any] = {
        "model_version": MODEL_VERSION,
        "regole": (
            "Livello basso se le scadenze dei prossimi due anni sono coperte da cassa + un anno "
            "di flusso libero; medio se da cassa + due anni; altrimenti alto. Muro: un anno "
            f"entro i cinque con oltre il {WALL_SHARE:.0%} delle scadenze."
        ),
    }
    last = next(
        (y for y in reversed(history.years) if any(y.get(i) is not None for i, _ in BUCKETS)),
        None,
    )
    if last is None:
        return base | {
            "livello": "non_valutabile",
            "motivo": "la societa' non riporta le scadenze del debito in XBRL (o non ha debito)",
        }
    rows = [(label, last.get(i)) for i, label in BUCKETS]
    amounts = [float(v) for _, v in rows if v is not None]
    total = sum(amounts)
    cash = last.get(Item.CASH)
    fcf = last.get(Item.FREE_CASH_FLOW)
    cash_f = float(cash) if cash is not None else 0.0
    fcf_f = max(float(fcf), 0.0) if fcf is not None else 0.0
    due2 = sum(float(v) for _, v in rows[:2] if v is not None)
    if due2 <= cash_f + fcf_f:
        level = "basso"
    elif due2 <= cash_f + 2 * fcf_f:
        level = "medio"
    else:
        level = "alto"
    walls = [
        label
        for label, v in rows[:5]
        if v is not None and total > 0 and float(v) / total > WALL_SHARE
    ]
    interest = last.get(Item.INTEREST_EXPENSE)
    debt = last.get(Item.TOTAL_DEBT)
    cost = float(interest) / float(debt) if interest is not None and debt and debt > 0 else None
    notes = []
    if cash is None:
        notes.append("cassa non riportata: considerata zero")
    if fcf is None:
        notes.append("flusso di cassa libero non disponibile: considerato zero")
    return base | {
        "livello": level,
        "esercizio": last.fiscal_year_end.isoformat(),
        "valuta": last.currency,
        "scadenze": [{"quando": label, "importo": _f(v)} for label, v in rows],
        "totale": total,
        "prossimi_due_anni": due2,
        "cassa": _f(cash),
        "flusso_libero": _f(fcf),
        "anni_di_flusso_per_due_anni": max(due2 - cash_f, 0.0) / fcf_f if fcf_f > 0 else None,
        "muri": walls,
        "costo_medio_debito": cost,
        "note": notes,
    }


def _f(v: Decimal | None) -> float | None:
    return float(v) if v is not None else None
