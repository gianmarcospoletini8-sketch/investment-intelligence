"""Validatore delle risposte dell'AI (ADR 0004 e 0010).

Regole, applicate a ogni affermazione:
1. ogni identificativo citato deve esistere nel pacchetto di evidenze;
2. ogni numero scritto nel testo deve comparire, cifra per cifra, nel testo o nella
   descrizione di un'evidenza citata dalla stessa affermazione (niente numeri nuovi,
   arrotondati o ricalcolati);
3. un'affermazione con numeri deve citare almeno un'evidenza;
4. la natura dichiarata non puo' essere piu' forte delle evidenze: se cita un'ipotesi
   non e' un 'dato' ne' un 'calcolo'; se cita un calcolo non e' un 'dato';
5. la confidenza non puo' superare il massimo calcolato dalla piattaforma;
6. (ADR 0081) un numero scritto con il segno (es. "-5,0%" o "+5,0%") non puo' avere il
   segno opposto in tutte le evidenze citate che lo riportano con un segno.

Limite noto: il segno espresso a parole non e' verificato (un -5,0% scritto come "calo del
5,0%" e' corretto, ma anche "crescita del 5,0%" passerebbe). Un numero senza segno nelle
evidenze non blocca nulla: la regola 6 scatta solo su un segno esplicito contrario.
"""

from __future__ import annotations

import re

from pydantic import BaseModel, ConfigDict

from iip.ai.evidence import Category, EvidencePack
from iip.ai.schema import LEVELS, Affermazione

_DIGITS = re.compile(r"\d+(?:[.,]\d+)*")
# numero con segno esplicito, non preceduto da lettere o cifre (niente date "2026-12")
_SIGNED = re.compile(r"(?<![\w.,%)])([+\-\u2212])(\d+(?:[.,]\d+)*)")


def signed_numbers(text: str) -> set[tuple[str, str]]:
    """Coppie (segno, numero) scritte con un segno esplicito; il meno tipografico vale '-'."""
    return {("-" if sign == "\u2212" else sign, n) for sign, n in _SIGNED.findall(text)}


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
        evidence_signs: dict[str, set[str]] = {}
        for e in cited:
            for sign, n in signed_numbers(f"{e.text} {e.label}"):
                evidence_signs.setdefault(n, set()).add(sign)
        for sign, n in sorted(signed_numbers(a.testo)):
            if n in allowed and evidence_signs.get(n) and sign not in evidence_signs[n]:
                out.append(
                    Violation(
                        where=where,
                        rule="segno_non_corrispondente",
                        detail=f"'{sign}{n}' ha il segno opposto nelle evidenze {a.evidenze}",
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


def sections_of(output: BaseModel) -> tuple[list[str], list[str]]:
    """Campi da controllare di una risposta strutturata: elenchi di affermazioni e
    affermazioni singole, nell'ordine dello schema."""
    lists, singles = [], []
    for name in type(output).model_fields:
        value = getattr(output, name)
        if isinstance(value, Affermazione):
            singles.append(name)
        elif isinstance(value, list) and all(isinstance(x, Affermazione) for x in value):
            lists.append(name)
    return lists, singles


def validate(analysis: BaseModel, pack: EvidencePack) -> ValidationResult:
    """Controlla ogni affermazione di una risposta (AnalisiAI o i testi della Fase 5)."""
    violations: list[Violation] = []
    statements = 0
    numbers = 0
    lists, singles = sections_of(analysis)
    for section in lists:
        for i, a in enumerate(getattr(analysis, section)):
            v, n = check_statement(a, f"{section}[{i}]", pack)
            violations += v
            numbers += n
            statements += 1
    for name in singles:
        v, n = check_statement(getattr(analysis, name), name, pack)
        violations += v
        numbers += n
        statements += 1
    level = getattr(analysis, "confidenza", None)
    if level in LEVELS and LEVELS.index(level) > LEVELS.index(pack.confidence_ceiling):
        violations.append(
            Violation(
                where="confidenza",
                rule="confidenza_oltre_il_massimo",
                detail=f"'{level}' oltre il massimo '{pack.confidence_ceiling}'",
            )
        )
    return ValidationResult(
        violations=tuple(violations), statements_checked=statements, numbers_checked=numbers
    )


def strip_invalid[T: BaseModel](analysis: T, result: ValidationResult, pack: EvidencePack) -> T:
    """Toglie le affermazioni che violano le regole e riporta la confidenza al massimo
    consentito. Usato solo dopo l'ultimo tentativo concesso."""
    bad = {v.where for v in result.violations}
    lists, singles = sections_of(analysis)
    update: dict[str, object] = {
        s: [a for i, a in enumerate(getattr(analysis, s)) if f"{s}[{i}]" not in bad] for s in lists
    }
    level = getattr(analysis, "confidenza", None)
    if level in LEVELS and LEVELS.index(level) > LEVELS.index(pack.confidence_ceiling):
        update["confidenza"] = pack.confidence_ceiling
    for name in singles:
        if name in bad:
            update[name] = Affermazione(
                testo="Frase rimossa dal validatore perche' citava numeri non verificabili.",
                evidenze=[],
                natura="interpretazione",
            )
    return analysis.model_copy(update=update)
