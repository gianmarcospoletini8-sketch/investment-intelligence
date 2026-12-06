"""Ogni numero che entra in una valutazione e' un Input etichettato.

Natura (ADR 0004): 'official' o 'observed' se viene da una fonte (con riferimento),
'derived' se calcolato dalla piattaforma, 'assumption' se e' un'ipotesi. Un'ipotesi
non diventa mai un dato: nei risultati resta etichettata come tale.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, model_validator

from iip.core.provenance import Nature


class Input(BaseModel):
    model_config = ConfigDict(frozen=True)

    value: float
    nature: Nature
    source: str  # es. 'fred:DGS10 2026-12-04', 'bilancio 10-K FY2025', 'ipotesi'
    note: str | None = None

    @model_validator(mode="after")
    def _check(self) -> Input:
        if self.value != self.value or self.value in (float("inf"), float("-inf")):
            raise ValueError("valore non finito")
        if not self.source.strip():
            raise ValueError("source obbligatoria: ogni input deve dire da dove viene")
        return self


def assumption(value: float, note: str) -> Input:
    """Un'ipotesi esplicita (dell'utente o di uno scenario), con la sua motivazione."""
    return Input(value=value, nature=Nature.ASSUMPTION, source="ipotesi", note=note)
