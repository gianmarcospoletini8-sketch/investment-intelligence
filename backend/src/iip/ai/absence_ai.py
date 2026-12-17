"""Cosa mi sono perso (ADR 0083): Claude Haiku riassume in poche frasi i numeri gia' calcolati.

Riceve il riassunto dell'assenza gia' formattato (movimenti, giudizi cambiati, avvisi). Non
calcola nulla: ogni numero che scrive deve comparire uguale nei dati ricevuti, altrimenti il
testo non viene mostrato (stessa verifica di ADR 0081).
"""

from __future__ import annotations

import json
from typing import Any

from pydantic import BaseModel, Field

from iip.ai.llm import Request
from iip.ai.move_ai import check_numbers as check_numbers

PROMPT_VERSION = "A1"
MAX_TOKENS = 700


class AbsenceText(BaseModel):
    riassunto: str = Field(
        description="Al massimo quattro frasi in italiano: prima le posizioni, poi i giudizi "
        "cambiati, poi il resto. Se non e' cambiato niente di importante, dillo in una frase."
    )


SYSTEM = """Sei l'analista di una piattaforma personale di ricerca sugli investimenti. \
L'utente e' stato via per qualche giorno. Ricevi cosa e' cambiato, gia' calcolato. Scrivi al \
massimo quattro frasi semplici in italiano.

Regole:
- Usa solo i numeri ricevuti, scritti esattamente come sono: niente somme, differenze o \
arrotondamenti.
- Prima le posizioni del portafoglio simulato, poi i giudizi delle schede cambiati, poi \
movimenti e avvisi. Se "niente_di_nuovo" e' vero, dillo in una frase.
- Niente consigli di acquisto o vendita, niente previsioni."""


def _p(x: float | None) -> str | None:
    return None if x is None else f"{x * 100:+.1f}%".replace(".", ",")


def facts_for(summary: dict[str, Any]) -> dict[str, Any]:
    return {
        "giorni_di_assenza": summary["giorni"],
        "mercato": {m["indice"]: _p(m["movimento"]) for m in summary["mercato"]},
        "posizioni": {p["titolo"]: _p(p["movimento"]) for p in summary["posizioni"]},
        "giudizi_cambiati": [
            f"{c['titolo']}: da '{c['prima']}' a '{c['ora']}'"
            for c in summary["giudizi_cambiati"][:8]
        ],
        "nuove_schede": summary["nuove_schede"][:8],
        "movimenti_maggiori": {
            m["titolo"]: _p(m["movimento"]) for m in summary["movimenti_maggiori"]
        },
        "avvisi_per_tipo": summary["avvisi_per_tipo"],
        "niente_di_nuovo": summary["niente_di_nuovo"],
    }


def absence_request(model: str, facts: dict[str, Any]) -> Request:
    return Request(
        model=model,
        effort="low",
        max_tokens=MAX_TOKENS,
        system=SYSTEM,
        messages=[{"role": "user", "content": json.dumps(facts, ensure_ascii=False)}],
        schema=AbsenceText,
        thinking={"type": "disabled"},
    )
