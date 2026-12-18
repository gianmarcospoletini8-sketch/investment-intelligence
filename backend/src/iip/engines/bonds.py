"""Calcolatore di un titolo di Stato a cedola fissa (BTP e simili, ADR 0126).

Funzioni pure. Convenzioni dichiarate:
- cedole periodiche (BTP: semestrali) a ritroso dalla scadenza; rateo ACT/ACT (ICMA);
- rendimento a scadenza con capitalizzazione alla frequenza delle cedole e periodi frazionari
  (w = giorni alla prossima cedola / giorni del periodo), il metodo di mercato;
- rendimento netto: cedole al netto dell'aliquota (12,5% sui titoli di Stato) e imposta sulla
  differenza tra 100 e il prezzo pagato se positiva; il disaggio di emissione e la tassazione
  del rateo per il venditore non sono modellati;
- bollo: 0,2% l'anno sul valore, sottratto dal rendimento netto (approssimazione);
- duration di Macaulay e modificata, convessita', prezzo con tassi +/-1 punto.
"""

from __future__ import annotations

import calendar
import math
from datetime import date
from typing import Any

from scipy.optimize import brentq

GOV_TAX = 0.125
DEPOSIT_TAX = 0.26
STAMP = 0.002
MODEL_VERSION = "1.0"


def months_before(d: date, months: int) -> date:
    """La stessa data ``months`` mesi prima (giorno ridotto a fine mese se serve)."""
    total = d.year * 12 + d.month - 1 - months
    y, m = divmod(total, 12)
    return date(y, m + 1, min(d.day, calendar.monthrange(y, m + 1)[1]))


def coupon_dates(settlement: date, maturity: date, freq: int) -> tuple[date, list[date]]:
    """Ultima cedola pagata (o data teorica) e cedole future fino alla scadenza compresa."""
    step = 12 // freq
    future = [maturity]
    k = 1
    while True:
        d = months_before(maturity, step * k)
        if d <= settlement:
            return d, sorted(future)
        future.append(d)
        k += 1


def _flows(
    settlement: date, maturity: date, coupon: float, freq: int, tax: float = 0.0, cost: float = 0.0
) -> tuple[float, list[float], date, date]:
    """Frazione w, flussi per 100 di nominale, cedola precedente e successiva."""
    prev, dates = coupon_dates(settlement, maturity, freq)
    nxt = dates[0]
    w = (nxt - settlement).days / (nxt - prev).days
    c = coupon * 100 / freq * (1 - tax)
    flows = [c] * len(dates)
    gain = 100 - cost
    flows[-1] += 100 - (tax * gain if tax and gain > 0 else 0.0)
    return w, flows, prev, nxt


def _pv(y: float, w: float, flows: list[float], freq: int) -> float:
    return float(sum(cf / (1 + y / freq) ** (w + k) for k, cf in enumerate(flows)))


def _solve(target: float, w: float, flows: list[float], freq: int) -> float:
    return float(brentq(lambda y: _pv(y, w, flows, freq) - target, -0.9, 2.0, xtol=1e-12))


def analyse(
    clean_price: float,
    coupon: float,
    maturity: date,
    settlement: date,
    freq: int = 2,
    tax: float = GOV_TAX,
    deposit_rate: float | None = None,
) -> dict[str, Any]:
    if maturity <= settlement:
        raise ValueError("la scadenza deve essere dopo la data di acquisto")
    if clean_price <= 0 or coupon < 0 or freq not in (1, 2, 4, 12):
        raise ValueError("prezzo positivo, cedola non negativa, frequenza 1, 2, 4 o 12")
    w, gross_flows, prev, nxt = _flows(settlement, maturity, coupon, freq)
    accrued = coupon * 100 / freq * (settlement - prev).days / (nxt - prev).days
    dirty = clean_price + accrued
    y = _solve(dirty, w, gross_flows, freq)
    w2, net_flows, _, _ = _flows(settlement, maturity, coupon, freq, tax, clean_price)
    y_net = _solve(dirty, w2, net_flows, freq)
    times = [(w + k) / freq for k in range(len(gross_flows))]
    pvs = [cf / (1 + y / freq) ** (w + k) for k, cf in enumerate(gross_flows)]
    mac = sum(t * pv for t, pv in zip(times, pvs, strict=True)) / dirty
    mod = mac / (1 + y / freq)
    conv = sum(pv * (w + k) * (w + k + 1) for k, pv in enumerate(pvs)) / (
        dirty * freq**2 * (1 + y / freq) ** 2
    )
    shocks = {}
    for bp in (-100, 100):
        p = _pv(y + bp / 10_000, w, gross_flows, freq) - accrued
        shocks[f"{bp:+d}"] = {"prezzo": p, "variazione": p / clean_price - 1}
    years = (maturity - settlement).days / 365.25
    out: dict[str, Any] = {
        "anni_alla_scadenza": years,
        "cedola_precedente": prev.isoformat(),
        "cedola_successiva": nxt.isoformat(),
        "cedole_rimanenti": len(gross_flows),
        "rateo": accrued,
        "prezzo_tel_quel": dirty,
        "rendimento_lordo": y,
        "rendimento_lordo_annuo_effettivo": (1 + y / freq) ** freq - 1,
        "rendimento_netto": y_net,
        "rendimento_netto_dopo_bollo": y_net - STAMP,
        "duration_macaulay": mac,
        "duration_modificata": mod,
        "convessita": conv,
        "tassi": shocks,
        "minusvalenza_a_scadenza": max(0.0, clean_price - 100),
        "aliquota": tax,
    }
    if deposit_rate is not None:
        dep_net = deposit_rate * (1 - DEPOSIT_TAX) - STAMP
        out["conto_deposito"] = {
            "lordo": deposit_rate,
            "netto_dopo_bollo": dep_net,
            "differenza_titolo_meno_deposito": out["rendimento_netto_dopo_bollo"] - dep_net,
        }
    return out


def interpolate(curve: dict[float, float], years: float) -> float | None:
    """Tasso alla scadenza ``years`` interpolato linearmente; fuori dagli estremi, l'estremo."""
    if not curve:
        return None
    pts = sorted(curve.items())
    if years <= pts[0][0]:
        return pts[0][1]
    for (x0, y0), (x1, y1) in zip(pts, pts[1:], strict=False):
        if x0 <= years <= x1:
            return y0 + (y1 - y0) * (years - x0) / (x1 - x0)
    return pts[-1][1]


def continuous_to_annual(r: float) -> float:
    return math.exp(r) - 1
