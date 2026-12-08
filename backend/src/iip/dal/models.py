"""Oggetti normalizzati prodotti dagli adapter."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from iip.core.periods import Period
from iip.core.provenance import Provenance
from iip.core.units import ISO_4217, Unit


def _finite(value: Decimal) -> Decimal:
    if not value.is_finite():
        raise ValueError("valore non finito")
    return value


class Fact(BaseModel):
    """Un valore numerico con unita', periodo e tracciabilita'.

    ``subject`` identifica l'entita' (es. 'CIK0000320193', 'FRED:GDP', 'FX:EUR/USD'),
    ``metric`` la grandezza (es. 'us-gaap:Revenues').
    """

    model_config = ConfigDict(frozen=True)

    subject: str
    metric: str
    value: Decimal
    unit: Unit
    period: Period
    provenance: Provenance

    _v = field_validator("value")(_finite)


class PriceAdjustment(StrEnum):
    """Come la fonte ha gia' rettificato i prezzi che restituisce.

    La piattaforma preferisce prezzi non rettificati (RAW) e calcola le rettifiche da se'
    (ADR 0003); alcune fonti pero' forniscono solo prezzi gia' rettificati.
    """

    RAW = "raw"
    SPLIT = "split"  # rettificati per split, non per dividendi (es. Yahoo 'Close')
    SPLIT_DIVIDEND = "split_dividend"
    UNKNOWN = "unknown"  # da verificare: non confrontabile con altre fonti


class PriceBar(BaseModel):
    """Prezzi giornalieri cosi' come riportati dalla fonte, con il tipo di rettifica.

    Le rettifiche per dividendi e split si calcolano a partire dalle CorporateAction,
    mai salvate come dato di fonte (ADR 0003).
    """

    model_config = ConfigDict(frozen=True)

    instrument: str
    trade_date: date
    open: Decimal | None
    high: Decimal | None
    low: Decimal | None
    close: Decimal
    volume: Decimal | None
    currency: str
    adjustment: PriceAdjustment
    provenance: Provenance

    @model_validator(mode="after")
    def _check(self) -> PriceBar:
        if self.currency not in ISO_4217:
            raise ValueError(f"valuta non riconosciuta: {self.currency!r}")
        for v in (self.open, self.high, self.low, self.close, self.volume):
            if v is not None:
                _finite(v)
        return self


class CorporateActionKind(StrEnum):
    CASH_DIVIDEND = "cash_dividend"
    SPLIT = "split"


class CorporateAction(BaseModel):
    model_config = ConfigDict(frozen=True)

    instrument: str
    ex_date: date
    kind: CorporateActionKind
    value: Decimal  # dividendo per azione, oppure rapporto di split (2 = 2 per 1)
    currency: str | None
    provenance: Provenance


def unique_splits(actions: Iterable[CorporateAction]) -> list[CorporateAction]:
    """Uno split per data di stacco: piu' fonti riportano lo stesso evento (ADR 0013)."""
    out: dict[date, CorporateAction] = {}
    for a in sorted(actions, key=lambda a: (a.ex_date, a.provenance.known_at)):
        if a.kind is CorporateActionKind.SPLIT and a.value > 0:
            out.setdefault(a.ex_date, a)
    return [out[d] for d in sorted(out)]


class Quarantined(BaseModel):
    """Un dato rifiutato dai controlli. Non viene scartato in silenzio: resta visibile."""

    model_config = ConfigDict(frozen=True)

    source_id: str
    entity: str
    reason: str
    payload: dict[str, Any]
    detected_at: datetime


class FetchResult(BaseModel):
    """Risultato di una chiamata a un adapter."""

    facts: list[Fact] = Field(default_factory=list)
    bars: list[PriceBar] = Field(default_factory=list)
    actions: list[CorporateAction] = Field(default_factory=list)
    quarantined: list[Quarantined] = Field(default_factory=list)
    missing: int = 0  # osservazioni che la fonte dichiara mancanti (es. '.' in FRED)

    def extend(self, other: FetchResult) -> None:
        self.facts.extend(other.facts)
        self.bars.extend(other.bars)
        self.actions.extend(other.actions)
        self.quarantined.extend(other.quarantined)
        self.missing += other.missing
