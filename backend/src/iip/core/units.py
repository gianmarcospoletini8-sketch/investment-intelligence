"""Unita' di misura e valute (ISO 4217)."""

from __future__ import annotations

import re
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, model_validator

# Valute ammesse. Una valuta non in elenco viene rifiutata invece di essere accettata
# alla cieca: aggiungerla e' una decisione esplicita.
ISO_4217 = frozenset(
    """
    AED ARS AUD BGN BRL CAD CHF CLP CNY COP CZK DKK EGP EUR GBP HKD HUF IDR ILS INR ISK JPY
    KRW MXN MYR NOK NZD PEN PHP PLN RON RUB SAR SEK SGD THB TRY TWD USD ZAR
    """.split()
)


class UnitKind(StrEnum):
    MONEY = "money"  # importo in valuta
    MONEY_PER_SHARE = "money_per_share"  # es. EPS, dividendo per azione
    SHARES = "shares"
    RATIO = "ratio"  # numero puro (es. 0.05)
    PERCENT = "percent"  # punti percentuali (es. 5.0)
    INDEX = "index"
    FX_RATE = "fx_rate"  # unita' di valuta quotata per 1 unita' di valuta base
    OTHER = "other"


class Unit(BaseModel):
    """Unita' di un valore. ``scale`` moltiplica il valore (es. 1e9 per 'Billions')."""

    model_config = ConfigDict(frozen=True)

    kind: UnitKind
    currency: str | None = None
    scale: float = 1.0
    label: str

    @model_validator(mode="after")
    def _check(self) -> Unit:
        monetary = self.kind in (UnitKind.MONEY, UnitKind.MONEY_PER_SHARE, UnitKind.FX_RATE)
        if monetary and self.currency is None:
            raise ValueError(f"l'unita' {self.kind} richiede una valuta")
        if self.currency is not None and self.currency not in ISO_4217:
            raise ValueError(f"valuta non riconosciuta: {self.currency!r}")
        if self.scale <= 0:
            raise ValueError("scale deve essere positivo")
        return self


_XBRL_PER_SHARE = re.compile(r"^([A-Z]{3})/shares$")


def parse_xbrl_unit(raw: str) -> Unit:
    """Converte le unita' usate da SEC/ESEF (es. 'USD', 'USD/shares', 'shares', 'pure')."""
    if raw in ISO_4217:
        return Unit(kind=UnitKind.MONEY, currency=raw, label=raw)
    if m := _XBRL_PER_SHARE.match(raw):
        return Unit(kind=UnitKind.MONEY_PER_SHARE, currency=m.group(1), label=raw)
    if raw == "shares":
        return Unit(kind=UnitKind.SHARES, label=raw)
    if raw == "pure":
        return Unit(kind=UnitKind.RATIO, label=raw)
    return Unit(kind=UnitKind.OTHER, label=raw)


_SCALES = {"thousands": 1e3, "millions": 1e6, "billions": 1e9, "trillions": 1e12}


def parse_fred_unit(raw: str) -> Unit:
    """Converte le descrizioni testuali delle unita' FRED (es. 'Billions of Dollars').

    Riconosce solo i casi certi; tutto il resto diventa OTHER con l'etichetta originale.
    """
    text = raw.lower()
    scale = next((v for k, v in _SCALES.items() if text.startswith(k)), 1.0)
    if "percent" in text:
        return Unit(kind=UnitKind.PERCENT, label=raw)
    if text.startswith("index"):
        return Unit(kind=UnitKind.INDEX, label=raw)
    if "u.s. dollars to one euro" in text:
        return Unit(kind=UnitKind.FX_RATE, currency="USD", label=raw)
    if re.search(r"\bof (chained \d{4} )?dollars\b", text) or text == "dollars":
        return Unit(kind=UnitKind.MONEY, currency="USD", scale=scale, label=raw)
    if re.search(r"\bof euros?\b", text):
        return Unit(kind=UnitKind.MONEY, currency="EUR", scale=scale, label=raw)
    return Unit(kind=UnitKind.OTHER, scale=scale, label=raw)
