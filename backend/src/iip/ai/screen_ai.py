"""Domanda in italiano -> screen (ADR 0128).

Claude riceve la domanda e l'elenco dei campi dello screener (nome, tipo, descrizione) e
restituisce solo i filtri in forma strutturata. Non vede dati di mercato e non calcola nulla:
lo screen lo esegue Python, e la traduzione e' mostrata all'utente prima di usarla. I campi
sono un elenco chiuso: un campo inventato non passa lo schema.
"""

from __future__ import annotations

import json
import re
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, Field

from iip.ai.llm import Request
from iip.engines.screener.spec import FIELDS, SCORES, UNITS, ScreenSpec

PROMPT_VERSION = "Q1"
MAX_TOKENS = 1200
MAX_QUESTION = 500

FieldName = StrEnum("FieldName", {n: n for n in FIELDS})  # type: ignore[misc]


class AiFilter(BaseModel):
    campo: FieldName
    op: Literal["<", "<=", ">", ">=", "tra"]
    valore: float
    valore_massimo: float | None = Field(None, description="Solo con op 'tra'.")
    unita: str = Field(description="Una delle unita' ammesse per il tipo del campo, o ''.")


class AiScreen(BaseModel):
    nome: str = Field(description="Breve, solo lettere, cifre e spazi.", max_length=60)
    filtri: list[AiFilter] = Field(max_length=10)
    pesi: dict[str, float] = Field(
        default_factory=dict,
        description=f"Facoltativo: pesi per ordinare tra {list(SCORES)}; vuoto = predefiniti.",
    )
    spiegazione: str = Field(description="Una o due frasi: come hai tradotto la domanda.")
    non_tradotto: str = Field(
        description="Cosa della domanda non si puo' esprimere con questi campi; '' se nulla."
    )


def catalog() -> list[dict[str, Any]]:
    return [
        {
            "campo": f.name,
            "tipo": f.kind.value,
            "unita": [u for u in UNITS[f.kind] if u] or [""],
            "descrizione": f.description,
        }
        for f in FIELDS.values()
    ]


SYSTEM = """Traduci una domanda in italiano in uno screen di titoli azionari. Ricevi la \
domanda e l'elenco chiuso dei campi disponibili, ciascuno con tipo, unita' ammesse e \
descrizione.

Regole:
- Usa solo i campi dell'elenco. Se un concetto non ha un campo, non inventarlo: scrivilo in \
"non_tradotto".
- Campi percentuali: valore in "%" (per esempio ROIC sopra il 15% = op ">", valore 15, \
unita' "%"). Campi in euro: "mln EUR" o "mld EUR". Multipli: unita' "x". Punteggi e indici: \
unita' "".
- Se la domanda e' vaga ("poco indebitate", "economiche") scegli una soglia ragionevole e \
dichiarala nella spiegazione.
- Nessun consiglio di investimento: traduci soltanto."""


def request(model: str, effort: str, question: str) -> Request:
    payload = {"domanda": question, "campi": catalog()}
    return Request(
        model=model,
        effort=effort,
        max_tokens=MAX_TOKENS,
        system=SYSTEM,
        messages=[{"role": "user", "content": json.dumps(payload, ensure_ascii=False)}],
        schema=AiScreen,
        thinking={"type": "disabled"},
    )


def to_spec(out: AiScreen) -> ScreenSpec:
    """Specifica dello screener dalla risposta: passa dalle stesse regole del file JSON
    (unita' obbligatorie, campi esistenti). Solleva ValueError se non e' valida."""
    filters = []
    for f in out.filtri:
        value: Any = f.valore
        if f.op == "tra":
            if f.valore_massimo is None:
                raise ValueError(f"{f.campo.value}: 'tra' senza massimo")
            value = [f.valore, f.valore_massimo]
        filters.append(
            {"campo": f.campo.value, "op": f.op, "valore": value, "unita": f.unita or None}
        )
    name = re.sub(r"[^\w .\-]", "", out.nome).strip() or "domanda"
    raw: dict[str, Any] = {"nome": name[:80], "filtri": filters}
    if out.pesi:
        raw["pesi"] = out.pesi
    try:
        return ScreenSpec.model_validate(raw)
    except Exception as exc:  # pydantic ValidationError
        raise ValueError(f"traduzione non valida: {exc}") from exc


def parse(raw: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    out = AiScreen.model_validate(raw)
    spec = to_spec(out)
    return {
        "specifica": spec.model_dump(mode="json", by_alias=True, exclude_none=True),
        "filtri_leggibili": [f.describe() for f in spec.filtri],
        "spiegazione": out.spiegazione,
        "non_tradotto": out.non_tradotto,
    }, []
