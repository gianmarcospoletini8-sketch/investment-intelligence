"""Consumo dell'API di Claude (ADR 0056). Funzioni pure.

Riassume le chiamate registrate (analisi, testi sulle schede, report, notizie) per mese,
per funzione e per modello: costo, token, quota di token letti dalla cache e costo medio
per chiamata. Dice a che punto si e' del limite mensile e quanto si spendera' a fine mese
al ritmo attuale.

Riduzione automatica (ADR 0057): oltre una quota del limite (80%) i lavori di routine che
partono da soli (commenti in blocco alle schede, report settimanale) scendono di un gradino
di modello (Opus -> Sonnet -> Haiku). Le richieste fatte dall'utente con un pulsante non
cambiano modello.
"""

from __future__ import annotations

import calendar
from collections import defaultdict
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict

MODEL_VERSION = "1.1"
WARN_SHARE = 0.80  # avviso all'80% del limite mensile
DOWNGRADE_SHARE = 0.80  # da qui i lavori di routine passano al modello piu' economico

# gradini dal piu' caro al piu' economico, riconosciuti dal nome del modello
LADDER = ("opus", "sonnet", "haiku")

FEATURES = {
    "analisi": "Analisi AI dei titoli",
    "commento": "Commenti alle schede",
    "avvocato": "Avvocato del diavolo",
    "prova": "Prova alla cieca dei modelli",
    "report": "Report settimanale",
    "notizie": "Classificazione delle notizie",
}


class UsageRow(BaseModel):
    """Una chiamata (o una richiesta di un blocco) con i suoi token e il costo."""

    model_config = ConfigDict(frozen=True)

    created_at: datetime
    feature: str
    model: str
    mode: str  # subito / blocco
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0
    cost_usd: Decimal = Decimal(0)


class Bucket(BaseModel):
    key: str
    label: str
    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0
    batch_calls: int = 0
    cost_usd: float = 0.0
    cost_per_call_usd: float | None = None
    cache_share: float | None = None  # token di ingresso letti dalla cache
    batch_share: float | None = None


def bucket(key: str, label: str, rows: list[UsageRow]) -> Bucket:
    cost = sum((r.cost_usd for r in rows), Decimal(0))
    inp = sum(r.input_tokens for r in rows)
    cr = sum(r.cache_read_tokens for r in rows)
    cw = sum(r.cache_write_tokens for r in rows)
    batch = sum(1 for r in rows if r.mode == "blocco")
    total_in = inp + cr + cw
    return Bucket(
        key=key,
        label=label,
        calls=len(rows),
        input_tokens=inp,
        output_tokens=sum(r.output_tokens for r in rows),
        cache_read_tokens=cr,
        cache_write_tokens=cw,
        batch_calls=batch,
        cost_usd=float(cost),
        cost_per_call_usd=float(cost) / len(rows) if rows else None,
        cache_share=cr / total_in if total_in else None,
        batch_share=batch / len(rows) if rows else None,
    )


def group(rows: list[UsageRow], by: str) -> list[Bucket]:
    """Raggruppa per ``feature``, ``model`` o ``month`` (AAAA-MM); costo decrescente,
    tranne i mesi che restano in ordine di tempo."""
    parts: dict[str, list[UsageRow]] = defaultdict(list)
    for r in rows:
        k = r.created_at.strftime("%Y-%m") if by == "month" else getattr(r, by)
        parts[k].append(r)
    out = [bucket(k, FEATURES.get(k, k) if by == "feature" else k, v) for k, v in parts.items()]
    if by == "month":
        return sorted(out, key=lambda b: b.key)
    return sorted(out, key=lambda b: -b.cost_usd)


class BudgetState(BaseModel):
    budget_usd: float
    spent_usd: float
    share: float | None
    projected_usd: float
    projected_share: float | None
    level: str  # ok / attenzione / superato
    days_elapsed: int
    days_in_month: int


def budget_state(spent: Decimal, budget: float, today: date) -> BudgetState:
    """A che punto si e' del limite e proiezione lineare a fine mese."""
    days = calendar.monthrange(today.year, today.month)[1]
    elapsed = today.day
    s = float(spent)
    projected = s / elapsed * days if elapsed else s
    share = s / budget if budget > 0 else None
    level = "ok"
    if share is not None and share >= 1:
        level = "superato"
    elif share is not None and share >= WARN_SHARE:
        level = "attenzione"
    return BudgetState(
        budget_usd=budget,
        spent_usd=s,
        share=share,
        projected_usd=projected,
        projected_share=projected / budget if budget > 0 else None,
        level=level,
        days_elapsed=elapsed,
        days_in_month=days,
    )


def cheaper_model(model: str) -> str:
    """Il modello di un gradino piu' economico della stessa generazione (stesso suffisso);
    Haiku e modelli sconosciuti restano come sono."""
    for i, family in enumerate(LADDER[:-1]):
        if family in model:
            return model.replace(family, LADDER[i + 1], 1)
    return model


def routine_model(
    configured: str, spent: Decimal, budget: float, share: float = DOWNGRADE_SHARE
) -> tuple[str, bool]:
    """Modello per un lavoro di routine: quello configurato, o quello di un gradino sotto se
    la spesa del mese ha passato ``share`` del limite. Ritorna (modello, ridotto)."""
    if budget <= 0 or float(spent) < share * budget:
        return configured, False
    cheaper = cheaper_model(configured)
    return cheaper, cheaper != configured
