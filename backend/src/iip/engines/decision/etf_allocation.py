"""Modello per i soldi non usati dai segnali: pesi fra alcuni ETF (ADR 0031, simulazione 2.1).

Regole fissate prima di guardare i risultati, nessun parametro ottimizzato sul passato:

1. punteggio di ogni ETF a fine mese, media dei ranghi (0-1) di tre parti con lo stesso peso:
   - andamento 12-1: livello di un mese fa / livello di 12 mesi fa - 1 (piu' alto = meglio);
   - sconto sulla media a 36 mesi: livello di oggi / media dei 36 fine mese - 1 (piu' basso =
     piu' conveniente);
   - volatilita' a 12 mesi dei rendimenti mensili (piu' bassa = meglio);
   una parte che non si puo' calcolare (storia corta) si salta; servono almeno 13 mesi;
2. si prendono i 3 ETF con il punteggio piu' alto;
3. pesi in proporzione inversa alla volatilita' (ognuno porta circa lo stesso rischio), al
   massimo il 60% su un ETF;
4. filtro di tendenza: un ETF scelto ma sotto la media dei suoi ultimi 10 fine mese non si
   compra: la sua quota resta in liquidita' (che rende il tasso a breve);
5. prima di avere 13 mesi di storia: tutto sul primo ETF disponibile nell'ordine dato.

Varianti (1.1), fissate prima di vedere i risultati e mostrate affiancate:

- ``modello``: le regole qui sopra;
- ``modello_senza_filtro``: le stesse senza il filtro di tendenza (regola 4);
- ``modello_forza``: forza relativa pura, i 2 ETF con l'andamento 12-1 piu' alto a pesi
  uguali, senza sconto, volatilita' ne' filtro.

Solo livelli di fine mese fino alla data della scelta: niente prezzi futuri.
"""

from __future__ import annotations

import math
import statistics
from collections.abc import Mapping, Sequence
from datetime import date
from enum import StrEnum

from pydantic import BaseModel, ConfigDict

ALLOCATION_VERSION = "1.1"  # 1.1: varianti senza filtro e forza relativa
TOP_N = 3
MAX_ETF_WEIGHT = 0.60
MOMENTUM_MONTHS = 12
SKIP_MONTHS = 1
DISCOUNT_MONTHS = 36
VOL_MONTHS = 12
TREND_MONTHS = 10
REBALANCE_BAND = 0.05  # si scambia solo se un peso si sposta di piu' di 5 punti
STRENGTH_TOP_N = 2  # variante forza relativa


class Variant(StrEnum):
    FULL = "modello"
    NO_FILTER = "modello_senza_filtro"
    STRENGTH = "modello_forza"


VARIANT_LABELS = {
    Variant.FULL: "nel modello ETF",
    Variant.NO_FILTER: "nel modello ETF senza filtro di tendenza",
    Variant.STRENGTH: "nei 2 ETF piu' forti (forza relativa)",
}

Levels = Mapping[str, Mapping[date, float]]


class EtfScore(BaseModel):
    model_config = ConfigDict(frozen=True)

    etf: str
    momentum: float | None
    discount: float | None
    volatility: float | None
    above_trend: bool | None
    score: float | None


class Allocation(BaseModel):
    model_config = ConfigDict(frozen=True)

    as_of: date
    weights: dict[str, float]  # somma <= 1; il resto e' liquidita'
    scores: list[EtfScore]
    note: str | None = None


def _hist(lv: Mapping[date, float], dates: Sequence[date], m: int, n: int) -> list[float] | None:
    """Gli ``n`` livelli di fine mese fino al mese ``m`` compreso (None se ne manca uno)."""
    if m + 1 < n:
        return None
    out = [lv.get(d) for d in dates[m + 1 - n : m + 1]]
    if any(x is None or x <= 0 for x in out):
        return None
    return [float(x) for x in out if x is not None]


def score_etf(etf: str, lv: Mapping[date, float], dates: Sequence[date], m: int) -> EtfScore:
    mom_h = _hist(lv, dates, m, MOMENTUM_MONTHS + 1)
    momentum = mom_h[-1 - SKIP_MONTHS] / mom_h[0] - 1 if mom_h else None
    disc_h = _hist(lv, dates, m, DISCOUNT_MONTHS)
    discount = disc_h[-1] / statistics.fmean(disc_h) - 1 if disc_h else None
    vol_h = _hist(lv, dates, m, VOL_MONTHS + 1)
    volatility = None
    if vol_h:
        rets = [math.log(b / a) for a, b in zip(vol_h, vol_h[1:], strict=False)]
        volatility = statistics.stdev(rets) * math.sqrt(12)
    trend_h = _hist(lv, dates, m, TREND_MONTHS)
    above = trend_h[-1] >= statistics.fmean(trend_h) if trend_h else None
    return EtfScore(
        etf=etf,
        momentum=momentum,
        discount=discount,
        volatility=volatility,
        above_trend=above,
        score=None,
    )


def _ranks(values: dict[str, float], higher_better: bool) -> dict[str, float]:
    """Rango 0-1 (1 = migliore); con un solo valore vale 0,5."""
    if len(values) == 1:
        return dict.fromkeys(values, 0.5)
    order = sorted(values, key=lambda k: values[k], reverse=not higher_better)
    n = len(order) - 1
    # pari merito: stesso rango medio
    out: dict[str, float] = {}
    for k in order:
        same = [i for i, j in enumerate(order) if values[j] == values[k]]
        out[k] = 1 - statistics.fmean(same) / n
    return out


def cap_weights(raw: dict[str, float], cap: float = MAX_ETF_WEIGHT) -> dict[str, float]:
    """Normalizza a somma 1 con un tetto per ETF, ridistribuendo l'eccesso sugli altri."""
    total = sum(raw.values())
    w = {k: v / total for k, v in raw.items()} if total > 0 else {}
    if len(w) * cap < 1:  # tetto impossibile: pesi uguali
        return {k: 1 / len(w) for k in w} if w else {}
    fixed: dict[str, float] = {}
    for _ in range(len(w)):
        over = {k for k, v in w.items() if k not in fixed and v > cap + 1e-12}
        if not over:
            break
        for k in over:
            fixed[k] = cap
        rest = {k: v for k, v in w.items() if k not in fixed}
        left = 1 - sum(fixed.values())
        tot = sum(rest.values())
        w = {**fixed, **{k: v / tot * left for k, v in rest.items()}}
    return w


def allocate(
    dates: Sequence[date],
    levels: Levels,
    candidates: Sequence[str],
    variant: Variant = Variant.FULL,
) -> dict[date, Allocation]:
    """Pesi a ogni fine mese con i soli livelli fino a quella data."""
    out: dict[date, Allocation] = {}
    for m, d in enumerate(dates):
        scores = [score_etf(c, levels.get(c, {}), dates, m) for c in candidates]
        usable = [s for s in scores if s.momentum is not None]
        if not usable:
            first = next((c for c in candidates if levels.get(c, {}).get(d)), None)
            out[d] = Allocation(
                as_of=d,
                weights={first: 1.0} if first else {},
                scores=scores,
                note="meno di 13 mesi di storia: primo ETF disponibile",
            )
            continue
        if variant is Variant.STRENGTH:
            mom = _ranks({s.etf: s.momentum for s in usable if s.momentum is not None}, True)
            ranked = sorted(
                (s.model_copy(update={"score": mom[s.etf]}) for s in usable),
                key=lambda s: (-(s.momentum or 0), candidates.index(s.etf)),
            )
            chosen = ranked[:STRENGTH_TOP_N]
            by_etf = {s.etf: s for s in ranked}
            out[d] = Allocation(
                as_of=d,
                weights={s.etf: round(1 / len(chosen), 6) for s in chosen},
                scores=[by_etf.get(s.etf, s) for s in scores],
            )
            continue
        parts = [
            _ranks({s.etf: s.momentum for s in usable if s.momentum is not None}, True),
            _ranks({s.etf: s.discount for s in usable if s.discount is not None}, False),
            _ranks({s.etf: s.volatility for s in usable if s.volatility is not None}, False),
        ]
        scored = []
        for s in usable:
            got = [p[s.etf] for p in parts if s.etf in p]
            scored.append(s.model_copy(update={"score": statistics.fmean(got)}))
        scored.sort(key=lambda s: (-(s.score or 0), candidates.index(s.etf)))
        top = scored[:TOP_N]
        raw = {s.etf: 1 / s.volatility if s.volatility else 1.0 for s in top}
        weights = cap_weights(raw)
        if variant is Variant.FULL:
            weights = {
                k: v
                for k, v in weights.items()
                if next(s for s in top if s.etf == k).above_trend is not False
            }
        by_etf = {s.etf: s for s in scored}
        out[d] = Allocation(
            as_of=d,
            weights={k: round(v, 6) for k, v in weights.items()},
            scores=[by_etf.get(s.etf, s) for s in scores],
        )
    return out
