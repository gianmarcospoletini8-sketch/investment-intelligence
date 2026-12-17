"""Confronto ragionato (ADR 0084): Claude confronta due titoli sugli stessi numeri.

Riceve solo la tabella gia' costruita da Python (stesse voci delle due schede, testo gia'
formattato, e per le voci con una direzione chiara quale dei due e' avanti). Non calcola:
ogni numero che scrive deve comparire nei dati (ADR 0081).
"""

from __future__ import annotations

import json
from typing import Any, Literal

from pydantic import BaseModel, Field

from iip.ai.llm import Request
from iip.ai.move_ai import check_numbers

PROMPT_VERSION = "C1"
MAX_TOKENS = 1500


class Point(BaseModel):
    tema: str = Field(description="Qualita', prezzo, rischio, crescita o debito; poche parole.")
    a_favore: Literal["A", "B", "pari"]
    perche: str = Field(description="Una frase con i numeri delle due schede.")


class CompareText(BaseModel):
    sintesi: str = Field(description="Al massimo tre frasi: in cosa sono diversi i due titoli.")
    punti: list[Point] = Field(max_length=5)
    da_controllare: str = Field(
        description="Una frase: il dato piu' incerto o mancante prima di decidere."
    )


SYSTEM = """Sei l'analista di una piattaforma personale di ricerca sugli investimenti. \
Ricevi le schede di due titoli, A e B, messe a confronto voce per voce: valori gia' \
calcolati e, dove c'e' una direzione chiara, quale dei due e' avanti. Spiega in italiano \
semplice in cosa differiscono.

Regole:
- Usa solo i numeri ricevuti, scritti esattamente come sono: niente somme, differenze, \
rapporti o arrotondamenti.
- Il campo "meglio" e' gia' deciso da Python: non contraddirlo.
- Valori Bear/Base/Bull e prezzo di ingresso dipendono dalle ipotesi: dillo se li usi.
- Non dire quale comprare, niente previsioni: descrivi i compromessi (per esempio piu' \
qualita' ma prezzo meno conveniente)."""


def facts_for(a: str, b: str, cmp: dict[str, Any]) -> dict[str, Any]:
    return {
        "A": a,
        "B": b,
        "voci": [
            {"voce": r["voce"], "A": r["a"], "B": r["b"], "meglio": r["meglio"]}
            for r in cmp["righe"]
        ],
        "vantaggi": cmp["vantaggi"],
    }


def compare_request(model: str, effort: str, facts: dict[str, Any]) -> Request:
    return Request(
        model=model,
        effort=effort,
        max_tokens=MAX_TOKENS,
        system=SYSTEM,
        messages=[{"role": "user", "content": json.dumps(facts, ensure_ascii=False)}],
        schema=CompareText,
        thinking={"type": "disabled"},
    )


def parse(raw: dict[str, Any], facts: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    out = CompareText.model_validate(raw)
    texts = [out.sintesi, out.da_controllare] + [p.perche for p in out.punti]
    wrong = [n for t in texts for n in check_numbers(t, facts)]
    return out.model_dump(), wrong
