"""Campi disponibili e regole di uno screen (file JSON validato).

Ogni campo ha un tipo di unita'. Un filtro su un campo monetario o percentuale deve dire
l'unita' (``"mld EUR"``, ``"%"``...): un numero senza unita' su questi campi e' ambiguo
(2 = 2 euro o 2 miliardi? 20 = 20% o 2000%?) e blocca lo screen invece di dare risultati
sbagliati in silenzio. Un campo che non esiste blocca allo stesso modo.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class Kind(StrEnum):
    MONEY_EUR = "euro"
    PERCENT = "percentuale"
    MULTIPLE = "multiplo"
    INDEX = "indice"  # numero puro su scala propria (RSI 0-100, ADX)
    ZSCORE = "punteggio"  # deviazioni standard dalla media dei confrontabili


UNITS: dict[Kind, dict[str, float]] = {
    Kind.MONEY_EUR: {"EUR": 1.0, "mln EUR": 1e6, "mld EUR": 1e9},
    Kind.PERCENT: {"%": 0.01, "frazione": 1.0},
    Kind.MULTIPLE: {"x": 1.0, "": 1.0},
    Kind.INDEX: {"": 1.0},
    Kind.ZSCORE: {"": 1.0, "z": 1.0},
}


class Group(StrEnum):
    MARKET = "mercato"
    TECHNICAL = "tecnica"
    FUNDAMENTAL = "fondamentali"
    VALUATION = "prezzo"
    SCORE = "punteggi"


@dataclass(frozen=True)
class FieldDef:
    name: str
    kind: Kind
    group: Group
    description: str


SCORES = ("qualita", "convenienza", "momentum", "bassa_volatilita", "crescita")

FIELDS: dict[str, FieldDef] = {
    f.name: f
    for f in (
        FieldDef("capitalizzazione", Kind.MONEY_EUR, Group.MARKET,
                 "azioni dell'ultimo deposito x prezzo grezzo, in euro al cambio BCE"),
        FieldDef("volume_medio", Kind.MONEY_EUR, Group.MARKET,
                 "controvalore medio scambiato nelle ultime 20 sedute, in euro"),
        FieldDef("rsi_14", Kind.INDEX, Group.TECHNICAL, "RSI a 14 sedute (Wilder), 0-100"),
        FieldDef("adx_14", Kind.INDEX, Group.TECHNICAL, "ADX a 14 sedute (forza del trend)"),
        FieldDef("prezzo_su_sma200", Kind.PERCENT, Group.TECHNICAL,
                 "prezzo / media mobile a 200 sedute - 1"),
        FieldDef("sma50_su_sma200", Kind.PERCENT, Group.TECHNICAL,
                 "media a 50 sedute / media a 200 sedute - 1"),
        FieldDef("distanza_massimo_52s", Kind.PERCENT, Group.TECHNICAL,
                 "distanza dal massimo di 52 settimane (negativa o zero)"),
        FieldDef("volatilita_60", Kind.PERCENT, Group.TECHNICAL,
                 "volatilita' annua delle ultime 60 sedute"),
        FieldDef("momentum_12_1", Kind.PERCENT, Group.TECHNICAL,
                 "rendimento totale da 12 mesi a 1 mese fa"),
        FieldDef("forza_relativa_52s", Kind.PERCENT, Group.TECHNICAL,
                 "rendimento a 52 settimane meno quello del benchmark"),
        FieldDef("roic", Kind.PERCENT, Group.FUNDAMENTAL, "ROIC dell'ultimo esercizio"),
        FieldDef("roe", Kind.PERCENT, Group.FUNDAMENTAL, "ROE dell'ultimo esercizio"),
        FieldDef("margine_operativo", Kind.PERCENT, Group.FUNDAMENTAL,
                 "utile operativo / ricavi, ultimo esercizio"),
        FieldDef("margine_netto", Kind.PERCENT, Group.FUNDAMENTAL,
                 "utile netto / ricavi, ultimo esercizio"),
        FieldDef("crescita_ricavi", Kind.PERCENT, Group.FUNDAMENTAL,
                 "crescita dei ricavi dell'ultimo esercizio"),
        FieldDef("debito_netto_ebitda", Kind.MULTIPLE, Group.FUNDAMENTAL,
                 "debito finanziario netto / EBITDA, ultimo esercizio"),
        FieldDef("debito_su_patrimonio", Kind.MULTIPLE, Group.FUNDAMENTAL,
                 "debito finanziario / patrimonio netto"),
        FieldDef("copertura_interessi", Kind.MULTIPLE, Group.FUNDAMENTAL,
                 "utile operativo / interessi passivi"),
        FieldDef("current_ratio", Kind.MULTIPLE, Group.FUNDAMENTAL,
                 "attivo corrente / passivo corrente"),
        FieldDef("pe", Kind.MULTIPLE, Group.VALUATION,
                 "capitalizzazione / utile netto degli ultimi 12 mesi (solo se utile > 0)"),
        FieldDef("p_fcf", Kind.MULTIPLE, Group.VALUATION,
                 "capitalizzazione / flusso di cassa libero dell'ultimo esercizio (se > 0)"),
        FieldDef("rendimento_utili", Kind.PERCENT, Group.VALUATION,
                 "utile netto degli ultimi 12 mesi / capitalizzazione"),
        FieldDef("rendimento_fcf", Kind.PERCENT, Group.VALUATION,
                 "flusso di cassa libero dell'ultimo esercizio / capitalizzazione"),
        FieldDef("rendimento_fcf_netto_sbc", Kind.PERCENT, Group.VALUATION,
                 "(flusso di cassa libero - stock option ai dipendenti) / capitalizzazione"),
        FieldDef("sconto_dcf", Kind.PERCENT, Group.VALUATION,
                 "valore DCF base dell'ultima valutazione salvata / prezzo - 1"),
        FieldDef("rendimento_utili_vs_storia", Kind.PERCENT, Group.VALUATION,
                 "rendimento degli utili / sua mediana alle chiusure degli ultimi 5 esercizi - 1"),
        *(
            FieldDef(f"punteggio_{s}", Kind.ZSCORE, Group.SCORE, f"punteggio {s} (z-score)")
            for s in SCORES
        ),
        FieldDef("punteggio_composito", Kind.ZSCORE, Group.SCORE,
                 "media dei punteggi con i pesi dello screen"),
    )
}  # fmt: skip


class Op(StrEnum):
    LT = "<"
    LE = "<="
    GT = ">"
    GE = ">="
    BETWEEN = "tra"


class Filter(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    campo: str
    op: Op
    valore: float | tuple[float, float]
    unita: str | None = None

    @model_validator(mode="after")
    def _check(self) -> Filter:
        f = FIELDS.get(self.campo)
        if f is None:
            raise ValueError(f"campo sconosciuto: {self.campo!r}; disponibili: {sorted(FIELDS)}")
        allowed = UNITS[f.kind]
        unit = self.unita or ""
        if unit not in allowed:
            shown = sorted(u for u in allowed if u) or ["nessuna"]
            raise ValueError(
                f"{self.campo} e' di tipo {f.kind.value}: unita' {self.unita!r} non valida, "
                f"usare {shown}"
            )
        if self.op is Op.BETWEEN:
            if not isinstance(self.valore, tuple) or self.valore[0] > self.valore[1]:
                raise ValueError(f"{self.campo}: 'tra' vuole [minimo, massimo]")
        elif isinstance(self.valore, tuple):
            raise ValueError(f"{self.campo}: con {self.op.value} serve un solo numero")
        return self

    def bounds(self) -> tuple[float, float] | float:
        k = UNITS[FIELDS[self.campo].kind][self.unita or ""]
        if isinstance(self.valore, tuple):
            return (self.valore[0] * k, self.valore[1] * k)
        return self.valore * k

    def describe(self) -> str:
        v = (
            f"[{self.valore[0]:g}, {self.valore[1]:g}]"
            if isinstance(self.valore, tuple)
            else f"{self.valore:g}"
        )
        unit = f" {self.unita}" if self.unita else ""
        return f"{self.campo} {self.op.value} {v}{unit}"

    def test(self, x: float) -> bool:
        b = self.bounds()
        if isinstance(b, tuple):
            return b[0] <= x <= b[1]
        return {
            Op.LT: x < b,
            Op.LE: x <= b,
            Op.GT: x > b,
            Op.GE: x >= b,
        }[self.op]


DEFAULT_WEIGHTS = {"qualita": 0.4, "convenienza": 0.3, "momentum": 0.3}


class ScreenSpec(BaseModel):
    """Il file ``screen.json`` (esempio in config/screener_esempio.json)."""

    model_config = ConfigDict(extra="forbid", frozen=True, populate_by_name=True)

    nota: str | None = Field(None, alias="_nota")
    nome: str = Field(min_length=1, max_length=80)
    universo: list[str] | None = None
    filtri: list[Filter] = Field(default_factory=list)
    pesi: dict[str, float] = Field(default_factory=lambda: dict(DEFAULT_WEIGHTS))
    massimo_risultati: int = Field(50, ge=1, le=1000)
    # sotto questa confidenza un titolo che passa i filtri finisce tra i non valutabili
    confidenza_minima: float = Field(0.0, ge=0, le=1)

    @field_validator("nome")
    @classmethod
    def _name(cls, v: str) -> str:
        if not re.fullmatch(r"[\w .\-]+", v):
            raise ValueError("nome: solo lettere, cifre, spazi, punto, trattino e trattino basso")
        return v

    @field_validator("pesi")
    @classmethod
    def _weights(cls, v: dict[str, float]) -> dict[str, float]:
        unknown = set(v) - set(SCORES)
        if unknown:
            raise ValueError(f"pesi su punteggi sconosciuti {sorted(unknown)}; validi: {SCORES}")
        if any(w < 0 for w in v.values()) or sum(v.values()) <= 0:
            raise ValueError("pesi non negativi con somma positiva")
        total = sum(v.values())
        return {k: w / total for k, w in v.items() if w > 0}
