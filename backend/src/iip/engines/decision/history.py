"""Storico delle valutazioni: perche' il valore Base e' cambiato tra due schede (ADR 0025).

Scomposizione per sostituzione successiva: si parte dal DCF Base della scheda vecchia e
si sostituisce un gruppo di ipotesi alla volta con quello nuovo, ricalcolando il DCF
dopo ogni passo. L'ordine e' fisso (dati di partenza, crescita, margini, WACC, altre
ipotesi) e la somma dei contributi e' esattamente la variazione totale. Con un ordine
diverso i singoli contributi cambierebbero un poco: e' il limite noto del metodo, scritto
anche nella metodologia.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

from pydantic import BaseModel, ConfigDict

from iip.engines.valuation.dcf import DcfAssumptions, DcfBase, run_dcf

STEPS: tuple[tuple[str, str], ...] = (
    ("dati_di_partenza", "Dati di partenza (ricavi, debito netto, azioni)"),
    ("crescita", "Crescita dei ricavi"),
    ("margini", "Margine operativo"),
    ("wacc", "WACC (tassi, beta, premio per il rischio)"),
    ("altre_ipotesi", "Altre ipotesi (crescita terminale, ROIC terminale, capitale, imposte)"),
)


class Contribution(BaseModel):
    model_config = ConfigDict(frozen=True)

    step: str
    label: str
    change: float  # variazione del valore per azione dovuta al passo


class Decomposition(BaseModel):
    model_config = ConfigDict(frozen=True)

    old_value: float
    new_value: float
    contributions: list[Contribution]


def decompose(
    old_base: DcfBase, old_a: DcfAssumptions, new_base: DcfBase, new_a: DcfAssumptions
) -> Decomposition:
    if old_base.currency != new_base.currency:
        raise ValueError("valutazioni in valute diverse: scomposizione non possibile")
    stages: list[tuple[DcfBase, DcfAssumptions]] = [(old_base, old_a)]
    a = old_a
    stages.append((new_base, a))
    a = a.model_copy(update={"revenue_growth": new_a.revenue_growth})
    stages.append((new_base, a))
    a = a.model_copy(update={"ebit_margin": new_a.ebit_margin})
    stages.append((new_base, a))
    a = a.model_copy(update={"wacc": new_a.wacc})
    stages.append((new_base, a))
    stages.append((new_base, new_a))
    values = [run_dcf(b, x).value_per_share for b, x in stages]
    contributions = [
        Contribution(step=key, label=label, change=values[i + 1] - values[i])
        for i, (key, label) in enumerate(STEPS)
    ]
    return Decomposition(old_value=values[0], new_value=values[-1], contributions=contributions)


def fingerprint(payload: dict[str, Any]) -> str:
    """Impronta stabile dei dati di una scheda: uguale se nulla e' cambiato."""
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, default=str, separators=(",", ":")).encode()
    ).hexdigest()
