"""Nuovi rischi nel 10-K (ADR 0072): Claude riassume i paragrafi che Python ha trovato nuovi.

Claude non confronta i documenti e non giudica il titolo: legge solo i paragrafi nuovi della
sezione Item 1A e li raggruppa in pochi rischi, in italiano.
"""

from __future__ import annotations

import json

from pydantic import BaseModel, Field

from iip.ai.llm import Request

PROMPT_VERSION = "R1"
MAX_TOKENS = 1500
MAX_PARAGRAPHS = 15
MAX_CHARS = 700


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
