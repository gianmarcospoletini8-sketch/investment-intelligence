"""Portafoglio di 10.000 euro che segue un segnale di acquisto (ADR 0031, simulazione).

Regole, uguali per ogni segnale:

- si parte con il capitale tutto in liquidita' (che non rende nulla);
- a ogni fine mese, per ogni titolo con il segnale attivo, si compra una quota pari al
  2,5% del valore del portafoglio (un quarto della posizione massima), finche' il titolo
  pesa al massimo il 10% e finche' c'e' liquidita';
- ogni acquisto si rivende dopo 12 mesi (l'orizzonte misurato dalla taratura);
- gli ordini decisi a fine mese si eseguono alla seduta successiva (livello di qualche
  giorno dopo): niente acquisti al prezzo gia' visto;
- costi: commissione 0,10% con minimo 2,50 euro per ordine (le regole del backtest);
- tutto in euro con il cambio BCE del giorno; dividendi reinvestiti (rendimento totale).

Confronti: gli indici di riferimento (S&P 500 e FTSE All-World tramite i loro ETF), ognuno
comprato all'inizio e tenuto, e la watchlist a pesi uguali comprata all'inizio con i titoli
disponibili e tenuta.

Funzioni pure: i livelli in euro arrivano gia' calcolati.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from datetime import date

from pydantic import BaseModel, ConfigDict

SIM_VERSION = "1.0"
TRANCHE = 0.025
MAX_WEIGHT = 0.10
HOLD_MONTHS = 12
COMMISSION_RATE = 0.001
COMMISSION_MIN = 2.5

# titolo -> data di fine mese -> livello di rendimento totale in euro alla seduta
# successiva (prezzo di esecuzione) e al fine mese (valutazione)
EurLevels = Mapping[str, Mapping[date, float]]


class SimPoint(BaseModel):
    model_config = ConfigDict(frozen=True)

    as_of: date
    value: float
    cash_share: float


class SimResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    key: str
    label: str
    start_value: float
    end_value: float
    total_return: float
    annual_return: float | None
    max_drawdown: float
    trades: int
    costs_eur: float
    avg_cash_share: float
    points: list[SimPoint]


def _fee(amount: float) -> float:
    return max(COMMISSION_MIN, amount * COMMISSION_RATE) if amount > 0 else 0.0


def _stats(points: Sequence[SimPoint]) -> tuple[float, float | None, float]:
    first, last = points[0].value, points[-1].value
    total = last / first - 1
    years = (points[-1].as_of - points[0].as_of).days / 365.25
    annual = (last / first) ** (1 / years) - 1 if years > 0.5 and last > 0 else None
    peak, mdd = -math.inf, 0.0
    for p in points:
        peak = max(peak, p.value)
        mdd = min(mdd, p.value / peak - 1)
    return total, annual, mdd


def _result(key: str, label: str, points: list[SimPoint], trades: int, costs: float) -> SimResult:
    total, annual, mdd = _stats(points)
    return SimResult(
        key=key,
        label=label,
        start_value=points[0].value,
        end_value=points[-1].value,
        total_return=total,
        annual_return=annual,
        max_drawdown=mdd,
        trades=trades,
        costs_eur=costs,
        avg_cash_share=sum(p.cash_share for p in points) / len(points),
        points=points,
    )


def simulate_signal(
    key: str,
    label: str,
    dates: Sequence[date],
    signals: Mapping[date, set[str]],
    exec_levels: EurLevels,
    mark_levels: EurLevels,
    capital: float = 10_000.0,
) -> SimResult:
    """``signals``: titoli con segnale attivo a ogni fine mese. ``exec_levels``: livello in
    euro alla seduta dopo la data (esecuzione); ``mark_levels``: livello al fine mese."""
    cash = capital
    lots: list[tuple[str, float, int]] = []  # (titolo, quantita' di livello, mese di acquisto)
    trades, costs = 0, 0.0
    points: list[SimPoint] = []
    last: dict[str, float] = {}  # ultimo livello di valutazione noto (buchi nei prezzi)

    def value_at(lv: EurLevels, when: date) -> float:
        total = 0.0
        for i, q, _ in lots:
            px = lv.get(i, {}).get(when) or last.get(i)
            if px:
                last[i] = px
                total += q * px
        return total

    for m, d in enumerate(dates):
        # vendite: lotti di 12 mesi (o senza prezzo di esecuzione: tenuti)
        keep = []
        for i, q, bought in lots:
            px = exec_levels.get(i, {}).get(d)
            if m - bought >= HOLD_MONTHS and px:
                amount = q * px
                fee = _fee(amount)
                cash += amount - fee
                costs += fee
                trades += 1
            else:
                keep.append((i, q, bought))
        lots = keep
        total = cash + value_at(exec_levels, d)
        for i in sorted(signals.get(d, set())):
            px = exec_levels.get(i, {}).get(d)
            if not px:
                continue
            held = sum(q * px for j, q, _ in lots if j == i)
            room = MAX_WEIGHT * total - held
            amount = min(TRANCHE * total, room, cash)
            if amount <= 0 or amount < 4 * COMMISSION_MIN:
                continue
            fee = _fee(amount)
            lots.append((i, (amount - fee) / px, m))
            cash -= amount
            costs += fee
            trades += 1
        mark = cash + value_at(mark_levels, d)
        points.append(SimPoint(as_of=d, value=mark, cash_share=cash / mark if mark else 1.0))
    return _result(key, label, points, trades, costs)


def simulate_buy_and_hold(
    key: str,
    label: str,
    dates: Sequence[date],
    weights: Mapping[str, float],
    exec_levels: EurLevels,
    mark_levels: EurLevels,
    capital: float = 10_000.0,
) -> SimResult | None:
    """Compra all'inizio con i pesi dati (solo titoli con prezzo alla prima data, pesi
    riscalati) e tiene fino alla fine."""
    if not dates:
        return None
    d0 = dates[0]
    avail = {i: w for i, w in weights.items() if exec_levels.get(i, {}).get(d0) and w > 0}
    if not avail:
        return None
    tot_w = sum(avail.values())
    qty: dict[str, float] = {}
    costs = 0.0
    for i, w in avail.items():
        amount = capital * w / tot_w
        fee = _fee(amount)
        qty[i] = (amount - fee) / exec_levels[i][d0]
        costs += fee
    points = []
    last: dict[str, float] = {}
    for d in dates:
        v = 0.0
        for i, q in qty.items():
            lv = mark_levels.get(i, {}).get(d) or last.get(i)
            if lv:
                last[i] = lv
                v += q * lv
        points.append(SimPoint(as_of=d, value=v, cash_share=0.0))
    return _result(key, label, points, len(qty), costs)
