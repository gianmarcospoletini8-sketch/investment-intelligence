"""Premio al rischio implicito dell'S&P 500 (ADR 0076), aggiornato ogni giorno.

Rendimento atteso reale delle azioni = rendimento degli utili a 10 anni (1 / CAPE): e' la
stima classica di Shiller, che usa utili reali medi di dieci anni. Il CAPE e' mensile e
usa il prezzo medio del mese: per oggi lo si porta avanti con il prezzo di SPY,
CAPE_oggi = CAPE_mese x prezzo di oggi / prezzo medio di SPY in quel mese.

Premio = rendimento atteso reale - rendimento reale del Treasury a 10 anni (TIPS, FRED
DFII10): e' l'"excess CAPE yield" di Shiller. Accanto, la versione nominale contro il
Treasury a 10 anni (DGS10), piu' grossolana perche' confronta un reale con un nominale.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, datetime
from statistics import mean
from typing import Any

MODEL_VERSION = "1.0"
LOW_PCT, HIGH_PCT = 0.25, 0.75  # quartili della storia mensile
FIRST_YEAR = 2003  # inizio dei TIPS a 10 anni su FRED

Points = Sequence[tuple[date, float]]
Versions = Sequence[tuple[date, float, datetime]]


def known_monthly(versions: Versions, as_of: datetime) -> dict[tuple[int, int], float]:
    """Ultimo valore noto a ``as_of`` per mese."""
    out: dict[tuple[int, int], float] = {}
    for end, value, known in sorted(versions, key=lambda v: (v[0], v[2])):
        if known <= as_of:
            out[(end.year, end.month)] = value
    return out


def monthly_mean(points: Points) -> dict[tuple[int, int], float]:
    groups: dict[tuple[int, int], list[float]] = {}
    for d, v in points:
        groups.setdefault((d.year, d.month), []).append(v)
    return {k: mean(v) for k, v in groups.items()}


def _last(points: Points, day: date) -> tuple[date, float] | None:
    best = None
    for d, v in points:
        if d <= day and (best is None or d > best[0]):
            best = (d, v)
    return best


def premium(
    cape: Versions,
    spy: Points,
    real10: Points,
    nominal10: Points,
    as_of: datetime,
) -> dict[str, Any]:
    """``real10`` e ``nominal10`` in percentuale, come li pubblica FRED."""
    base: dict[str, Any] = {
        "model_version": MODEL_VERSION,
        "regole": (
            "Rendimento atteso reale = 1 / CAPE portato a oggi con il prezzo di SPY. Premio "
            "= rendimento atteso reale - rendimento reale del Treasury a 10 anni (TIPS). "
            f"Basso se sotto il {LOW_PCT:.0%} dei mesi dal {FIRST_YEAR}, alto se sopra il "
            f"{HIGH_PCT:.0%}."
        ),
    }
    months = known_monthly(cape, as_of)
    if not months:
        return base | {"stato": "non_valutabile", "motivo": "CAPE di Shiller non scaricato"}
    today = as_of.date()
    spy_known = [(d, v) for d, v in spy if d <= today]
    spy_months = monthly_mean(spy_known)
    last_month = max(months)
    cape_now, cape_day = months[last_month], None
    spy_last = spy_known[-1] if spy_known else None
    if spy_last is not None and last_month in spy_months:
        cape_now = months[last_month] * spy_last[1] / spy_months[last_month]
        cape_day = spy_last[0]
    day = cape_day or date(*last_month, 28)
    real = _last(real10, day)
    nominal = _last(nominal10, day)
    ey = 1 / cape_now
    out: dict[str, Any] = base | {
        "giorno": day.isoformat(),
        "cape_mese": f"{last_month[0]}-{last_month[1]:02d}",
        "cape_mese_valore": months[last_month],
        "cape_oggi": cape_now,
        "cape_portato_a_oggi": cape_day is not None,
        "rendimento_atteso_reale": ey,
        "tasso_reale_10a": real[1] / 100 if real else None,
        "tasso_nominale_10a": nominal[1] / 100 if nominal else None,
        "premio_nominale": ey - nominal[1] / 100 if nominal else None,
    }
    if real is None:
        return out | {
            "stato": "non_valutabile",
            "motivo": "rendimento reale del Treasury (FRED DFII10) non ancora scaricato",
        }
    prem = ey - real[1] / 100
    real_months = monthly_mean([(d, v) for d, v in real10 if d <= today])
    history = [
        (k, 1 / c - real_months[k] / 100)
        for k, c in sorted(months.items())
        if k[0] >= FIRST_YEAR and k in real_months and c > 0
    ]
    values = [v for _, v in history]
    pct = sum(v < prem for v in values) / len(values) if values else None
    state = (
        "non_valutabile"
        if pct is None
        else "basso"
        if pct < LOW_PCT
        else "alto"
        if pct > HIGH_PCT
        else "nella_media"
    )
    return out | {
        "premio": prem,
        "percentile_storico": pct,
        "media_storica": mean(values) if values else None,
        "stato": state,
        "storico": [{"mese": f"{y}-{m:02d}", "premio": v} for (y, m), v in history],
    }
