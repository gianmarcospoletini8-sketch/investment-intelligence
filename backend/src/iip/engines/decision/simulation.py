"""Portafoglio di 10.000 euro che segue un segnale di acquisto (ADR 0031, simulazione).

Regole, uguali per ogni segnale:

- si parte con il capitale tutto in liquidita' (che non rende nulla) oppure, nella variante
  "con l'indice", tutto in un ETF di base: i soldi non usati restano investiti;
- a ogni fine mese, per ogni titolo con il segnale attivo, si compra una quota pari al
  2,5% del valore del portafoglio (un quarto della posizione massima), finche' il titolo
  pesa al massimo il 10% e finche' c'e' liquidita';
- si vende con una di quattro regole, a confronto: dopo 12 mesi (l'orizzonte della
  taratura), quando il segnale di acquisto si spegne (con un margine), quando il prezzo supera
  il valore Bull del DCF, o a -25% dal massimo raggiunto dopo l'acquisto;
- gli ordini decisi a fine mese si eseguono alla seduta successiva (livello di qualche
  giorno dopo): niente acquisti al prezzo gia' visto;
- costi: commissione 0,10% con minimo 2,50 euro per ordine (le regole del backtest);
- tutto in euro con il cambio BCE del giorno; dividendi reinvestiti (rendimento totale);
- con le imposte italiane (``taxes=True``, ADR 0042): 26% a ogni vendita in guadagno, con
  le regole del regime amministrato. Guadagni dei titoli compensabili con le minusvalenze
  dello zainetto (entro il 31 dicembre del quarto anno dopo); guadagni degli ETF tassati
  per intero (redditi di capitale), perdite degli ETF nello zainetto. Bollo 0,2% l'anno
  sul valore di titoli ed ETF, un dodicesimo a ogni fine mese, pagato con la liquidita' o,
  se non basta, con una piccola parte di ogni posizione. Ogni punto della curva e' il
  **valore netto se si vendesse tutto quel giorno** (tolta l'imposta sui guadagni non
  ancora realizzati): cosi' una strategia che vende spesso paga subito, chi tiene a lungo
  rinvia, e il confronto con l'indice comprato e tenuto e' alla pari. I dividendi restano
  lordi (rendimento totale): le ritenute sono un passo successivo della checklist.

Confronti: gli indici di riferimento (S&P 500 e FTSE All-World tramite i loro ETF), ognuno
comprato all'inizio e tenuto, e la watchlist a pesi uguali comprata all'inizio con i titoli
disponibili e tenuta.

Funzioni pure: i livelli in euro arrivano gia' calcolati.
"""

from __future__ import annotations

import math
import statistics
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from enum import StrEnum

from pydantic import BaseModel, ConfigDict

SIM_VERSION = "2.5"  # 2.5: posizioni nuove sotto la banda comprate comunque (ADR 0100)
# 2.4: imposte italiane e bollo (ADR 0042)
# 2.3: strategie a pesi (ADR 0033), uscita dei non quotati
# 2.2: rendimento nelle due meta' del periodo
# 2.1: soldi non usati in ETF (fisso o a rotazione)
# 2.0: regole di vendita a confronto
TRANCHE = 0.025
MAX_WEIGHT = 0.10
HOLD_MONTHS = 12
COMMISSION_RATE = 0.001
COMMISSION_MIN = 2.5
TAX_RATE = 0.26
STAMP_DUTY = 0.002  # l'anno, sul valore di titoli ed ETF
CARRY_YEARS = 4  # minusvalenze usabili fino al 31 dicembre del quarto anno successivo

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
    core: str | None = None  # ETF o regola dei soldi non usati (None = liquidita')
    core_switches: int = 0  # operazioni sugli ETF dei soldi non usati
    # rendimento annualizzato nella prima e nella seconda meta' del periodo (tenuta nel tempo)
    half_returns: list[float | None] = []
    # imposte italiane (ADR 0042): None = simulazione al lordo
    taxes_eur: float | None = None  # imposte pagate sulle vendite
    stamp_eur: float | None = None  # bollo pagato
    exit_tax_eur: float | None = None  # imposta se si vendesse tutto alla fine (gia' tolta)


@dataclass
class _Loss:
    year: int
    amount: float


class _Taxes:
    """Imposte italiane del regime amministrato (ADR 0042). Spento: tutto a zero."""

    def __init__(self, on: bool) -> None:
        self.on = on
        self.bag: list[_Loss] = []
        self.paid = 0.0
        self.stamp = 0.0

    def _alive(self, d: date) -> list[_Loss]:
        self.bag = [x for x in self.bag if x.year + CARRY_YEARS >= d.year and x.amount > 1e-9]
        return self.bag

    def stock(self, gain: float, d: date) -> float:
        """Vendita di un titolo: plusvalenza (redditi diversi) compensabile."""
        if not self.on:
            return 0.0
        bag = self._alive(d)
        if gain < 0:
            bag.append(_Loss(d.year, -gain))
            return 0.0
        for x in bag:  # prima le minusvalenze piu' vecchie
            used = min(x.amount, gain)
            x.amount -= used
            gain -= used
        tax = gain * TAX_RATE
        self.paid += tax
        return tax

    def etf(self, gain: float, d: date) -> float:
        """Vendita di un ETF: guadagno tassato per intero, perdita nello zainetto."""
        if not self.on:
            return 0.0
        if gain < 0:
            self._alive(d).append(_Loss(d.year, -gain))
            return 0.0
        tax = gain * TAX_RATE
        self.paid += tax
        return tax

    def latent(self, stock_gains: Sequence[float], etf_gains: Sequence[float], d: date) -> float:
        """Imposta se si vendesse tutto il giorno ``d`` (non cambia lo zainetto)."""
        if not self.on:
            return 0.0
        diversi = sum(stock_gains) + sum(g for g in etf_gains if g < 0)
        available = sum(x.amount for x in self._alive(d))
        taxable = max(0.0, diversi - available)
        return TAX_RATE * (sum(g for g in etf_gains if g > 0) + taxable)

    def stamp_due(self, value: float) -> float:
        if not self.on or value <= 0:
            return 0.0
        due = value * STAMP_DUTY / 12
        self.stamp += due
        return due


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


def _halves(points: Sequence[SimPoint]) -> list[float | None]:
    """Rendimento annualizzato nelle due meta' (il punto centrale chiude la prima e apre la
    seconda)."""
    if len(points) < 3:
        return []
    mid = (len(points) - 1) // 2
    return [_stats(points[: mid + 1])[1], _stats(points[mid:])[1]]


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
        half_returns=_halves(points),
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


CoreSpec = str | Mapping[date, Mapping[str, float]] | None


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
    core: CoreSpec = None,
    core_name: str | None = None,
    cash_rate: Mapping[date, float] | None = None,
    band: float = 0.05,
    taxes: bool = False,
    etfs: frozenset[str] | set[str] = frozenset(),
) -> SimResult:
    """``signals``: titoli con segnale di acquisto a ogni fine mese. ``exits``: titoli da
    vendere a quella data (regole "segnale spento" e "sopra il Bull"). ``exec_levels``:
    livello in euro alla seduta dopo la data (esecuzione); ``mark_levels``: al fine mese.

    Soldi non usati dai titoli (``core``): None = liquidita'; un ETF = sempre in quello; un
    calendario {data: {ETF: peso}} = pesi del modello (il resto in liquidita'). Per comprare
    un titolo si vendono gli ETF in proporzione; i soldi delle vendite tornano negli ETF al
    ribilanciamento, che scambia un ETF solo se si scosta di piu' di ``band`` dal suo peso.
    ``cash_rate``: rendimento annuo della liquidita' a ogni data (None = zero).
    ``taxes``: imposte italiane e bollo (vedi sopra); la liquidita' non paga il bollo.
    ``etfs``: strumenti tassati come ETF; gli altri (anche i titoli scelti dalle strategie
    a pesi) come azioni."""
    exits = exits or {}
    cash_rate = cash_rate or {}
    cash = capital
    units: dict[str, float] = {}  # quote degli ETF di base
    basis: dict[str, float] = {}  # costo fiscale delle quote degli ETF (con commissioni)
    tax = _Taxes(taxes)
    last: dict[str, float] = {}  # ultimo livello di valutazione noto (buchi nei prezzi)
    # (titolo, quantita' di livello, mese di acquisto, costo fiscale con commissione)
    lots: list[tuple[str, float, int, float]] = []
    trades, costs, core_trades = 0, 0.0, 0
    held_months: list[int] = []
    points: list[SimPoint] = []
    peak: dict[str, float] = {}  # massimo a fine mese da quando il titolo e' in portafoglio
    plan_dates = sorted(core) if isinstance(core, Mapping) else []
    last_any = max((max(lv) for lv in exec_levels.values() if lv), default=None)

    def targets(when: date) -> dict[str, float]:
        if core is None:
            return {}
        if isinstance(core, str):
            return {core: 1.0}
        past = [x for x in plan_dates if x <= when]
        return dict(core[past[-1]]) if past else {}

    def px_of(lv: EurLevels, i: str, when: date) -> float | None:
        px = lv.get(i, {}).get(when) or last.get(i)
        if lv.get(i, {}).get(when):
            last[i] = lv[i][when]
        return px

    def value_at(lv: EurLevels, when: date) -> float:
        total = 0.0
        for i, q, _, _ in lots:
            px = px_of(lv, i, when)
            if px:
                total += q * px
        return total

    def core_value(lv: EurLevels, when: date) -> float:
        return sum(q * (px_of(lv, e, when) or 0.0) for e, q in units.items())

    def ended_at(e: str, when: date) -> bool:
        """Serie finita prima di ``when`` mentre altre continuano (non piu' quotato)."""
        lv = exec_levels.get(e)
        if not lv or last_any is None:
            return False
        return max(lv) < min(when, last_any)

    def trade_core(e: str, amount: float, px: float, day: date) -> None:
        """amount > 0 compra, < 0 vende (lordo), con la commissione e l'imposta."""
        nonlocal cash, costs, core_trades
        fee = _fee(abs(amount))
        if amount > 0:
            units[e] = units.get(e, 0.0) + (amount - fee) / px
            basis[e] = basis.get(e, 0.0) + amount
            cash -= amount
        else:
            share = min(1.0, -amount / px / units[e])
            sold_basis = basis.get(e, 0.0) * share
            basis[e] = basis.get(e, 0.0) - sold_basis
            units[e] = units.get(e, 0.0) + amount / px
            cash += -amount - fee
            gain = -amount - fee - sold_basis
            cash -= tax.etf(gain, day) if e in etfs else tax.stock(gain, day)
            if units[e] <= 1e-12:
                del units[e]
                basis.pop(e, None)
        costs += fee
        core_trades += 1

    prev: date | None = None
    for m, d in enumerate(dates):
        if prev is not None and cash > 0 and cash_rate.get(prev) is not None:
            months = max(1, round((d - prev).days / 30.44))
            cash *= (1 + cash_rate[prev]) ** (months / 12)
        prev = d
        # vendite (senza prezzo di esecuzione il lotto resta in portafoglio)
        to_sell: set[str] = set()
        if exit_rule in (ExitRule.SIGNAL_OFF, ExitRule.ABOVE_BULL):
            to_sell = set(exits.get(d, set()))
        elif exit_rule is ExitRule.TRAILING:
            for i in {j for j, _, _, _ in lots}:
                mk = mark_levels.get(i, {}).get(d)
                if mk:
                    peak[i] = max(peak.get(i, mk), mk)
                    if mk <= (1 - TRAILING_STOP) * peak[i]:
                        to_sell.add(i)
        keep = []
        for i, q, bought, cost in lots:
            px = exec_levels.get(i, {}).get(d)
            due = m - bought >= HOLD_MONTHS if exit_rule is ExitRule.FIXED else i in to_sell
            if due and px:
                amount = q * px
                fee = _fee(amount)
                cash += amount - fee
                cash -= tax.stock(amount - fee - cost, d)
                costs += fee
                trades += 1
                held_months.append(m - bought)
            else:
                keep.append((i, q, bought, cost))
        lots = keep
        for i in list(peak):
            if all(j != i for j, _, _, _ in lots):
                del peak[i]
        cx = {e: exec_levels.get(e, {}).get(d) for e in units}
        sellable = sum(q * (cx[e] or 0.0) for e, q in units.items())
        total = cash + value_at(exec_levels, d) + core_value(exec_levels, d)
        for i in sorted(signals.get(d, set()) - to_sell):
            px = exec_levels.get(i, {}).get(d)
            if not px:
                continue
            held = sum(q * px for j, q, _, _ in lots if j == i)
            room = MAX_WEIGHT * total - held
            amount = min(TRANCHE * total, room, cash + sellable)
            if amount <= 0 or amount < 4 * COMMISSION_MIN:
                continue
            if amount > cash and sellable > 0:  # vendo ETF in proporzione
                need = amount - cash
                for e in list(units):
                    ex = cx.get(e)
                    if ex:
                        part = units[e] * ex / sellable
                        gross = min(units[e] * ex, part * (need + 2 * _fee(need)))
                        if gross > 0:
                            trade_core(e, -gross, ex, d)
                sellable = sum(q * (cx.get(e) or 0.0) for e, q in units.items())
                amount = min(amount, cash)
                if amount < 4 * COMMISSION_MIN:
                    continue
            fee = _fee(amount)
            lots.append((i, (amount - fee) / px, m, amount))
            cash -= amount
            costs += fee
            trades += 1
            mk = mark_levels.get(i, {}).get(d)
            if mk:
                peak.setdefault(i, mk)
        # ribilanciamento dei soldi non usati verso i pesi del giorno
        tw = targets(d)
        if core is not None:
            idle = cash + core_value(exec_levels, d)
            gaps = {}
            for e in set(tw) | set(units):
                px = exec_levels.get(e, {}).get(d)
                if not px and e in units and ended_at(e, d):
                    # non piu' quotato: si incassa all'ultimo prezzo (acquisizione o
                    # fallimento); la quota resta in liquidita' fino al prossimo ribilanciamento
                    px = exec_levels[e][max(exec_levels[e])]
                    tw.pop(e, None)
                if not px:
                    continue
                now = units.get(e, 0.0) * px
                diff = tw.get(e, 0.0) * idle - now
                # entrate e uscite sempre; la banda vale solo per ridimensionare (con 40
                # titoli al 30% ogni peso e' 0,75%, sotto la banda: non si comprava nulla)
                target = tw.get(e, 0.0)
                if (
                    abs(diff) > band * idle
                    or (target == 0 and now > 0)
                    or (target > 0 and now == 0)
                ):
                    gaps[e] = (diff, px)
            for e, (diff, px) in sorted(gaps.items(), key=lambda kv: kv[1][0]):  # prima vendite
                if diff < 0:
                    trade_core(e, diff, px, d)
                elif min(diff, cash) >= 4 * COMMISSION_MIN:
                    trade_core(e, min(diff, cash), px, d)
        if tax.on:  # bollo del mese: dalla liquidita', il resto da ogni posizione
            invested = value_at(mark_levels, d) + core_value(mark_levels, d)
            stamp = tax.stamp_due(invested)
            from_cash = min(stamp, max(cash, 0.0))
            cash -= from_cash
            if stamp > from_cash and invested > 0:
                keep_share = 1 - (stamp - from_cash) / invested
                lots = [(i, q * keep_share, b, c * keep_share) for i, q, b, c in lots]
                for e in units:
                    units[e] *= keep_share
                    basis[e] = basis.get(e, 0.0) * keep_share
        idle_mark = cash + core_value(mark_levels, d)
        mark = idle_mark + value_at(mark_levels, d)
        latent = 0.0
        if tax.on:
            stock_gains = [
                q * px - _fee(q * px) - c for i, q, _, c in lots if (px := px_of(mark_levels, i, d))
            ]
            etf_gains: list[float] = []
            for e, q in units.items():
                epx = px_of(mark_levels, e, d)
                if epx:
                    g = q * epx - _fee(q * epx) - basis.get(e, 0.0)
                    (etf_gains if e in etfs else stock_gains).append(g)
            latent = tax.latent(stock_gains, etf_gains, d)
        mark -= latent
        points.append(SimPoint(as_of=d, value=mark, cash_share=idle_mark / mark if mark else 1.0))
    held_months += [len(dates) - 1 - b for _, _, b, _ in lots]  # ancora aperti alla fine
    res = _result(key, label, points, trades, costs)
    if tax.on:
        res = res.model_copy(
            update={"taxes_eur": tax.paid, "stamp_eur": tax.stamp, "exit_tax_eur": latent}
        )
    return res.model_copy(
        update={
            "buy_signal": buy_signal,
            "exit_rule": exit_rule.value if buy_signal else None,
            "avg_hold_months": statistics.fmean(held_months) if held_months else None,
            "core": core_name or (core if isinstance(core, str) else None),
            "core_switches": core_trades,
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
    taxes: bool = False,
    etfs: frozenset[str] | set[str] = frozenset(),
) -> SimResult | None:
    """Compra all'inizio con i pesi dati (solo titoli con prezzo alla prima data, pesi
    riscalati) e tiene fino alla fine. Con ``taxes``: bollo e valore netto se si vendesse
    tutto (``etfs``: strumenti tassati come ETF, gli altri come titoli)."""
    if not dates:
        return None
    d0 = dates[0]
    avail = {i: w for i, w in weights.items() if exec_levels.get(i, {}).get(d0) and w > 0}
    if not avail:
        return None
    tot_w = sum(avail.values())
    qty: dict[str, float] = {}
    cost: dict[str, float] = {}
    costs = 0.0
    tax = _Taxes(taxes)
    for i, w in avail.items():
        amount = capital * w / tot_w
        fee = _fee(amount)
        qty[i] = (amount - fee) / exec_levels[i][d0]
        cost[i] = amount
        costs += fee
    points = []
    last: dict[str, float] = {}
    latent = 0.0
    for d in dates:
        v = 0.0
        value: dict[str, float] = {}
        for i, q in qty.items():
            lv = mark_levels.get(i, {}).get(d) or last.get(i)
            if lv:
                last[i] = lv
                value[i] = q * lv
                v += q * lv
        if tax.on and v > 0:
            keep_share = 1 - tax.stamp_due(v) / v  # bollo pagato vendendo un po' di tutto
            for i in qty:
                qty[i] *= keep_share
                cost[i] *= keep_share
                value[i] = value.get(i, 0.0) * keep_share
            v *= keep_share
            gains = {i: x - _fee(x) - cost[i] for i, x in value.items()}
            latent = tax.latent(
                [g for i, g in gains.items() if i not in etfs],
                [g for i, g in gains.items() if i in etfs],
                d,
            )
            v -= latent
        points.append(SimPoint(as_of=d, value=v, cash_share=0.0))
    res = _result(key, label, points, len(qty), costs)
    if tax.on:
        res = res.model_copy(
            update={"taxes_eur": 0.0, "stamp_eur": tax.stamp, "exit_tax_eur": latent}
        )
    return res
