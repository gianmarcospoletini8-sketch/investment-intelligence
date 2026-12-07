"""Strategie disponibili nel backtest (ADR 0016).

Una strategia e' una funzione pura: riceve la vista as-of di T e i parametri, restituisce i
pesi desiderati (frazioni del patrimonio, somma al massimo 1: il resto resta liquido)
oppure ``None`` per non fare nulla a quella data. Non vede altro.

Le strategie usano solo prezzi: le strategie sui fondamentali passeranno dallo screener
(Fase 3.5), che applica regole scritte con la stessa vista as-of.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import numpy as np

from iip.dal.models import PriceAdjustment
from iip.engines.backtest.data import MarketView
from iip.engines.series.returns import ReturnKind
from iip.engines.technical.indicators import sma

TRADING_MONTH = 21
TRADING_YEAR = 252
# Quota minima di rendimenti utilizzabili nella finestra di una misura.
MIN_WINDOW_COVERAGE = 0.8

Weights = dict[str, float]


@dataclass(frozen=True)
class Param:
    default: float
    low: float
    high: float
    integer: bool = True
    description: str = ""


@dataclass(frozen=True)
class Strategy:
    name: str
    description: str
    params: dict[str, Param]
    fn: Callable[[MarketView, dict[str, float]], Weights | None]
    lookback_days: Callable[[dict[str, float]], int]  # giorni di calendario di storia

    def resolve(self, given: dict[str, Any]) -> dict[str, float]:
        """Parametri completi e validati: un nome sconosciuto o fuori intervallo blocca."""
        unknown = set(given) - set(self.params)
        if unknown:
            raise ValueError(f"parametri sconosciuti per {self.name}: {sorted(unknown)}")
        out: dict[str, float] = {}
        for k, p in self.params.items():
            v = given.get(k, p.default)
            if not isinstance(v, int | float) or isinstance(v, bool):
                raise ValueError(f"{k}: serve un numero, ricevuto {v!r}")
            if p.integer and float(v) != int(v):
                raise ValueError(f"{k}: serve un intero, ricevuto {v}")
            if not p.low <= v <= p.high:
                raise ValueError(f"{k}: {v} fuori dall'intervallo [{p.low}, {p.high}]")
            out[k] = float(v)
        return out


def _equal(names: list[str]) -> Weights:
    return {n: 1 / len(names) for n in names} if names else {}


def _tradable(view: MarketView) -> list[str]:
    """Titoli dell'universo con una serie valida e un prezzo di T o della seduta prima."""
    out = []
    for inst in view.universe:
        s = view.series(inst)
        if s is not None and (view.date - s.end).days <= 4:
            out.append(inst)
    return out


def _levels(view: MarketView, inst: str) -> list[tuple[Any, float]]:
    s = view.series(inst)
    return [] if s is None else s.levels(ReturnKind.TOTAL)


def equal_weight(view: MarketView, p: dict[str, float]) -> Weights | None:
    return _equal(_tradable(view))


def buy_and_hold(view: MarketView, p: dict[str, float]) -> Weights | None:
    """Pesi uguali alla prima data con titoli negoziabili, poi nessuna operazione
    (``_prima_data`` = 1 finche' il motore non ha ricevuto pesi non vuoti)."""
    if p.get("_prima_data", 0.0) != 1.0:
        return None
    return _equal(_tradable(view))


def momentum(view: MarketView, p: dict[str, float]) -> Weights | None:
    """Rendimento totale da ``lookback_mesi`` a ``salta_mesi`` mesi fa (Jegadeesh e Titman
    1993; 12-1 escludendo l'ultimo mese per l'inversione di breve). Si comprano i migliori
    ``numero_titoli``, a pesi uguali."""
    back = int(p["lookback_mesi"]) * TRADING_MONTH
    skip = int(p["salta_mesi"]) * TRADING_MONTH
    scores: list[tuple[float, str]] = []
    for inst in _tradable(view):
        lv = _levels(view, inst)
        if len(lv) <= back:
            continue
        start, end = lv[-1 - back][1], lv[-1 - skip][1]
        scores.append((end / start - 1, inst))
    scores.sort(key=lambda x: (-x[0], x[1]))
    return _equal([i for _, i in scores[: int(p["numero_titoli"])]])


def low_volatility(view: MarketView, p: dict[str, float]) -> Weights | None:
    """Volatilita' dei rendimenti totali giornalieri su ``giorni`` sedute; si comprano i
    ``numero_titoli`` meno volatili (Ang e altri 2006; Blitz e van Vliet 2007)."""
    n = int(p["giorni"])
    scores: list[tuple[float, str]] = []
    for inst in _tradable(view):
        s = view.series(inst)
        assert s is not None
        rets = [r for d, r in s.returns(ReturnKind.TOTAL) if (view.date - d).days <= n * 1.5]
        rets = rets[-n:]
        if len(rets) < MIN_WINDOW_COVERAGE * n:
            continue
        scores.append((float(np.std(np.log1p(rets), ddof=1)), inst))
    scores.sort(key=lambda x: (x[0], x[1]))
    return _equal([i for _, i in scores[: int(p["numero_titoli"])]])


def trend_sma(view: MarketView, p: dict[str, float]) -> Weights | None:
    """Ogni titolo pesa 1/N se il prezzo (rettificato per gli split) e' sopra la sua media
    a ``giorni`` sedute, altrimenti la sua quota resta liquida (Faber 2007)."""
    n = int(p["giorni"])
    names = _tradable(view)
    if not names:
        return {}
    w = 1 / len(names)
    out: Weights = {}
    for inst in names:
        s = view.series(inst)
        assert s is not None
        kind = (
            ReturnKind.TOTAL if s.adjustment is PriceAdjustment.SPLIT_DIVIDEND else ReturnKind.PRICE
        )
        closes = [v for _, v in s.levels(kind)]
        if len(closes) < n:
            continue
        avg = sma(closes, n)[-1]
        if not math.isnan(avg) and closes[-1] > avg:
            out[inst] = w
    return out


def _months(p: dict[str, float]) -> int:
    return int(p["lookback_mesi"] * 31 + 15)


STRATEGIES: dict[str, Strategy] = {
    s.name: s
    for s in (
        Strategy(
            "pesi_uguali",
            "Tutti i titoli dell'universo a pesi uguali, ribilanciati.",
            {},
            equal_weight,
            lambda p: 14,
        ),
        Strategy(
            "compra_e_tieni",
            "Pesi uguali alla prima data, poi nessuna operazione (usata per il benchmark).",
            {},
            buy_and_hold,
            lambda p: 14,
        ),
        Strategy(
            "momentum",
            "I titoli con il rendimento migliore negli ultimi mesi, escluso l'ultimo.",
            {
                "lookback_mesi": Param(12, 2, 24, description="mesi di storia del segnale"),
                "salta_mesi": Param(1, 0, 3, description="mesi recenti esclusi"),
                "numero_titoli": Param(5, 1, 200, description="titoli in portafoglio"),
            },
            momentum,
            _months,
        ),
        Strategy(
            "bassa_volatilita",
            "I titoli meno volatili nell'ultimo periodo.",
            {
                "giorni": Param(252, 20, 756, description="sedute della misura"),
                "numero_titoli": Param(5, 1, 200, description="titoli in portafoglio"),
            },
            low_volatility,
            lambda p: int(p["giorni"] * 1.5 + 15),
        ),
        Strategy(
            "trend_sma",
            "Ogni titolo in portafoglio solo se sopra la sua media mobile.",
            {"giorni": Param(200, 20, 400, description="sedute della media mobile")},
            trend_sma,
            lambda p: int(p["giorni"] * 1.5 + 15),
        ),
    )
}
