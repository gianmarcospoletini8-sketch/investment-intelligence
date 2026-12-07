"""Calcoli sui dati di mercato: tassi, rettifiche per split, rendimenti, cambi.

Funzioni pure. Le convenzioni dei tassi sono esplicite perche' fonti diverse ne usano
di diverse: un tasso va sempre convertito in rendimento annuo effettivo prima di
entrare nel costo del capitale.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from datetime import date
from decimal import Decimal
from enum import StrEnum

from iip.dal.models import CorporateAction, CorporateActionKind, PriceAdjustment, PriceBar


class RateConvention(StrEnum):
    CONTINUOUS = "continuous"  # BCE YC: tassi spot a capitalizzazione continua
    SEMIANNUAL_BOND_EQUIVALENT = "semiannual"  # Treasury constant maturity (FRED DGS10)
    ANNUAL = "annual"
    # Buoni del Tesoro USA a 3 mesi (FRED DTB3): tasso di sconto su base 360 giorni.
    DISCOUNT_3M = "discount_3m"


def annual_effective(rate_percent: float, convention: RateConvention) -> float:
    """Da tasso in percentuale nella convenzione della fonte a rendimento annuo effettivo."""
    r = rate_percent / 100
    if convention is RateConvention.CONTINUOUS:
        return math.expm1(r)
    if convention is RateConvention.SEMIANNUAL_BOND_EQUIVALENT:
        return (1 + r / 2) ** 2 - 1
    if convention is RateConvention.DISCOUNT_3M:
        price = 1 - r * 91 / 360  # 13 settimane
        return float((1 / price) ** (365 / 91) - 1)
    return r


def split_adjusted_closes(
    bars: Sequence[PriceBar], actions: Sequence[CorporateAction]
) -> list[tuple[date, float]]:
    """Chiusure confrontabili nel tempo (rettificate per split, non per dividendi).

    - prezzi RAW: ogni chiusura precedente a uno split si divide per il rapporto;
    - prezzi gia' rettificati (SPLIT o SPLIT_DIVIDEND): si usano come sono;
    - UNKNOWN: rifiutati, perche' non si sa se uno split e' gia' incorporato.
    Fonti con rettifiche diverse non si mescolano.
    """
    if not bars:
        return []
    kinds = {b.adjustment for b in bars}
    if len(kinds) > 1:
        raise ValueError(f"rettifiche diverse nella stessa serie: {sorted(kinds)}")
    kind = kinds.pop()
    if kind is PriceAdjustment.UNKNOWN:
        raise ValueError("rettifica dei prezzi sconosciuta: verificare la fonte")
    ordered = sorted(bars, key=lambda b: b.trade_date)
    if kind is not PriceAdjustment.RAW:
        return [(b.trade_date, float(b.close)) for b in ordered]
    splits = [a for a in actions if a.kind is CorporateActionKind.SPLIT and a.value > 0]
    out = []
    for b in ordered:
        factor = Decimal(1)
        for s in splits:
            if b.trade_date < s.ex_date:
                factor *= s.value
        out.append((b.trade_date, float(b.close / factor)))
    return out


def weekly_closes(closes: Sequence[tuple[date, float]]) -> dict[tuple[int, int], float]:
    """Ultima chiusura di ogni settimana ISO (anno, settimana)."""
    out: dict[tuple[int, int], float] = {}
    for d, c in sorted(closes):
        iso = d.isocalendar()
        out[(iso.year, iso.week)] = c
    return out


def aligned_weekly_returns(
    stock: Sequence[tuple[date, float]], market: Sequence[tuple[date, float]]
) -> tuple[list[float], list[float]]:
    """Rendimenti settimanali del titolo e dell'indice sulle sole settimane comuni e
    consecutive (una settimana mancante interrompe la coppia invece di unire due periodi)."""
    ws, wm = weekly_closes(stock), weekly_closes(market)
    weeks = sorted(set(ws) & set(wm))
    rs, rm = [], []
    for prev, cur in zip(weeks, weeks[1:], strict=False):
        if date.fromisocalendar(*cur, 1) - date.fromisocalendar(*prev, 1) != _WEEK:
            continue
        if ws[prev] <= 0 or wm[prev] <= 0:
            continue
        rs.append(ws[cur] / ws[prev] - 1)
        rm.append(wm[cur] / wm[prev] - 1)
    return rs, rm


_WEEK = date(2026, 1, 12) - date(2026, 1, 5)


def convert(amount: float, from_ccy: str, to_ccy: str, eur_rates: dict[str, float]) -> float:
    """Converte usando i tassi di riferimento BCE (unita' di valuta per 1 EUR)."""
    if from_ccy == to_ccy:
        return amount
    for c in (from_ccy, to_ccy):
        if c != "EUR" and c not in eur_rates:
            raise ValueError(f"manca il cambio EUR/{c}")
    in_eur = amount if from_ccy == "EUR" else amount / eur_rates[from_ccy]
    return in_eur if to_ccy == "EUR" else in_eur * eur_rates[to_ccy]
