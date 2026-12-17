"""Concorrenti automatici (ADR 0073): stesso settore SIC e dimensione simile.

Punteggio: stesso codice SIC a 4 cifre prima, poi a 3, poi a 2; a parita', ricavi piu'
vicini (distanza sul logaritmo). Margine lordo simile come terzo criterio, se noto.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

MODEL_VERSION = "1.0"
MAX_PEERS = 6
MAX_SIZE_RATIO = 20.0  # oltre 20 volte i ricavi (o 1/20) non e' un concorrente comparabile


@dataclass(frozen=True)
class Candidate:
    id: str
    name: str
    sic: str
    revenue: float | None = None
    gross_margin: float | None = None


@dataclass(frozen=True)
class Peer:
    id: str
    name: str
    sic: str
    level: int  # cifre SIC in comune (4, 3, 2)
    size_ratio: float | None
    reason: str


def common_digits(a: str, b: str) -> int:
    if not a or not b:
        return 0
    n = 0
    for x, y in zip(a, b, strict=False):
        if x != y:
            break
        n += 1
    return n


def rank(target: Candidate, pool: list[Candidate], max_peers: int = MAX_PEERS) -> list[Peer]:
    scored = []
    for c in pool:
        if c.id == target.id:
            continue
        level = common_digits(target.sic, c.sic)
        if level < 2:
            continue
        ratio = None
        if target.revenue and c.revenue and target.revenue > 0 and c.revenue > 0:
            ratio = c.revenue / target.revenue
            if not 1 / MAX_SIZE_RATIO <= ratio <= MAX_SIZE_RATIO:
                continue
        size = abs(math.log(ratio)) if ratio else 5.0
        gm = (
            abs(c.gross_margin - target.gross_margin)
            if c.gross_margin is not None and target.gross_margin is not None
            else 0.5
        )
        scored.append((-min(level, 4), size + gm, c, level, ratio))
    scored.sort(key=lambda x: (x[0], x[1], x[2].id))
    out = []
    for _, _, c, level, ratio in scored[:max_peers]:
        why = {4: "stesso settore SIC", 3: "settore SIC molto vicino", 2: "stesso gruppo SIC"}
        note = f", ricavi {ratio:.1f} volte" if ratio else ", ricavi non noti"
        out.append(Peer(c.id, c.name, c.sic, min(level, 4), ratio, why[min(level, 4)] + note))
    return out
