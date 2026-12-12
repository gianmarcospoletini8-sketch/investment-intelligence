"""Strategie alternative ai segnali di acquisto, per provare a battere l'indice (ADR 0033).

Regole fissate prima di guardare i risultati (nessun parametro scelto sul passato); usano
solo i livelli di fine mese fino alla data della scelta e, per i titoli, solo quelli che a
quella data erano nell'S&P 500 (universo storico, ADR 0032):

1. ``momentum``: a fine marzo, giugno, settembre e dicembre si tengono, a pesi uguali, i 20
   titoli con l'andamento 12-1 piu' alto (livello di un mese fa / livello di 12 mesi fa - 1),
   l'anomalia piu' documentata nella letteratura (Jegadeesh-Titman 1993; Asness, Moskowitz,
   Pedersen 2013);
2. ``qualita_momentum``: come sopra, ma solo fra i titoli con il punteggio di qualita' della
   scheda (ROIC rispetto al costo del capitale, stabilita') nella meta' alta quel giorno;
3. ``rotazione_etf``: ogni mese i 3 ETF con l'andamento 12-1 piu' alto a pesi uguali; un ETF
   scelto con rendimento a 12 mesi negativo lascia la sua quota ai titoli di Stato USA
   (``IEF``), o alla liquidita' se mancano (momento assoluto, Antonacci 2014);
4. ``nucleo_*``: 70% nell'S&P 500 (``SPY``) e 30% in una delle tre strategie sopra.

L'andamento si misura anche sui 12 mesi prima del periodo simulato, cosi' la prima scelta
e' alla prima data; se una strategia non puo' ancora scegliere, i soldi restano nell'S&P 500.
Funzioni pure.
"""

from __future__ import annotations

import statistics
from collections.abc import Mapping, Sequence
from datetime import date

STRATEGY_VERSION = "1.0"
TOP_STOCKS = 20
TOP_ETFS = 3
REBALANCE_MONTHS = (3, 6, 9, 12)  # titoli: ribilanciamento trimestrale (meno commissioni)
MOMENTUM_MONTHS = 12
SKIP_MONTHS = 1
CORE_ETF = "SPY"
CORE_SHARE = 0.70
SAFE_ETF = "IEF"
# banda di ribilanciamento: con 20 titoli al 5% l'uno basta che un peso si sposti di 1 punto
BAND = 0.01

STRATEGY_LABELS = {
    "momentum": "Momentum: 20 titoli piu' forti",
    "qualita_momentum": "Qualita' + momentum",
    "rotazione_etf": "Rotazione fra gli ETF",
    "nucleo_momentum": "70% S&P 500 + 30% momentum",
    "nucleo_qualita_momentum": "70% S&P 500 + 30% qualita' + momentum",
    "nucleo_rotazione_etf": "70% S&P 500 + 30% rotazione ETF",
}

Levels = Mapping[str, Mapping[date, float]]  # strumento -> fine mese -> livello
Weights = dict[date, dict[str, float]]


def momentum(lv: Mapping[date, float], dates: Sequence[date], i: int) -> float | None:
    """Andamento 12-1 alla data ``dates[i]``: livello di un mese fa / di 12 mesi fa - 1."""
    if i < MOMENTUM_MONTHS:
        return None
    a, b = lv.get(dates[i - MOMENTUM_MONTHS]), lv.get(dates[i - SKIP_MONTHS])
    if not a or not b or a <= 0:
        return None
    return b / a - 1


def _trailing_12m(lv: Mapping[date, float], dates: Sequence[date], i: int) -> float | None:
    if i < MOMENTUM_MONTHS:
        return None
    a, b = lv.get(dates[i - MOMENTUM_MONTHS]), lv.get(dates[i])
    if not a or not b or a <= 0:
        return None
    return b / a - 1


def stock_momentum(
    dates: Sequence[date],
    members: Mapping[date, Sequence[str]],
    levels: Levels,
    quality: Mapping[date, Mapping[str, float]] | None = None,
    top: int = TOP_STOCKS,
) -> Weights:
    """Pesi a ogni data di ribilanciamento (fine trimestre; la prima data utile anche fuori
    trimestre). ``members``: titoli nell'indice a ogni data. ``quality``: punteggio di
    qualita' a ogni data; se dato, si tengono solo i titoli dalla mediana in su."""
    out: Weights = {}
    for i, d in enumerate(dates):
        if out and d.month not in REBALANCE_MONTHS:
            continue
        ranked = [
            (m, s)
            for s in members.get(d, [])
            if s in levels and (m := momentum(levels[s], dates, i)) is not None
        ]
        if quality is not None:
            q = quality.get(d, {})
            scores = [q[s] for _, s in ranked if s in q]
            if not scores:
                continue
            med = statistics.median(scores)
            ranked = [(m, s) for m, s in ranked if s in q and q[s] >= med]
        if len(ranked) < top:
            continue
        chosen = [s for _, s in sorted(ranked, key=lambda x: (-x[0], x[1]))[:top]]
        out[d] = dict.fromkeys(chosen, 1.0 / top)
    return out


def etf_rotation(
    dates: Sequence[date],
    levels: Levels,
    candidates: Sequence[str],
    safe: str = SAFE_ETF,
    top: int = TOP_ETFS,
) -> Weights:
    """Ogni mese i ``top`` ETF piu' forti (12-1); chi ha 12 mesi negativi va su ``safe``."""
    out: Weights = {}
    for i, d in enumerate(dates):
        ranked = [
            (m, e)
            for e in candidates
            if e in levels and (m := momentum(levels[e], dates, i)) is not None
        ]
        if len(ranked) < top:
            continue
        w: dict[str, float] = {}
        for _, e in sorted(ranked, key=lambda x: (-x[0], x[1]))[:top]:
            r12 = _trailing_12m(levels[e], dates, i)
            dest = e
            if r12 is None or r12 <= 0:
                dest = safe if levels.get(safe, {}).get(d) else ""
            if dest:
                w[dest] = w.get(dest, 0.0) + 1.0 / top
        out[d] = w
    return out


def core_satellite(satellite: Weights, core: str = CORE_ETF, share: float = CORE_SHARE) -> Weights:
    """``share`` sempre in ``core``, il resto con i pesi del satellite a ogni sua data."""
    out: Weights = {}
    for d, w in satellite.items():
        mixed = {k: v * (1 - share) for k, v in w.items()}
        mixed[core] = mixed.get(core, 0.0) + share
        out[d] = mixed
    return out


def from_start(weights: Weights, dates: Sequence[date], core: str = CORE_ETF) -> Weights:
    """Pesi limitati alle ``dates`` simulate; finche' la strategia non sceglie, tutto in
    ``core``."""
    keep = set(dates)
    out = {d: w for d, w in weights.items() if d in keep}
    if dates and dates[0] not in out:
        out[dates[0]] = {core: 1.0}
    return out
