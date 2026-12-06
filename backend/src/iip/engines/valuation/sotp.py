"""Somma delle parti (SOTP): il valore di un gruppo come somma dei valori dei segmenti.

Ogni segmento si valuta con un multiplo su una sua grandezza (es. 8x EBITDA) oppure con un
valore dato (es. quota di una partecipata quotata). Dal valore lordo si tolgono l'eventuale
sconto holding, il debito netto del gruppo, le minoranze e gli altri aggiustamenti.
Tutti gli input sono Input etichettati: i multipli dei segmenti sono di solito ipotesi.
"""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, model_validator

from iip.engines.valuation.inputs import Input


class SegmentMethod(StrEnum):
    MULTIPLE = "multiple"
    VALUE = "value"


class Segment(BaseModel):
    model_config = ConfigDict(frozen=True)

    name: str
    method: SegmentMethod
    metric_name: str | None = None  # es. 'EBITDA 2025'
    metric: Input | None = None
    multiple: Input | None = None
    value: Input | None = None

    @model_validator(mode="after")
    def _check(self) -> Segment:
        if self.method is SegmentMethod.MULTIPLE:
            if self.metric is None or self.multiple is None:
                raise ValueError(f"{self.name}: il metodo 'multiple' richiede metric e multiple")
            if self.multiple.value < 0:
                raise ValueError(f"{self.name}: multiplo negativo")
        elif self.value is None:
            raise ValueError(f"{self.name}: il metodo 'value' richiede value")
        return self

    def gross_value(self) -> float:
        if self.method is SegmentMethod.MULTIPLE:
            assert self.metric is not None and self.multiple is not None
            return self.metric.value * self.multiple.value
        assert self.value is not None
        return self.value.value


class SotpInput(BaseModel):
    model_config = ConfigDict(frozen=True)

    company: str
    currency: str
    segments: tuple[Segment, ...]
    net_debt: Input
    shares: Input
    minority_interest: Input | None = None
    other_adjustments: tuple[Input, ...] = ()  # da sottrarre (positivo = debito)
    holding_discount: Input | None = None  # frazione, es. 0.15 = 15%
    price: Input | None = None

    @model_validator(mode="after")
    def _check(self) -> SotpInput:
        if not self.segments:
            raise ValueError("almeno un segmento")
        if len({s.name for s in self.segments}) != len(self.segments):
            raise ValueError("nomi dei segmenti duplicati")
        if self.shares.value <= 0:
            raise ValueError("numero di azioni non positivo")
        if self.holding_discount and not 0 <= self.holding_discount.value < 1:
            raise ValueError("sconto holding fuori da [0, 1)")
        return self


class SegmentValue(BaseModel):
    model_config = ConfigDict(frozen=True)

    name: str
    value: float
    share_of_gross: float
    method: SegmentMethod
    detail: str


class SotpResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    inputs: SotpInput
    segments: tuple[SegmentValue, ...]
    gross_value: float
    holding_discount_amount: float
    equity_value: float
    value_per_share: float
    upside: float | None
    warnings: tuple[str, ...] = ()


def run_sotp(inp: SotpInput) -> SotpResult:
    values = [(s, s.gross_value()) for s in inp.segments]
    gross = sum(v for _, v in values)
    warnings = []
    if gross <= 0:
        warnings.append("valore lordo dei segmenti non positivo")
    disc = gross * inp.holding_discount.value if inp.holding_discount and gross > 0 else 0.0
    claims = inp.net_debt.value
    claims += inp.minority_interest.value if inp.minority_interest else 0.0
    claims += sum(a.value for a in inp.other_adjustments)
    equity = gross - disc - claims
    if equity <= 0:
        warnings.append("valore del capitale non positivo")
    for s in inp.segments:
        for i in (s.metric, s.multiple, s.value):
            if i is not None and i.nature.value == "assumption" and not i.note:
                warnings.append(f"{s.name}: ipotesi senza motivazione")
    seg_out = []
    for s, v in values:
        if s.method is SegmentMethod.MULTIPLE:
            assert s.metric is not None and s.multiple is not None
            detail = f"{s.metric_name or 'grandezza'} {s.metric.value:,.0f} x {s.multiple.value:g}"
        else:
            detail = "valore indicato"
        seg_out.append(
            SegmentValue(
                name=s.name,
                value=v,
                share_of_gross=v / gross if gross > 0 else 0.0,
                method=s.method,
                detail=detail,
            )
        )
    per_share = equity / inp.shares.value
    upside = per_share / inp.price.value - 1 if inp.price and inp.price.value > 0 else None
    return SotpResult(
        inputs=inp,
        segments=tuple(seg_out),
        gross_value=gross,
        holding_discount_amount=disc,
        equity_value=equity,
        value_per_share=per_share,
        upside=upside,
        warnings=tuple(warnings),
    )
