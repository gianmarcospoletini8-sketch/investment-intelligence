"""Tesi rotta (ADR 0053). Funzioni pure.

Ogni decisione del diario puo' portare condizioni misurabili scritte il giorno della
decisione ("rialzo fino al valore Base almeno 20%", "ROIC meno WACC almeno 2 punti").
Ogni notte si confrontano con l'ultima scheda del titolo: se una non regge piu' la tesi e'
rotta e arriva un avviso. Una condizione senza dato oggi e' "non misurabile", mai rotta.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

MODEL_VERSION = "1.0"

# metrica -> (etichetta, percentuale?)
METRICS: dict[str, tuple[str, bool]] = {
    "rialzo_base": ("Rialzo fino al valore Base", True),
    "qualita": ("Punteggio di qualita' (0-100)", False),
    "rischio": ("Punteggio di rischio (0-100, alto = piu' rischioso)", False),
    "roic_meno_wacc": ("ROIC meno WACC", True),
    "margine_operativo": ("Margine operativo", True),
    "crescita_ricavi": ("Crescita dei ricavi", True),
    "debito_netto_ebitda": ("Debito netto su EBITDA", False),
    "rendimento_fcf": ("Rendimento del flusso di cassa libero", True),
    "pe": ("Prezzo su utili", False),
    "dal_prezzo_decisione": ("Variazione dal prezzo del giorno della decisione", True),
}

Metric = Literal[
    "rialzo_base",
    "qualita",
    "rischio",
    "roic_meno_wacc",
    "margine_operativo",
    "crescita_ricavi",
    "debito_netto_ebitda",
    "rendimento_fcf",
    "pe",
    "dal_prezzo_decisione",
]
MAX_CONDITIONS = 8


class Condition(BaseModel):
    """La tesi regge finche' il valore resta almeno (``min``) o al massimo (``max``) la
    soglia. Le percentuali si scrivono come frazioni: 0.20 = 20%."""

    model_config = ConfigDict(frozen=True)

    metric: Metric
    op: Literal["min", "max"]
    threshold: float = Field(ge=-1000, le=1000)


class ConditionResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    metric: str
    op: str
    threshold: float
    text: str
    value: float | None
    status: Literal["regge", "rotta", "non_misurabile"]


def _fmt(metric: str, x: float) -> str:
    pct = METRICS[metric][1]
    return f"{x * 100:.1f}%" if pct else f"{x:.2f}".rstrip("0").rstrip(".")


def describe(c: Condition) -> str:
    word = "almeno" if c.op == "min" else "al massimo"
    return f"{METRICS[c.metric][0]} {word} {_fmt(c.metric, c.threshold)}"


def _num(x: Any) -> float | None:
    return float(x) if isinstance(x, int | float) and not isinstance(x, bool) else None


def card_values(
    card: dict[str, Any] | None, decision_price: float | None
) -> dict[str, float | None]:
    """Valori delle metriche dalla scheda salvata (ADR 0025). Il prezzo di confronto e'
    quello di quotazione, nella stessa valuta del prezzo registrato nel diario."""
    if card is None:
        return dict.fromkeys(METRICS)
    facts = card.get("facts") or {}
    roic, wacc = _num(facts.get("roic")), _num(facts.get("wacc"))
    price = _num(card.get("prezzo_quotazione")) or _num(card.get("price"))
    return {
        "rialzo_base": _num(card.get("upside_to_base")),
        "qualita": _num((card.get("quality") or {}).get("score")),
        "rischio": _num((card.get("risk") or {}).get("score")),
        "roic_meno_wacc": roic - wacc if roic is not None and wacc is not None else None,
        "margine_operativo": _num(facts.get("margine_operativo")),
        "crescita_ricavi": _num(facts.get("crescita_ricavi")),
        "debito_netto_ebitda": _num(facts.get("debito_netto_ebitda")),
        "rendimento_fcf": _num(facts.get("rendimento_fcf")),
        "pe": _num(facts.get("pe")),
        "dal_prezzo_decisione": (
            price / decision_price - 1 if price is not None and decision_price else None
        ),
    }


def check(conditions: list[Condition], values: dict[str, float | None]) -> list[ConditionResult]:
    out = []
    for c in conditions:
        v = values.get(c.metric)
        if v is None:
            status: Literal["regge", "rotta", "non_misurabile"] = "non_misurabile"
        elif (c.op == "min" and v >= c.threshold) or (c.op == "max" and v <= c.threshold):
            status = "regge"
        else:
            status = "rotta"
        out.append(
            ConditionResult(
                metric=c.metric,
                op=c.op,
                threshold=c.threshold,
                text=describe(c),
                value=v,
                status=status,
            )  # fmt: skip
        )
    return out


def parse(raw: list[dict[str, Any]] | None) -> list[Condition]:
    """Condizioni dal database o da una richiesta; errore se non valide o troppe."""
    if not raw:
        return []
    if len(raw) > MAX_CONDITIONS:
        raise ValueError(f"al massimo {MAX_CONDITIONS} condizioni per decisione")
    return [Condition.model_validate(r) for r in raw]


def value_text(metric: str, value: float | None) -> str:
    return "n.d." if value is None else _fmt(metric, value)
