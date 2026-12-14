"""Confronto tra un ETF americano e il suo equivalente europeo (ADR 0045). Funzioni pure.

Dai rendimenti mensili totali in euro dei due strumenti, sui mesi comuni: rendimento annuo
di ciascuno, differenza annua (europeo meno americano), scarto di inseguimento (deviazione
standard annualizzata della differenza mensile), correlazione e differenza anno per anno.
La differenza riassume costi (TER), ritenute sui dividendi dentro il fondo (un fondo
irlandese paga il 15% sui dividendi USA, uno americano non paga nulla) e orari di chiusura
diversi delle borse (che si compensano nel tempo).
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from datetime import date
from typing import Any

MIN_MONTHS = 12


def _annual(rets: list[float]) -> float:
    growth = math.prod(1 + r for r in rets)
    return float(growth ** (12 / len(rets)) - 1)


def compare(us: Mapping[date, float], eu: Mapping[date, float]) -> dict[str, Any] | None:
    """``us`` ed ``eu``: rendimenti mensili in euro indicizzati dalla data di fine mese."""
    by_month_us = {(d.year, d.month): r for d, r in us.items()}
    by_month_eu = {(d.year, d.month): r for d, r in eu.items()}
    common = sorted(set(by_month_us) & set(by_month_eu))
    if len(common) < MIN_MONTHS:
        return None
    a = [by_month_us[k] for k in common]
    b = [by_month_eu[k] for k in common]
    diff = [y - x for x, y in zip(a, b, strict=True)]
    n = len(diff)
    mean = sum(diff) / n
    te = math.sqrt(sum((x - mean) ** 2 for x in diff) / (n - 1)) * math.sqrt(12)
    ma, mb = sum(a) / n, sum(b) / n
    cov = sum((x - ma) * (y - mb) for x, y in zip(a, b, strict=True))
    va = sum((x - ma) ** 2 for x in a)
    vb = sum((y - mb) ** 2 for y in b)
    corr = cov / math.sqrt(va * vb) if va > 0 and vb > 0 else None
    years: dict[int, list[int]] = {}
    for i, (y, _) in enumerate(common):
        years.setdefault(y, []).append(i)
    by_year = [
        {
            "anno": y,
            "mesi": len(ix),
            "usa": math.prod(1 + a[i] for i in ix) - 1,
            "europeo": math.prod(1 + b[i] for i in ix) - 1,
        }
        for y, ix in sorted(years.items())
    ]
    for row in by_year:
        row["differenza"] = row["europeo"] - row["usa"]
    ann_us, ann_eu = _annual(a), _annual(b)
    return {
        "dal": f"{common[0][0]}-{common[0][1]:02d}",
        "al": f"{common[-1][0]}-{common[-1][1]:02d}",
        "mesi": n,
        "rendimento_annuo_usa": ann_us,
        "rendimento_annuo_europeo": ann_eu,
        "differenza_annua": ann_eu - ann_us,
        "scarto_di_inseguimento": te,
        "correlazione": corr,
        "per_anno": by_year,
    }
