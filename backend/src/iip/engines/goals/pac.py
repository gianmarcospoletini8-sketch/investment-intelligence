"""Piano di accumulo (PAC) sullo storico (ADR 0040). Motore puro.

Un versamento fisso ogni mese (o trimestre) compra al primo giorno di borsa dal giorno
scelto in poi, al livello a rendimento totale in euro (dividendi reinvestiti), con una
commissione per acquisto. Confronto: la stessa somma totale investita tutta il primo
giorno (unica soluzione). Imposta finale facoltativa: 26% sul guadagno (ETF, reddito di
capitale) e bollo 0,2% all'anno sul valore.

PAC con regole (``rule="cali"``, ADR 0049): si mette da parte la stessa somma ogni mese,
ma si investe di piu' dopo i cali e meno vicino ai massimi, guardando solo i prezzi gia'
visti (calo dal massimo degli ultimi 12 mesi): -20% o peggio il doppio, -10% una volta e
mezza, entro -3% dal massimo la meta'. Quello che non si investe resta da parte in
liquidita' (non rende) e conta nel valore finale; non si investe piu' di quanto messo da
parte. Stessi versamenti del PAC fisso: il confronto e' alla pari.
"""

from __future__ import annotations

import bisect
from collections.abc import Sequence
from datetime import date

from pydantic import BaseModel, ConfigDict, Field

from iip.engines.portfolio.attribution import xirr

MODEL_VERSION = "1.1"  # 1.1: PAC con regole
RULE_STEPS = ((-0.20, 2.0), (-0.10, 1.5))  # calo dal massimo a 12 mesi -> moltiplicatore
NEAR_HIGH = -0.03
NEAR_HIGH_MULT = 0.5


class PacSpec(BaseModel):
    model_config = ConfigDict(frozen=True)

    amount_eur: float = Field(gt=0)  # per versamento
    every_months: int = Field(default=1, ge=1, le=12)
    day_of_month: int = Field(default=1, ge=1, le=28)
    fee_eur: float = Field(default=0.0, ge=0)  # commissione per acquisto
    fee_pct: float = Field(default=0.0, ge=0, le=0.05)
    tax_rate: float = Field(default=0.26, ge=0, le=0.5)  # sul guadagno alla fine
    stamp_duty: float = Field(default=0.002, ge=0, le=0.01)  # annuo sul valore
    rule: str = Field(default="fisso", pattern="^(fisso|cali)$")


class PacPoint(BaseModel):
    model_config = ConfigDict(frozen=True)

    day: date
    invested: float
    value: float


class PacOutcome(BaseModel):
    model_config = ConfigDict(frozen=True)

    start: date
    end: date
    payments: int
    invested_eur: float
    value_eur: float
    fees_eur: float
    stamp_eur: float
    tax_eur: float
    net_value_eur: float  # dopo imposta finale
    irr: float | None  # rendimento annuo del denaro (tasso interno)
    max_drawdown_value: float  # calo massimo del valore del PAC
    worst_loss_vs_invested: float  # momento peggiore: valore / versato - 1
    lump_value_eur: float  # stessa somma tutta all'inizio
    lump_net_value_eur: float
    lump_irr: float | None
    rule: str = "fisso"
    cash_left_eur: float = 0.0  # messo da parte e non investito (regola "cali")
    boosted: int = 0  # acquisti maggiorati dopo un calo
    reduced: int = 0  # acquisti ridotti vicino ai massimi
    curve: list[PacPoint]
    model_version: str = MODEL_VERSION


def _schedule(days: Sequence[date], spec: PacSpec, start: date, end: date) -> list[int]:
    """Indici dei giorni di acquisto: il primo giorno di borsa dal giorno scelto in poi."""
    out: list[int] = []
    y, m = start.year, start.month
    while True:
        target = date(y, m, spec.day_of_month)
        if target < start and (y, m) == (start.year, start.month):
            target = start  # il primo mese si compra dal primo giorno disponibile
        if target > end:
            break
        if target >= start:
            i = bisect.bisect_left(days, target)
            if i < len(days) and days[i] <= end and (not out or i > out[-1]):
                out.append(i)
        m += spec.every_months
        while m > 12:
            y, m = y + 1, m - 12
    return out


def multiplier(levels: Sequence[tuple[date, float]], i: int) -> float:
    """Moltiplicatore del versamento al giorno ``i`` dal calo rispetto al massimo dei 365
    giorni precedenti (compreso il giorno stesso, gia' visto)."""
    d, lv = levels[i]
    lo = bisect.bisect_left([x for x, _ in levels], date.fromordinal(d.toordinal() - 365))
    peak = max(v for _, v in levels[lo : i + 1])
    dd = lv / peak - 1
    for threshold, mult in RULE_STEPS:
        if dd <= threshold:
            return mult
    return NEAR_HIGH_MULT if dd >= NEAR_HIGH else 1.0


def simulate_pac(
    levels: Sequence[tuple[date, float]], spec: PacSpec, start: date, end: date
) -> PacOutcome:
    """PAC tra ``start`` ed ``end`` sui livelli giornalieri in euro."""
    days = [d for d, _ in levels if start <= d <= end]
    vals = [v for d, v in levels if start <= d <= end]
    if len(days) < 2:
        raise ValueError("storico troppo corto per il periodo scelto")
    buys = set(_schedule(days, spec, start, end))
    if not buys:
        raise ValueError("nessun giorno di acquisto nel periodo")
    units = invested = fees = stamp = 0.0
    bought = reserve = 0.0
    boosted = reduced = 0
    offset = next(k for k, (d, _) in enumerate(levels) if d >= days[0])
    curve: list[PacPoint] = []
    flows: list[tuple[date, float]] = []
    peak = 0.0
    mdd = 0.0
    worst = 0.0
    for i, (d, lv) in enumerate(zip(days, vals, strict=True)):
        if i > 0:
            # bollo pro rata giornaliero sul valore, pagato vendendo quote
            dt = (d - days[i - 1]).days
            cost = units * lv * spec.stamp_duty * dt / 365.0
            units -= cost / lv
            stamp += cost
        if i in buys:
            reserve += spec.amount_eur
            spend = spec.amount_eur
            if spec.rule == "cali":
                mult = multiplier(levels, offset + i)
                boosted += mult > 1
                reduced += mult < 1
                spend = min(spec.amount_eur * mult, reserve)
            fee = spec.fee_eur + spend * spec.fee_pct
            units += max(spend - fee, 0.0) / lv
            bought += spend
            reserve -= spend
            invested += spec.amount_eur
            fees += fee
            flows.append((d, -spec.amount_eur))
        value = units * lv + reserve
        curve.append(PacPoint(day=d, invested=invested, value=value))
        if invested > 0:
            peak = max(peak, value)
            if peak > 0:
                mdd = min(mdd, value / peak - 1)
            worst = min(worst, value / invested - 1)
    market = units * vals[-1]
    value = market + reserve
    tax = max(market - bought, 0.0) * spec.tax_rate
    flows.append((days[-1], value - tax))
    # unica soluzione: tutto il versato al primo giorno di acquisto
    first = min(buys)
    lump_units = max(invested - spec.fee_eur - invested * spec.fee_pct, 0.0) / vals[first]
    for i in range(first + 1, len(days)):
        dt = (days[i] - days[i - 1]).days
        lump_units -= lump_units * spec.stamp_duty * dt / 365.0
    lump_value = lump_units * vals[-1]
    lump_tax = max(lump_value - invested, 0.0) * spec.tax_rate
    lump_irr = xirr([(days[first], -invested), (days[-1], lump_value - lump_tax)])
    return PacOutcome(
        start=days[0],
        end=days[-1],
        payments=len(buys),
        invested_eur=invested,
        value_eur=value,
        fees_eur=fees,
        stamp_eur=stamp,
        tax_eur=tax,
        net_value_eur=value - tax,
        irr=xirr(_merge(flows)),
        max_drawdown_value=mdd,
        worst_loss_vs_invested=worst,
        lump_value_eur=lump_value,
        lump_net_value_eur=lump_value - lump_tax,
        lump_irr=lump_irr,
        rule=spec.rule,
        cash_left_eur=reserve,
        boosted=boosted,
        reduced=reduced,
        curve=_thin(curve),
    )


def _merge(flows: list[tuple[date, float]]) -> list[tuple[date, float]]:
    out: dict[date, float] = {}
    for d, v in flows:
        out[d] = out.get(d, 0.0) + v
    return sorted(out.items())


def _thin(curve: list[PacPoint], max_points: int = 400) -> list[PacPoint]:
    if len(curve) <= max_points:
        return curve
    step = len(curve) / max_points
    idx = sorted({int(i * step) for i in range(max_points)} | {len(curve) - 1})
    return [curve[i] for i in idx]


def rolling_pac(
    levels: Sequence[tuple[date, float]], spec: PacSpec, years: int
) -> dict[str, float | int | None]:
    """Tutti i PAC di ``years`` anni che cominciano a ogni inizio mese dello storico:
    quanti hanno chiuso sopra il versato e quanti hanno battuto l'unica soluzione."""
    if not levels:
        return {"prove": 0}
    first, last = levels[0][0], levels[-1][0]
    results = []
    y, m = first.year, first.month
    while True:
        start = date(y, m, 1)
        end = date(y + years, m, 1)
        if end > last:
            break
        if start >= first:
            try:
                results.append(simulate_pac(levels, spec, start, end))
            except ValueError:
                pass
        m += 1
        if m > 12:
            y, m = y + 1, 1
    if not results:
        return {"prove": 0}
    above = sum(1 for r in results if r.net_value_eur > r.invested_eur)
    beat = sum(1 for r in results if r.net_value_eur > r.lump_net_value_eur)
    irrs = sorted(r.irr for r in results if r.irr is not None)
    return {
        "prove": len(results),
        "anni": years,
        "quota_sopra_versato": above / len(results),
        "quota_meglio_di_unica_soluzione": beat / len(results),
        "irr_peggiore": irrs[0] if irrs else None,
        "irr_mediano": irrs[len(irrs) // 2] if irrs else None,
        "irr_migliore": irrs[-1] if irrs else None,
    }
