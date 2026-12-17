"""Impatto di uno scenario espresso come shock (ADR 0063). Funzioni pure.

Lo scenario e' un insieme di shock sulle quattro variabili delle sensibilita' (ADR 0062):
mercato (%), tassi a 10 anni (punti base), petrolio (%), dollaro contro l'euro (%).
Movimento di un titolo = somma delle pendenze x shock; la banda e' +-2 errori standard
combinati come se le stime fossero indipendenti (approssimazione dichiarata).
"""

from __future__ import annotations

import math
from collections.abc import Mapping

from pydantic import BaseModel, ConfigDict

from iip.engines.portfolio.sensitivity import InstrumentSensitivity

MODEL_VERSION = "1.0"
# limiti di plausibilita': fuori si taglia e si dice
LIMITS = {"mercato": (-60.0, 60.0), "tassi": (-400.0, 400.0), "petrolio": (-80.0, 200.0),
          "dollaro": (-40.0, 40.0)}  # fmt: skip


class Shocks(BaseModel):
    """Shock in unita' leggibili: percentuali e punti base."""

    model_config = ConfigDict(frozen=True)

    mercato_pct: float | None = None
    tassi_pb: float | None = None
    petrolio_pct: float | None = None
    dollaro_pct: float | None = None

    def by_factor(self) -> dict[str, float]:
        """Shock nelle unita' delle pendenze: decimali per i rendimenti, punti % per i tassi."""
        out: dict[str, float] = {}
        if self.mercato_pct is not None:
            out["mercato"] = self.mercato_pct / 100
        if self.tassi_pb is not None:
            out["tassi"] = self.tassi_pb / 100
        if self.petrolio_pct is not None:
            out["petrolio"] = self.petrolio_pct / 100
        if self.dollaro_pct is not None:
            out["dollaro"] = self.dollaro_pct / 100
        return out


def clip(shocks: Shocks) -> tuple[Shocks, list[str]]:
    notes = []
    vals = {"mercato": shocks.mercato_pct, "tassi": shocks.tassi_pb,
            "petrolio": shocks.petrolio_pct, "dollaro": shocks.dollaro_pct}  # fmt: skip
    for k, v in list(vals.items()):
        if v is None:
            continue
        lo, hi = LIMITS[k]
        if not lo <= v <= hi:
            vals[k] = max(lo, min(hi, v))
            notes.append(f"{k}: {v:g} fuori dai limiti, portato a {vals[k]:g}")
    return Shocks(mercato_pct=vals["mercato"], tassi_pb=vals["tassi"],
                  petrolio_pct=vals["petrolio"], dollaro_pct=vals["dollaro"]), notes  # fmt: skip


class Move(BaseModel):
    instrument: str
    move: float | None
    band: float | None  # +- 2 errori standard
    weight: float | None = None
    used: list[str] = []
    missing: list[str] = []  # shock richiesti senza pendenza stimata
    weak: list[str] = []


class ScenarioImpact(BaseModel):
    moves: list[Move]
    portfolio_move: float | None
    portfolio_band: float | None
    covered_weight: float
    notes: list[str]


def impact(
    shocks: Shocks,
    sens: list[InstrumentSensitivity],
    weights: Mapping[str, float] | None = None,
) -> ScenarioImpact:
    """Movimento stimato di ogni titolo e, con i pesi, del portafoglio (solo titoli stimati)."""
    asked = shocks.by_factor()
    moves = []
    for s in sens:
        items = {i.factor: i for i in s.items}
        if not items:
            moves.append(Move(instrument=s.instrument, move=None, band=None,
                              weight=(weights or {}).get(s.instrument),
                              missing=sorted(asked)))  # fmt: skip
            continue
        total, var, used, missing, weak = 0.0, 0.0, [], [], []
        for f, x in asked.items():
            it = items.get(f)
            if it is None:
                missing.append(f)
                continue
            total += it.beta * x
            var += (it.std_error * x) ** 2
            used.append(f)
            if not it.reliable:
                weak.append(f)
        moves.append(Move(instrument=s.instrument, move=total, band=2 * math.sqrt(var),
                          weight=(weights or {}).get(s.instrument), used=used,
                          missing=missing, weak=weak))  # fmt: skip
    notes = []
    pm = pb = None
    covered = 0.0
    if weights:
        tot = sum(weights.values())
        known = [m for m in moves if m.move is not None and m.instrument in weights]
        covered = sum(weights[m.instrument] for m in known) / tot if tot else 0.0
        if known and tot:
            pm = sum(weights[m.instrument] / tot * (m.move or 0) for m in known)
            pb = sum(weights[m.instrument] / tot * (m.band or 0) for m in known)
            if covered < 0.999:
                notes.append(f"stimato il {covered:.0%} del portafoglio: il resto non si muove")
    if not asked:
        notes.append("nessuno shock indicato")
    return ScenarioImpact(moves=moves, portfolio_move=pm, portfolio_band=pb,
                          covered_weight=covered, notes=notes)  # fmt: skip
