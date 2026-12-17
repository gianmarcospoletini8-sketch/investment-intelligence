"""Riepilogo delle operazioni degli insider (ADR 0125). Funzioni pure su dizionari.

Contano davvero gli acquisti sul mercato (codice P): un dirigente che compra con i suoi
soldi. Le vendite (S) hanno molte ragioni (tasse, diversificazione, piani 10b5-1 fissati
mesi prima) e dicono meno. Assegnazioni (A), esercizi di opzioni (M), azioni trattenute per
le tasse (F) e regali (G) non sono scelte di mercato: si contano a parte.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import date, timedelta
from typing import Any

CLUSTER_DAYS = 30
CLUSTER_MIN_OWNERS = 3
OTHER_CODES = {
    "A": "assegnazioni",
    "M": "esercizio di opzioni",
    "F": "azioni trattenute per le tasse",
    "G": "regali",
    "C": "conversioni",
    "D": "restituite all'emittente",
}


def value(t: Mapping[str, Any]) -> float | None:
    s, p = t.get("shares"), t.get("price")
    return float(s) * float(p) if s is not None and p is not None and float(p) > 0 else None


def _side(trades: list[Mapping[str, Any]]) -> dict[str, Any]:
    values = [v for v in (value(t) for t in trades) if v is not None]
    return {
        "operazioni": len(trades),
        "insider": len({t["owner_name"] for t in trades}),
        "azioni": sum(float(t["shares"]) for t in trades if t.get("shares") is not None),
        "controvalore": sum(values) if values else 0.0,
        "senza_prezzo": len(trades) - len(values),
    }


def clusters(buys: list[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Finestre di 30 giorni con acquisti sul mercato di almeno 3 insider diversi."""
    out: list[dict[str, Any]] = []
    days = sorted(buys, key=lambda t: t["trans_date"])
    i = 0
    while i < len(days):
        start = days[i]["trans_date"]
        window = [
            t for t in days if start <= t["trans_date"] <= start + timedelta(days=CLUSTER_DAYS)
        ]
        owners = sorted({t["owner_name"] for t in window})
        if len(owners) >= CLUSTER_MIN_OWNERS:
            out.append(
                {
                    "dal": start.isoformat(),
                    "al": max(t["trans_date"] for t in window).isoformat(),
                    "insider": owners,
                }
            )
            i += len(window)
        else:
            i += 1
    return out


def summarize(trades: Iterable[Mapping[str, Any]], today: date, months: int = 12) -> dict[str, Any]:
    since = today - timedelta(days=round(months * 30.44))
    recent = [t for t in trades if t["trans_date"] >= since]
    buys = [t for t in recent if t["code"] == "P" and t["acquired"]]
    sells = [t for t in recent if t["code"] == "S" and not t["acquired"]]
    others: dict[str, int] = {}
    for t in recent:
        if t["code"] in ("P", "S"):
            continue
        label = OTHER_CODES.get(t["code"], f"altro ({t['code'] or '?'})")
        others[label] = others.get(label, 0) + 1
    b, s = _side(buys), _side(sells)
    groups = clusters(buys)
    if b["operazioni"] == 0 and s["operazioni"] == 0:
        verdict = "nessun acquisto o vendita sul mercato degli insider nel periodo"
    elif groups:
        verdict = (
            f"acquisti a grappolo: {len(groups[-1]['insider'])} insider hanno comprato sul "
            f"mercato tra il {groups[-1]['dal']} e il {groups[-1]['al']}"
        )
    elif b["operazioni"]:
        verdict = f"{b['insider']} insider hanno comprato sul mercato nel periodo"
    else:
        verdict = "solo vendite sul mercato: da sole dicono poco (tasse, piani prefissati)"
    return {
        "dal": since.isoformat(),
        "mesi": months,
        "acquisti": b,
        "vendite": s,
        "saldo_controvalore": b["controvalore"] - s["controvalore"],
        "altre_operazioni": dict(sorted(others.items())),
        "grappoli": groups,
        "verdetto": verdict,
    }
