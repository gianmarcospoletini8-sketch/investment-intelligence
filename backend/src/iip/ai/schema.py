"""Forma obbligatoria della risposta di Claude (output strutturato, validato due volte:
dallo schema JSON lato API e dal validatore dei numeri lato piattaforma)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

Natura = Literal["dato", "calcolo", "ipotesi", "interpretazione"]
Livello = Literal["bassa", "media", "alta"]
LEVELS: tuple[Livello, ...] = ("bassa", "media", "alta")


class Affermazione(BaseModel):
    testo: str = Field(description="Una o due frasi in italiano.")
    evidenze: list[str] = Field(
        description="Identificativi delle evidenze su cui si basa; obbligatori se ci sono numeri."
    )
    natura: Natura = Field(
        description=(
            "dato: riporta un dato ufficiale o osservato; calcolo: riporta un risultato della "
            "piattaforma; ipotesi: riporta un'ipotesi; interpretazione: giudizio dell'analista."
        )
    )


class AnalisiAI(BaseModel):
    sintesi: list[Affermazione] = Field(description="Da 2 a 4 affermazioni.")
    punti_di_forza: list[Affermazione]
    punti_deboli: list[Affermazione]
    scenari: list[Affermazione] = Field(description="Commento agli scenari Bear, Base e Bull.")
    rischi: list[Affermazione]
    da_monitorare: list[Affermazione]
    limiti_dei_dati: list[Affermazione]
    confidenza: Livello
    motivazione_confidenza: Affermazione


SECTIONS: tuple[str, ...] = (
    "sintesi",
    "punti_di_forza",
    "punti_deboli",
    "scenari",
    "rischi",
    "da_monitorare",
    "limiti_dei_dati",
)
