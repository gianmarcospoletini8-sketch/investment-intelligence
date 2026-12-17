"""Nuovi rischi nel 10-K (ADR 0072): Claude riassume i paragrafi che Python ha trovato nuovi.

Claude non confronta i documenti e non giudica il titolo: legge solo i paragrafi nuovi della
sezione Item 1A e li raggruppa in pochi rischi, in italiano.
"""

from __future__ import annotations

import json
import re
from typing import Any

from pydantic import BaseModel, Field

from iip.ai.llm import Request

PROMPT_VERSION = "R1"
MAX_TOKENS = 1500
MAX_PARAGRAPHS = 15
MAX_CHARS = 700
_DIGITS = re.compile(r"\d+(?:[.,]\d+)*")


class NewRisk(BaseModel):
    titolo: str = Field(description="Il rischio in al massimo 8 parole.")
    spiegazione: str = Field(description="Una o due frasi: cosa dice il documento.")
    paragrafi: list[int] = Field(description="Numeri dei paragrafi da cui viene il rischio.")


class RiskSummary(BaseModel):
    sintesi: str = Field(description="Una frase: che cosa cambia nei rischi dichiarati.")
    nuovi: list[NewRisk] = Field(description="Al massimo 5 rischi, dal piu' rilevante.")


SYSTEM = """Sei l'analista di una piattaforma personale di ricerca sugli investimenti. \
Ricevi i paragrafi della sezione "Risk Factors" di un 10-K che non c'erano nel 10-K \
dell'anno prima (li ha trovati un confronto automatico). Raggruppali in al massimo cinque \
rischi nuovi o cambiati, dal piu' rilevante per un azionista.

Regole:
- Usa solo il testo dei paragrafi: non aggiungere fatti, numeri o notizie che non ci sono.
- Se un paragrafo e' solo riformulato o generico (es. clausole legali standard), ignoralo.
- Se nessun paragrafo contiene un rischio davvero nuovo, restituisci "nuovi" vuoto e dillo \
nella sintesi.
- Indica i numeri dei paragrafi da cui viene ogni rischio.
- Scrivi in italiano semplice. Non dare consigli di acquisto o vendita."""


def risks_request(model: str, symbol: str, paragraphs: list[str]) -> Request:
    shown = [p[:MAX_CHARS] for p in paragraphs[:MAX_PARAGRAPHS]]
    body = json.dumps(
        {"societa": symbol, "paragrafi_nuovi": {str(i): p for i, p in enumerate(shown, 1)}},
        ensure_ascii=False,
    )
    return Request(
        model=model,
        effort="low",
        max_tokens=MAX_TOKENS,
        system=SYSTEM,
        messages=[{"role": "user", "content": body}],
        schema=RiskSummary,
        thinking={"type": "disabled"},
    )


def check_numbers(
    summary: RiskSummary, paragraphs: list[str]
) -> tuple[RiskSummary, dict[str, Any]]:
    """Verifica dei numeri (ADR 0081): ogni numero di un rischio deve comparire nei paragrafi
    che cita, ogni numero della sintesi in almeno un paragrafo. I rischi che non tornano
    vengono tolti; la sintesi sbagliata viene sostituita."""
    shown = [p[:MAX_CHARS] for p in paragraphs[:MAX_PARAGRAPHS]]
    tokens = [set(_DIGITS.findall(p)) for p in shown]
    every = set().union(*tokens) if tokens else set()
    removed: list[dict[str, str]] = []
    checked = 0
    kept = []
    for i, r in enumerate(summary.nuovi):
        nums = _DIGITS.findall(f"{r.titolo} {r.spiegazione}")
        checked += 1
        allowed: set[str] = set()
        for k in r.paragrafi:
            if 1 <= k <= len(tokens):
                allowed |= tokens[k - 1]
        missing = [n for n in nums if n not in allowed]
        if missing:
            detail = f"{missing} non compaiono nei paragrafi {r.paragrafi}"
            removed.append(
                {"where": f"nuovi[{i}]", "rule": "numero_non_corrispondente", "detail": detail}
            )
        else:
            kept.append(r)
    sintesi = summary.sintesi
    checked += 1
    missing = [n for n in _DIGITS.findall(sintesi) if n not in every]
    if missing:
        removed.append({"where": "sintesi", "rule": "numero_non_corrispondente",
                        "detail": f"{missing} non compaiono nei paragrafi"})  # fmt: skip
        sintesi = "Sintesi rimossa dal controllo perche' citava numeri non presenti nel 10-K."
    clean = RiskSummary(sintesi=sintesi, nuovi=kept)
    return clean, {"first": {"statements_checked": checked, "violations": removed}}
