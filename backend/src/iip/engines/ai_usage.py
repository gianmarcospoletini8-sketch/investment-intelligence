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

MODEL_VERSION = "1.2"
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
    "scenario": "Scenari a parole",
    "rischi": "Nuovi rischi nei 10-K",
    "movimento": "Perche' si e' mosso",
    "assenza": "Cosa mi sono perso",
    "confronto": "Confronto ragionato",
    "bilancio": "Bilancio del trimestre",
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


# --- bilancio mensile costo contro uso (ADR 0058) -------------------------------------------

BATCHABLE = {"commento", "report", "notizie"}  # lavori che possono aspettare il blocco
MIN_CALLS = 5  # sotto, troppo poche chiamate per un consiglio
LOW_CACHE = 0.30
RISE = 0.50  # aumento del costo di una funzione rispetto al mese prima
RISE_MIN_USD = 1.0
NEAR_CAP = 0.90
WIDE_MARGIN = 0.30


class ReviewLine(BaseModel):
    key: str
    label: str
    calls: int
    cost_usd: float
    cost_per_call_usd: float | None
    prev_cost_usd: float
    change: float | None  # variazione del costo rispetto al mese prima


class MonthlyReview(BaseModel):
    month: str
    budget_usd: float
    total_usd: float
    prev_total_usd: float
    calls: int
    share: float | None
    cache_share: float | None
    batch_share: float | None
    lines: list[ReviewLine]
    advice: list[str]


def monthly_review(
    month: str, rows: list[UsageRow], prev: list[UsageRow], budget: float
) -> MonthlyReview:
    """Bilancio di un mese chiuso: costo e chiamate per funzione, confronto col mese prima
    e consigli da regole fisse (nessun consiglio senza abbastanza chiamate)."""
    tot = bucket(month, month, rows)
    before = {b.key: b for b in group(prev, "feature")}
    lines: list[ReviewLine] = []
    advice: list[str] = []
    for b in group(rows, "feature"):
        p = before.get(b.key)
        pc = p.cost_usd if p else 0.0
        change = (b.cost_usd - pc) / pc if pc > 0 else None
        lines.append(
            ReviewLine(
                key=b.key,
                label=b.label,
                calls=b.calls,
                cost_usd=b.cost_usd,
                cost_per_call_usd=b.cost_per_call_usd,
                prev_cost_usd=pc,
                change=change,
            )
        )
        if b.calls < MIN_CALLS:
            continue
        if b.key in BATCHABLE and (b.batch_share or 0) < 0.5:
            advice.append(
                f"{b.label}: {1 - (b.batch_share or 0):.0%} delle chiamate subito; "
                "in blocco costerebbero la meta'."
            )
        if b.cache_share is not None and b.cache_share < LOW_CACHE:
            advice.append(
                f"{b.label}: solo {b.cache_share:.0%} dei token d'ingresso dalla cache; "
                "le istruzioni fisse andrebbero riusate di piu'."
            )
        if change is not None and change > RISE and b.cost_usd - pc >= RISE_MIN_USD:
            advice.append(
                f"{b.label}: costo salito del {change:.0%} ({pc:.2f} -> {b.cost_usd:.2f} $)."
            )
    share = tot.cost_usd / budget if budget > 0 else None
    if share is not None and share >= NEAR_CAP:
        advice.append(
            f"Spesa al {share:.0%} del limite: valutare commenti alle schede meno frequenti "
            "(IIP_AI_COMMENT_EVERY_DAYS) o un limite piu' alto."
        )
    elif share is not None and rows and share <= WIDE_MARGIN:
        advice.append(
            f"Spesa al {share:.0%} del limite: c'e' margine, nessun risparmio necessario."
        )
    return MonthlyReview(
        month=month,
        budget_usd=budget,
        total_usd=tot.cost_usd,
        prev_total_usd=float(sum((r.cost_usd for r in prev), Decimal(0))),
        calls=tot.calls,
        share=share,
        cache_share=tot.cache_share,
        batch_share=tot.batch_share,
        lines=lines,
        advice=advice,
    )
