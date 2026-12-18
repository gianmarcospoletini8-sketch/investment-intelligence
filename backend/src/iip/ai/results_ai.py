"""Riassunto trimestrale (ADR 0129): Claude rilegge l'ultimo trimestre di una societa' sui
numeri dei depositi gia' confrontati da Python con l'anno prima.

Non calcola: ogni numero che scrive deve comparire nei dati (ADR 0081). Niente previsioni
ne' consigli; senza stime degli analisti non puo' dire se i risultati hanno battuto le attese.
"""

from __future__ import annotations

import json
from typing import Any

from pydantic import BaseModel, Field

from iip.ai.llm import Request
from iip.ai.move_ai import check_numbers

PROMPT_VERSION = "T1"
MAX_TOKENS = 900


class ResultsText(BaseModel):
    sintesi: str = Field(
        description="Due o tre frasi: com'e' andato il trimestre rispetto a un anno prima."
    )
    positivi: list[str] = Field(max_length=3, description="Frasi brevi con i numeri.")
    negativi: list[str] = Field(max_length=3, description="Frasi brevi con i numeri.")


SYSTEM = """Sei l'analista di una piattaforma personale di ricerca sugli investimenti. \
Ricevi l'ultimo trimestre di una societa', voce per voce, accanto allo stesso trimestre \
dell'anno prima, con le variazioni gia' calcolate. Riassumi in italiano semplice.

Regole:
- Usa solo i numeri ricevuti, scritti esattamente come sono: niente somme, differenze, \
rapporti o arrotondamenti.
- Non ci sono stime degli analisti: non dire se i risultati hanno battuto o deluso le attese.
- Niente previsioni e niente consigli di acquisto o vendita."""


def request(model: str, facts: dict[str, Any]) -> Request:
    return Request(
        model=model,
        effort="low",
        max_tokens=MAX_TOKENS,
        system=SYSTEM,
        messages=[{"role": "user", "content": json.dumps(facts, ensure_ascii=False)}],
        schema=ResultsText,
        thinking={"type": "disabled"},
    )


def parse(raw: dict[str, Any], facts: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    out = ResultsText.model_validate(raw)
    texts = [out.sintesi, *out.positivi, *out.negativi]
    return out.model_dump(), [n for t in texts for n in check_numbers(t, facts)]
