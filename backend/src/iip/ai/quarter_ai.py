"""Bilancio del trimestre (ADR 0085): Claude rilegge il trimestre sui numeri gia' calcolati.

Riceve il bilancio gia' formattato (rendimento contro il benchmark, ordini, decisioni e
loro esiti, abitudini trovate). Non calcola: ogni numero che scrive deve comparire nei
dati (ADR 0081). Non giudica la persona e non da' consigli su titoli.
"""

from __future__ import annotations

import json
from typing import Any

from pydantic import BaseModel, Field

from iip.ai.llm import Request
from iip.ai.move_ai import check_numbers

PROMPT_VERSION = "B1"
MAX_TOKENS = 1200


class QuarterText(BaseModel):
    sintesi: str = Field(description="Al massimo tre frasi su come e' andato il trimestre.")
    ha_funzionato: str = Field(description="Una o due frasi, con i numeri ricevuti.")
    non_ha_funzionato: str = Field(description="Una o due frasi, con i numeri ricevuti.")
    regola: str = Field(
        description="Una regola di comportamento per il prossimo trimestre, legata ai dati "
        "(per esempio alle abitudini trovate); non un titolo da comprare."
    )


SYSTEM = """Sei l'analista di una piattaforma personale di ricerca sugli investimenti. \
Ricevi il bilancio di un trimestre del portafoglio simulato e del diario delle decisioni, \
gia' calcolato. Rileggilo in italiano semplice, con tono neutro.

Regole:
- Usa solo i numeri ricevuti, scritti esattamente come sono: niente somme, differenze o \
arrotondamenti.
- Con poche decisioni dillo: un trimestre e' un campione piccolo, puo' essere fortuna o \
sfortuna.
- Niente consigli su titoli da comprare o vendere, niente previsioni sui mercati."""


def _p(x: float | None) -> str | None:
    return None if x is None else f"{x * 100:+.1f}%".replace(".", ",")


def _e(x: float) -> str:
    return f"{x:.2f} euro".replace(".", ",")


def facts_for(label: str, r: dict[str, Any]) -> dict[str, Any]:
    def case(o: dict[str, Any]) -> str:
        what = f"{o['titolo']} ({o['azione']} il {o['giorno']})"
        return f"{what}: rispetto al benchmark {_p(o['eccesso'])}"

    return {
        "trimestre": label,
        "portafoglio": _p(r["portafoglio"]),
        "benchmark": _p(r["benchmark"]),
        "differenza": _p(r["differenza"]),
        "ordini_eseguiti": r["ordini_eseguiti"],
        "acquisti": r["acquisti"],
        "vendite": r["vendite"],
        "realizzato": _e(r["realizzato_eur"]),
        "costi": _e(r["costi_eur"]),
        "decisioni": r["decisioni"],
        "decisioni_per_azione": r["decisioni_per_azione"],
        "revisioni": r["revisioni"],
        "attese_annullate": r["attese_annullate"],
        "migliori": [case(o) for o in r["migliori"]],
        "peggiori": [case(o) for o in r["peggiori"]],
        "nella_direzione_giusta": f"{r['decisioni_nella_direzione_giusta']} su "
        f"{r['decisioni_valutate']}",
        "abitudini_trovate_in_tutto_il_diario": r["abitudini"],
    }


def quarter_request(model: str, effort: str, facts: dict[str, Any]) -> Request:
    return Request(
        model=model,
        effort=effort,
        max_tokens=MAX_TOKENS,
        system=SYSTEM,
        messages=[{"role": "user", "content": json.dumps(facts, ensure_ascii=False)}],
        schema=QuarterText,
        thinking={"type": "disabled"},
    )


def parse(raw: dict[str, Any], facts: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    out = QuarterText.model_validate(raw)
    texts = [out.sintesi, out.ha_funzionato, out.non_ha_funzionato, out.regola]
    return out.model_dump(), [n for t in texts for n in check_numbers(t, facts)]
