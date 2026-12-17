"""Campanelli d'allarme nei depositi SEC (ADR 0067).

Funzioni pure sui comunicati ufficiali gia' salvati (8-K, 6-K e avvisi di ritardo NT):
nessuna stima, ogni campanello rimanda al deposito che lo ha fatto suonare.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from enum import StrEnum

MODEL_VERSION = "1.0"
RECENT_YEARS = 3  # oltre, un campanello grave fa solo "attenzione"
SAME_EVENT_DAYS = 30  # una rettifica (/A) dello stesso evento non conta due volte


class Severity(StrEnum):
    GRAVE = "grave"
    ATTENZIONE = "attenzione"


@dataclass(frozen=True)
class Rule:
    code: str  # 'NT 10-K' oppure l'item dell'8-K '4.02'
    severity: Severity
    label: str
    why: str


RULES: dict[str, Rule] = {
    r.code: r
    for r in (
        Rule("NT 10-K", Severity.GRAVE, "bilancio annuale depositato in ritardo",
             "chi non chiude i conti in tempo ha spesso problemi contabili o di revisione"),
        Rule("NT 20-F", Severity.GRAVE, "bilancio annuale depositato in ritardo",
             "chi non chiude i conti in tempo ha spesso problemi contabili o di revisione"),
        Rule("NT 10-Q", Severity.ATTENZIONE, "trimestrale depositata in ritardo",
             "ritardo sui conti del trimestre"),
        Rule("4.02", Severity.GRAVE, "bilanci precedenti non piu' affidabili",
             "la societa' dichiara che i conti gia' pubblicati vanno rifatti"),
        Rule("4.01", Severity.ATTENZIONE, "cambio del revisore",
             "spesso normale, preoccupa se vicino ad altri campanelli o a un disaccordo"),
        Rule("3.01", Severity.GRAVE, "avviso di delisting o regole di quotazione violate",
             "la borsa contesta il rispetto delle regole di quotazione"),
        Rule("1.03", Severity.GRAVE, "fallimento o amministrazione controllata",
             "procedura concorsuale"),
        Rule("2.04", Severity.GRAVE, "eventi che accelerano un debito",
             "i creditori possono chiedere subito il rimborso"),
        Rule("2.06", Severity.ATTENZIONE, "svalutazione rilevante",
             "attivi che valgono meno di quanto scritto a bilancio"),
        Rule("1.05", Severity.ATTENZIONE, "incidente di sicurezza informatica",
             "attacco informatico con effetti rilevanti"),
    )
}  # fmt: skip


@dataclass(frozen=True)
class Filing:
    day: date
    categories: tuple[str, ...]  # come salvate: '8-K:4.02', 'NT 10-K'
    url: str = ""
    ref: str = ""


@dataclass(frozen=True)
class Flag:
    day: date
    code: str
    severity: Severity
    label: str
    why: str
    url: str
    ref: str


def codes_of(categories: tuple[str, ...]) -> list[str]:
    """Codici delle regole toccati da un deposito ('8-K:4.02' -> '4.02', 'NT 10-K')."""
    out = []
    for c in categories:
        form, _, item = c.partition(":")
        base = form.split("/")[0].strip()
        if base.startswith("NT "):
            code = base
        elif base == "8-K" and item:
            code = item
        else:
            continue
        if code in RULES and code not in out:
            out.append(code)
    return out


def flags(filings: list[Filing]) -> list[Flag]:
    """Campanelli dal piu' recente; lo stesso codice entro 30 giorni conta una volta."""
    out: list[Flag] = []
    last: dict[str, date] = {}
    for f in sorted(filings, key=lambda x: x.day):
        for code in codes_of(f.categories):
            prev = last.get(code)
            if prev is not None and (f.day - prev).days <= SAME_EVENT_DAYS:
                continue
            last[code] = f.day
            r = RULES[code]
            out.append(Flag(f.day, code, r.severity, r.label, r.why, f.url, f.ref))
    return sorted(out, key=lambda x: x.day, reverse=True)


def level(found: list[Flag], today: date, recent_years: int = RECENT_YEARS) -> str:
    """'rosso' con un campanello grave recente; 'giallo' con uno di attenzione recente o
    uno grave piu' vecchio; altrimenti 'verde'."""
    limit = today - timedelta(days=round(365.25 * recent_years))
    recent = [f for f in found if f.day >= limit]
    if any(f.severity is Severity.GRAVE for f in recent):
        return "rosso"
    if recent or any(f.severity is Severity.GRAVE for f in found):
        return "giallo"
    return "verde"
