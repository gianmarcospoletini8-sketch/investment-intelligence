"""Scenario a parole (ADR 0063): Claude traduce una frase in shock numerici.

Claude non calcola l'impatto: restituisce solo gli shock sulle quattro variabili che la
piattaforma sa misurare (mercato, tassi a 10 anni, petrolio, dollaro) e le ipotesi fatte.
Python taglia i valori fuori dai limiti e calcola l'impatto con le sensibilita' stimate.
"""

from __future__ import annotations

import json

from pydantic import BaseModel, Field

from iip.ai.llm import Request

PROMPT_VERSION = "S1"
MAX_TOKENS = 3000
MAX_TEXT = 600


class ScenarioShock(BaseModel):
    titolo: str = Field(description="Nome breve dello scenario, al massimo 8 parole.")
    mercato_pct: float | None = Field(
        description="Variazione delle borse mondiali in euro, in percentuale (es. -15). "
        "null se lo scenario non la implica."
    )
    tassi_pb: float | None = Field(
        description="Variazione dei tassi a 10 anni in punti base (es. 100 = +1 punto). "
        "null se non la implica."
    )
    petrolio_pct: float | None = Field(
        description="Variazione del prezzo del Brent in percentuale. null se non la implica."
    )
    dollaro_pct: float | None = Field(
        description="Variazione del dollaro contro l'euro in percentuale (positivo = dollaro "
        "piu' forte). null se non la implica."
    )
    ipotesi: list[str] = Field(
        description="Al massimo quattro frasi brevi: come hai tradotto lo scenario in numeri."
    )
    non_traducibile: list[str] = Field(
        description="Parti dello scenario che non si possono esprimere con queste quattro "
        "variabili (es. un settore preciso, una singola azienda). Lista vuota se nessuna."
    )


SYSTEM = """Sei l'analista di una piattaforma personale di ricerca sugli investimenti. \
L'utente descrive a parole uno scenario di mercato. Il tuo unico compito e' tradurlo in \
shock su quattro variabili, che la piattaforma usa con le sensibilita' storiche dei titoli:
- mercato_pct: variazione delle borse mondiali in euro, in percentuale;
- tassi_pb: variazione dei tassi a 10 anni, in punti base;
- petrolio_pct: variazione del prezzo del Brent, in percentuale;
- dollaro_pct: variazione del dollaro contro l'euro, in percentuale.

Regole:
- Valori plausibili e coerenti tra loro per lo scenario descritto, come farebbe un \
analista prudente; se lo scenario da' un numero (es. "petrolio a 150 dollari") usalo, \
convertendolo in variazione solo se l'utente da' anche il livello di partenza, altrimenti \
scrivi nelle ipotesi il livello di partenza che hai supposto.
- Metti null per le variabili che lo scenario non tocca: non inventare effetti.
- Non calcolare l'impatto sul portafoglio e non parlare di titoli: lo fa la piattaforma.
- Nelle "ipotesi" spiega in frasi brevi come sei arrivato ai numeri.
- In "non_traducibile" elenca le parti che queste variabili non colgono.
- Scrivi in italiano semplice. Non dare consigli di acquisto o vendita."""


def scenario_request(model: str, effort: str, text: str) -> Request:
    body = json.dumps({"scenario": text[:MAX_TEXT]}, ensure_ascii=False)
    return Request(
        model=model,
        effort=effort,
        max_tokens=MAX_TOKENS,
        system=SYSTEM,
        messages=[{"role": "user", "content": body}],
        schema=ScenarioShock,
    )
