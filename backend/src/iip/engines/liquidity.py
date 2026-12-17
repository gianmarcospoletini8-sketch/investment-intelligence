"""Liquidita' di un titolo (ADR 0061). Funzioni pure.

- Controvalore scambiato al giorno: mediana di prezzo x volume nelle ultime 60 sedute (la
  mediana non si fa trascinare dai giorni eccezionali).
- Giorni per vendere: posizione divisa per la quota del controvalore giornaliero che si puo'
  vendere senza spostare il prezzo (10% di regola).
- Spread stimato (non e' un dato di borsa: niente denaro/lettera gratis): stimatore di
  Abdi e Ranaldo (2017) da massimo, minimo e chiusura di due sedute consecutive,
  s^2 = 4 E[(c_t - m_t)(c_t - m_{t+1})], m = media dei logaritmi di massimo e minimo.
"""

from __future__ import annotations

import math
from datetime import date
from statistics import median

from pydantic import BaseModel, ConfigDict

MODEL_VERSION = "1.0"
WINDOW = 60  # sedute
PARTICIPATION = 0.10  # quota del volume giornaliero vendibile
MIN_DAYS = 20  # sedute con volume minime per un risultato
EASY_DAYS = 1.0
HARD_DAYS = 5.0
WIDE_SPREAD = 0.01


class Bar(BaseModel):
    model_config = ConfigDict(frozen=True)

    day: date
    high: float | None
    low: float | None
    close: float
    volume: float | None


class Liquidity(BaseModel):
    sessions: int
    sessions_with_volume: int
    zero_volume_share: float
    adv_local: float | None  # controvalore mediano in valuta del titolo
    adv_eur: float | None
    volume_median: float | None
    spread: float | None  # spread stimato, frazione del prezzo
    spread_pairs: int
    position_eur: float | None
    days_to_sell: float | None
    level: str  # alta / media / bassa / non_misurabile
    notes: list[str]


def spread_estimate(bars: list[Bar]) -> tuple[float | None, int]:
    """Spread di Abdi-Ranaldo sulle coppie di sedute consecutive con massimo e minimo."""
    terms = []
    for a, b in zip(bars, bars[1:], strict=False):
        if None in (a.high, a.low, b.high, b.low):
            continue
        if min(a.high or 0, a.low or 0, b.high or 0, b.low or 0, a.close) <= 0:
            continue
        c = math.log(a.close)
        m0 = (math.log(a.high or 1) + math.log(a.low or 1)) / 2
        m1 = (math.log(b.high or 1) + math.log(b.low or 1)) / 2
        terms.append((c - m0) * (c - m1))
    if len(terms) < MIN_DAYS:
        return None, len(terms)
    s2 = 4 * sum(terms) / len(terms)
    return math.sqrt(max(s2, 0.0)), len(terms)


def liquidity(
    bars: list[Bar],
    eur_per_unit: float | None,
    position_eur: float | None,
    participation: float = PARTICIPATION,
) -> Liquidity:
    recent = sorted(bars, key=lambda b: b.day)[-WINDOW:]
    traded = [b for b in recent if b.volume is not None and b.volume > 0]
    notes: list[str] = []
    adv = median(b.close * (b.volume or 0) for b in traded) if len(traded) >= MIN_DAYS else None
    vol = median(b.volume or 0 for b in traded) if len(traded) >= MIN_DAYS else None
    if adv is None:
        notes.append(f"volumi disponibili solo per {len(traded)} sedute su {len(recent)}")
    adv_eur = adv * eur_per_unit if adv is not None and eur_per_unit is not None else None
    if adv is not None and eur_per_unit is None:
        notes.append("cambio in euro non disponibile")
    spread, pairs = spread_estimate(recent)
    days = None
    if adv_eur and position_eur is not None:
        days = position_eur / (participation * adv_eur)
    level = "non_misurabile"
    if days is not None:
        level = "alta" if days <= EASY_DAYS else ("media" if days <= HARD_DAYS else "bassa")
        if spread is not None and spread >= WIDE_SPREAD and level == "alta":
            level = "media"
            notes.append("spread stimato ampio: il costo di uscita pesa anche se i volumi bastano")
    zero = sum(1 for b in recent if b.volume is not None and b.volume == 0)
    return Liquidity(
        sessions=len(recent),
        sessions_with_volume=len(traded),
        zero_volume_share=zero / len(recent) if recent else 0.0,
        adv_local=adv,
        adv_eur=adv_eur,
        volume_median=vol,
        spread=spread,
        spread_pairs=pairs,
        position_eur=position_eur,
        days_to_sell=days,
        level=level,
        notes=notes,
    )
