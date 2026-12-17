"""Liquidita' delle banche centrali (ADR 0080): bilanci di Fed e BCE e "liquidita' netta"
della Fed, accanto all'S&P 500.

Liquidita' netta = attivo della Fed - conto del Tesoro presso la Fed (TGA) - pronti contro
termine inversi (RRP): la parte del bilancio della Fed che resta davvero nel sistema
finanziario. Tutto in miliardi di dollari (o di euro per la BCE).
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, timedelta
from typing import Any

MODEL_VERSION = "1.0"
HISTORY_YEARS = 10
WINDOWS = {"4_settimane": 28, "13_settimane": 91, "52_settimane": 364}

Points = Sequence[tuple[date, float]]


def _at(points: Points, day: date) -> float | None:
    """Ultimo valore noto al giorno (serie ordinata)."""
    best = None
    for d, v in points:
        if d > day:
            break
        best = v
    return best


def _changes(points: Points, last: date) -> dict[str, float | None]:
    now = _at(points, last)
    out: dict[str, float | None] = {}
    for k, days in WINDOWS.items():
        before = _at(points, last - timedelta(days=days))
        out[k] = now / before - 1 if now is not None and before else None
    return out


def liquidity(
    fed_assets: Points,
    tga: Points,
    rrp: Points,
    ecb_assets: Points,
    spy: Points,
    today: date,
) -> dict[str, Any]:
    """Serie come pubblicate da FRED: WALCL e WTREGEN in milioni di dollari, RRPONTSYD in
    miliardi, ECBASSETSW in milioni di euro; ``spy`` livelli di prezzo."""
    base: dict[str, Any] = {
        "model_version": MODEL_VERSION,
        "regole": (
            "Liquidita' netta = attivo Fed - conto del Tesoro (TGA) - pronti contro termine "
            "inversi (RRP). Espansione se cresce sulle 13 settimane, contrazione se cala."
        ),
    }
    fed = sorted((d, v / 1000) for d, v in fed_assets if d <= today)
    tga_b = sorted((d, v / 1000) for d, v in tga if d <= today)
    rrp_b = sorted((d, v) for d, v in rrp if d <= today)
    ecb = sorted((d, v / 1000) for d, v in ecb_assets if d <= today)
    spy_s = sorted((d, v) for d, v in spy if d <= today)
    if not fed:
        return base | {
            "stato": "non_valutabile",
            "motivo": "bilancio della Fed (WALCL) non scaricato",
        }
    start = fed[-1][0] - timedelta(days=round(365.25 * HISTORY_YEARS))
    weekly: list[dict[str, Any]] = []
    net: list[tuple[date, float]] = []
    for d, assets in fed:
        if d < start:
            continue
        t, r = _at(tga_b, d), _at(rrp_b, d)
        netta = assets - t - r if t is not None and r is not None else None
        if netta is not None:
            net.append((d, netta))
        weekly.append(
            {
                "giorno": d.isoformat(),
                "fed": assets,
                "netta": netta,
                "bce": _at(ecb, d),
                "sp500": _at(spy_s, d),
            }
        )
    last_day = fed[-1][0]
    net_changes = _changes(net, last_day) if net else {k: None for k in WINDOWS}
    trend = net_changes["13_settimane"]
    state = "non_valutabile" if trend is None else "espansione" if trend > 0 else "contrazione"
    return base | {
        "stato": state,
        "giorno": last_day.isoformat(),
        "fed": fed[-1][1],
        "fed_variazioni": _changes(fed, last_day),
        "netta": net[-1][1] if net else None,
        "netta_variazioni": net_changes,
        "bce": ecb[-1][1] if ecb else None,
        "bce_giorno": ecb[-1][0].isoformat() if ecb else None,
        "bce_variazioni": _changes(ecb, ecb[-1][0]) if ecb else {k: None for k in WINDOWS},
        "sp500_variazioni": _changes(spy_s, spy_s[-1][0]) if spy_s else {k: None for k in WINDOWS},
        "storico": weekly,
    }
