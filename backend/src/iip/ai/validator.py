"""Validatore delle risposte dell'AI (ADR 0004 e 0010).

Regole, applicate a ogni affermazione:
1. ogni identificativo citato deve esistere nel pacchetto di evidenze;
2. ogni numero scritto nel testo deve comparire, cifra per cifra, nel testo o nella
   descrizione di un'evidenza citata dalla stessa affermazione (niente numeri nuovi,
   arrotondati o ricalcolati);
3. un'affermazione con numeri deve citare almeno un'evidenza;
4. la natura dichiarata non puo' essere piu' forte delle evidenze: se cita un'ipotesi
   non e' un 'dato' ne' un 'calcolo'; se cita un calcolo non e' un 'dato';
5. la confidenza non puo' superare il massimo calcolato dalla piattaforma.

Limite noto e documentato: il segno non e' verificato (un -5,0% scritto come "calo del
5,0%" e' corretto, ma anche un errore di segno passerebbe la regola 2).
"""

from __future__ import annotations

import re

from pydantic import BaseModel, ConfigDict

from iip.ai.evidence import Category, EvidencePack
from iip.ai.schema import LEVELS, SECTIONS, Affermazione, AnalisiAI

_DIGITS = re.compile(r"\d+(?:[.,]\d+)*")


class Violation(BaseModel):
    model_config = ConfigDict(frozen=True)

    where: str  # es. 'rischi[2]'
    rule: str
    detail: str


class ValidationResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    violations: tuple[Violation, ...]
    statements_checked: int
    numbers_checked: int

    @property
    def ok(self) -> bool:
        return not self.violations


def _numbers(text: str) -> list[str]:
    return list(_DIGITS.findall(text))


def check_statement(a: Affermazione, where: str, pack: EvidencePack) -> tuple[list[Violation], int]:
    out: list[Violation] = []
    index = pack.by_id()
    cited = [index[i] for i in a.evidenze if i in index]
    for unknown in [i for i in a.evidenze if i not in index]:
        out.append(Violation(where=where, rule="evidenza_sconosciuta", detail=unknown))
    numbers = _numbers(a.testo)
    if numbers and not a.evidenze:
        out.append(
            Violation(
                where=where,
                rule="numero_senza_fonte",
                detail=f"numeri {numbers} senza evidenze citate",
            )
        )
    elif numbers:
        allowed: set[str] = set()
        for e in cited:
            allowed |= e.number_tokens()
        for n in numbers:
            if n not in allowed:
                out.append(
                    Violation(
                        where=where,
                        rule="numero_non_corrispondente",
                        detail=f"'{n}' non compare nelle evidenze citate {a.evidenze}",
                    )
                )
    cats = {e.category for e in cited}
    if a.natura in ("dato", "calcolo") and Category.IPOTESI in cats:
        out.append(
            Violation(
                where=where,
                rule="natura_incoerente",
                detail=f"presentata come '{a.natura}' ma cita ipotesi",
            )
        )
    elif a.natura == "dato" and Category.CALCOLO in cats:
        out.append(
            Violation(
                where=where,
                rule="natura_incoerente",
                detail="presentata come 'dato' ma cita calcoli",
            )
        )
    return out, len(numbers)


def validate(analysis: AnalisiAI, pack: EvidencePack) -> ValidationResult:
    violations: list[Violation] = []
    statements = 0
    numbers = 0
    for section in SECTIONS:
        for i, a in enumerate(getattr(analysis, section)):
            v, n = check_statement(a, f"{section}[{i}]", pack)
            violations += v
            numbers += n
            statements += 1
    v, n = check_statement(analysis.motivazione_confidenza, "motivazione_confidenza", pack)
    violations += v
    numbers += n
    statements += 1
    if LEVELS.index(analysis.confidenza) > LEVELS.index(pack.confidence_ceiling):
        violations.append(
            Violation(
                where="confidenza",
                rule="confidenza_oltre_il_massimo",
                detail=f"'{analysis.confidenza}' oltre il massimo '{pack.confidence_ceiling}'",
            )
        )
    return ValidationResult(
        violations=tuple(violations), statements_checked=statements, numbers_checked=numbers
    )


def strip_invalid(analysis: AnalisiAI, result: ValidationResult, pack: EvidencePack) -> AnalisiAI:
    """Toglie le affermazioni che violano le regole e riporta la confidenza al massimo
    consentito. Usato solo dopo che anche il secondo tentativo non e' stato valido."""
    bad = {v.where for v in result.violations}
    update: dict[str, object] = {
        s: [a for i, a in enumerate(getattr(analysis, s)) if f"{s}[{i}]" not in bad]
        for s in SECTIONS
    }
    if LEVELS.index(analysis.confidenza) > LEVELS.index(pack.confidence_ceiling):
        update["confidenza"] = pack.confidence_ceiling
    if "motivazione_confidenza" in bad:
        update["motivazione_confidenza"] = Affermazione(
            testo="Motivazione rimossa dal validatore perche' citava numeri non verificabili.",
            evidenze=[],
            natura="interpretazione",
        )
    return analysis.model_copy(update=update)
