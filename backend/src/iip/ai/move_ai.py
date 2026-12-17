"""Perche' si e' mosso (ADR 0082): Claude Haiku scrive due righe sui numeri gia' calcolati.

Riceve la scomposizione del movimento (mercato, settore, titolo) gia' formattata e i titoli
delle notizie del periodo. Non calcola nulla: ogni numero che scrive deve comparire uguale
nei dati ricevuti, altrimenti il testo non viene mostrato.
"""

from __future__ import annotations

import json
import re
from typing import Any

from pydantic import BaseModel, Field

from iip.ai.llm import Request

PROMPT_VERSION = "M1"
MAX_TOKENS = 600
_DIGITS = re.compile(r"\d+(?:[.,]\d+)*")


class MoveText(BaseModel):
    spiegazione: str = Field(
        description="Al massimo due frasi in italiano: quanto del movimento viene da mercato, "
        "settore e titolo, e se una notizia del periodo lo spiega."
    )


SYSTEM = """Sei l'analista di una piattaforma personale di ricerca sugli investimenti. \
Ricevi la scomposizione del movimento di un titolo, gia' calcolata, e i titoli delle \
notizie dello stesso periodo. Scrivi al massimo due frasi semplici in italiano.

Regole:
- Usa solo i numeri ricevuti, scritti esattamente come sono: niente somme, differenze o \
arrotondamenti.
- Se il campo "insolito" e' falso, di' che la parte propria del titolo e' nella norma.
- Collega una notizia al movimento solo se il titolo della notizia lo dice chiaramente; \
altrimenti non citarle.
- Niente consigli di acquisto o vendita, niente previsioni."""


def facts_for(instrument: str, period: dict[str, Any], headlines: list[str]) -> dict[str, Any]:
    def p(x: float | None) -> str | None:
        return None if x is None else f"{x * 100:+.1f}%".replace(".", ",")

    return {
        "titolo": instrument,
        "periodo": f"ultimi {period['giorni']} giorni di borsa, dal {period['dal']}",
        "movimento": p(period["movimento"]),
        "parte_mercato": p(period["mercato"]),
        "parte_settore": p(period["settore"]),
        "parte_del_titolo": p(period["titolo"]),
        "insolito": period["insolito"],
        "notizie": headlines[:8],
    }


def move_request(model: str, facts: dict[str, Any]) -> Request:
    return Request(
        model=model,
        effort="low",
        max_tokens=MAX_TOKENS,
        system=SYSTEM,
        messages=[{"role": "user", "content": json.dumps(facts, ensure_ascii=False)}],
        schema=MoveText,
        thinking={"type": "disabled"},
    )


def check_numbers(text: str, facts: dict[str, Any]) -> list[str]:
    """Numeri del testo che non compaiono nei dati ricevuti (ADR 0081)."""
    allowed = set(_DIGITS.findall(json.dumps(facts, ensure_ascii=False)))
    return [n for n in _DIGITS.findall(text) if n not in allowed]
