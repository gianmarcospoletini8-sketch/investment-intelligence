"""Fondo di emergenza (ADR 0064). Funzioni pure.

Quanti mesi di spese tenere in liquidita' prima di investire il resto. Regole pratiche
dichiarate (non una legge): si parte da 3 mesi e si aggiunge per ogni fattore che rende
piu' probabile o piu' lunga una spesa imprevista o un calo di reddito; massimo 12 mesi.
"""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

MODEL_VERSION = "1.0"
BASE_MONTHS = 3
MAX_MONTHS = 12


class Work(StrEnum):
    STABLE = "stabile"  # dipendente a tempo indeterminato, pubblico impiego
    FIXED_TERM = "a_termine"  # contratto a termine o precario
    SELF = "autonomo"  # partita IVA, reddito variabile
    RETIRED = "pensionato"


WORK_MONTHS = {Work.STABLE: 0, Work.FIXED_TERM: 3, Work.SELF: 3, Work.RETIRED: 0}
WORK_LABELS = {
    Work.STABLE: "lavoro stabile",
    Work.FIXED_TERM: "contratto a termine o precario",
    Work.SELF: "lavoro autonomo, reddito variabile",
    Work.RETIRED: "pensione",
}


class EmergencyInput(BaseModel):
    model_config = ConfigDict(frozen=True)

    monthly_expenses_eur: float = Field(gt=0)
    work: Work = Work.STABLE
    single_income: bool = False  # un solo reddito in famiglia
    dependents: int = Field(0, ge=0, le=10)
    homeowner: bool = False  # casa di proprieta': manutenzioni impreviste
    car: bool = False
    liquid_eur: float = Field(0, ge=0)  # liquidita' gia' disponibile
    monthly_saving_eur: float = Field(0, ge=0)
    extra_months: int = Field(0, ge=-3, le=6)  # correzione personale


class EmergencyPlan(BaseModel):
    months: int
    reasons: list[str]
    target_eur: float
    liquid_eur: float
    gap_eur: float  # quanto manca (0 se coperto)
    investable_eur: float  # liquidita' oltre il fondo
    months_to_fill: float | None  # con il risparmio mensile indicato


def plan(x: EmergencyInput) -> EmergencyPlan:
    months = BASE_MONTHS
    reasons = [f"base: {BASE_MONTHS} mesi di spese"]
    w = WORK_MONTHS[x.work]
    if w:
        months += w
        reasons.append(f"+{w} mesi: {WORK_LABELS[x.work]}")
    if x.single_income:
        months += 1
        reasons.append("+1 mese: un solo reddito in famiglia")
    dep = min(x.dependents, 3)
    if dep:
        months += dep
        reasons.append(f"+{dep} mesi: persone a carico")
    if x.homeowner:
        months += 1
        reasons.append("+1 mese: casa di proprieta' (spese straordinarie)")
    if x.car and not x.homeowner:  # con la casa il mese in piu' copre gia' gli imprevisti
        months += 1
        reasons.append("+1 mese: auto (riparazioni impreviste)")
    if x.extra_months:
        months += x.extra_months
        reasons.append(f"{x.extra_months:+d} mesi: tua correzione")
    capped = max(1, min(MAX_MONTHS, months))
    if capped != months:
        reasons.append(f"limitato a {capped} mesi")
    target = capped * x.monthly_expenses_eur
    gap = max(0.0, target - x.liquid_eur)
    fill = None
    if gap > 0 and x.monthly_saving_eur > 0:
        fill = gap / x.monthly_saving_eur
    return EmergencyPlan(
        months=capped,
        reasons=reasons,
        target_eur=target,
        liquid_eur=x.liquid_eur,
        gap_eur=gap,
        investable_eur=max(0.0, x.liquid_eur - target),
        months_to_fill=fill,
    )
