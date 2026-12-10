"""Portafoglio di 10.000 euro che segue un segnale di acquisto (ADR 0031, simulazione).

Regole, uguali per ogni segnale:

- si parte con il capitale tutto in liquidita' (che non rende nulla);
- a ogni fine mese, per ogni titolo con il segnale attivo, si compra una quota pari al
  2,5% del valore del portafoglio (un quarto della posizione massima), finche' il titolo
  pesa al massimo il 10% e finche' c'e' liquidita';
- si vende con una di quattro regole, a confronto: dopo 12 mesi (l'orizzonte della
  taratura), quando il segnale di acquisto si spegne (con un margine), quando il prezzo supera
  il valore Bull del DCF, o a -25% dal massimo raggiunto dopo l'acquisto;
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
import statistics
from collections.abc import Mapping, Sequence
from datetime import date
from enum import StrEnum

from pydantic import BaseModel, ConfigDict

SIM_VERSION = "2.0"  # 2.0: regole di vendita a confronto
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
    buy_signal: str | None = None  # None = riferimento (indice o pesi uguali)
    exit_rule: str | None = None
    avg_hold_months: float | None = None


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


class ExitRule(StrEnum):
    FIXED = "12_mesi"
    SIGNAL_OFF = "segnale_spento"
    ABOVE_BULL = "sopra_bull"
    TRAILING = "protezione"


EXIT_LABELS = {
    ExitRule.FIXED: "Vendita dopo 12 mesi",
    ExitRule.SIGNAL_OFF: "Vendita quando il segnale si spegne",
    ExitRule.ABOVE_BULL: "Vendita sopra il valore Bull",
    ExitRule.TRAILING: "Vendita a -25% dal massimo",
}
TRAILING_STOP = 0.25  # calo dal massimo (a fine mese) raggiunto dopo il primo acquisto


def simulate_signal(
    key: str,
    label: str,
    dates: Sequence[date],
    signals: Mapping[date, set[str]],
    exec_levels: EurLevels,
    mark_levels: EurLevels,
    capital: float = 10_000.0,
    exit_rule: ExitRule = ExitRule.FIXED,
    exits: Mapping[date, set[str]] | None = None,
    buy_signal: str | None = None,
) -> SimResult:
    """``signals``: titoli con segnale di acquisto a ogni fine mese. ``exits``: titoli da
    vendere a quella data (regole "segnale spento" e "sopra il Bull"). ``exec_levels``:
    livello in euro alla seduta dopo la data (esecuzione); ``mark_levels``: al fine mese."""
    exits = exits or {}
    cash = capital
    lots: list[tuple[str, float, int]] = []  # (titolo, quantita' di livello, mese di acquisto)
    trades, costs = 0, 0.0
    held_months: list[int] = []
    points: list[SimPoint] = []
    last: dict[str, float] = {}  # ultimo livello di valutazione noto (buchi nei prezzi)
    peak: dict[str, float] = {}  # massimo a fine mese da quando il titolo e' in portafoglio

    def value_at(lv: EurLevels, when: date) -> float:
        total = 0.0
        for i, q, _ in lots:
            px = lv.get(i, {}).get(when) or last.get(i)
            if px:
                last[i] = px
                total += q * px
        return total

    for m, d in enumerate(dates):
        # vendite (senza prezzo di esecuzione il lotto resta in portafoglio)
        to_sell: set[str] = set()
        if exit_rule in (ExitRule.SIGNAL_OFF, ExitRule.ABOVE_BULL):
            to_sell = set(exits.get(d, set()))
        elif exit_rule is ExitRule.TRAILING:
            for i in {j for j, _, _ in lots}:
                mk = mark_levels.get(i, {}).get(d)
                if mk:
                    peak[i] = max(peak.get(i, mk), mk)
                    if mk <= (1 - TRAILING_STOP) * peak[i]:
                        to_sell.add(i)
        keep = []
        for i, q, bought in lots:
            px = exec_levels.get(i, {}).get(d)
            due = m - bought >= HOLD_MONTHS if exit_rule is ExitRule.FIXED else i in to_sell
            if due and px:
                amount = q * px
                fee = _fee(amount)
                cash += amount - fee
                costs += fee
                trades += 1
                held_months.append(m - bought)
            else:
                keep.append((i, q, bought))
        lots = keep
        for i in list(peak):
            if all(j != i for j, _, _ in lots):
                del peak[i]
        total = cash + value_at(exec_levels, d)
        for i in sorted(signals.get(d, set()) - to_sell):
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
            mk = mark_levels.get(i, {}).get(d)
            if mk:
                peak.setdefault(i, mk)
        mark = cash + value_at(mark_levels, d)
        points.append(SimPoint(as_of=d, value=mark, cash_share=cash / mark if mark else 1.0))
    held_months += [len(dates) - 1 - b for _, _, b in lots]  # ancora aperti alla fine
    res = _result(key, label, points, trades, costs)
    return res.model_copy(
        update={
            "buy_signal": buy_signal,
            "exit_rule": exit_rule.value,
            "avg_hold_months": statistics.fmean(held_months) if held_months else None,
        }
    )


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
