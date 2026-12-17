"""Bilancio del trimestre personale (ADR 0085): cosa hai deciso e come e' andata.

Funzioni pure: ricevono la curva del portafoglio simulato, gli ordini eseguiti, le voci
del diario e gli esiti gia' calcolati delle decisioni, e restituiscono il bilancio di un
trimestre solare. Nessun giudizio sulla persona: solo conteggi e rendimenti.
"""

from __future__ import annotations

from collections import Counter
from datetime import date, timedelta
from typing import Any

from iip.engines.paper.ledger import NavPoint, Side, Trade

MODEL_VERSION = "1.0"
TOP = 3


def bounds(year: int, quarter: int) -> tuple[date, date]:
    if quarter not in (1, 2, 3, 4):
        raise ValueError("trimestre da 1 a 4")
    start = date(year, 3 * quarter - 2, 1)
    nxt = date(year + 1, 1, 1) if quarter == 4 else date(year, 3 * quarter + 1, 1)
    return start, nxt - timedelta(days=1)


def last_closed(today: date) -> tuple[int, int]:
    q = (today.month - 1) // 3 + 1
    return (today.year - 1, 4) if q == 1 else (today.year, q - 1)


def _ret(curve: list[NavPoint], start: date, end: date, bench: bool) -> float | None:
    before = [p for p in curve if p.day < start]
    inside = [p for p in curve if start <= p.day <= end]
    if not inside:
        return None
    first = before[-1] if before else inside[0]
    a = first.benchmark if bench else first.nav
    b = inside[-1].benchmark if bench else inside[-1].nav
    return b / a - 1 if a and b else None


def review(
    start: date,
    end: date,
    curve: list[NavPoint],
    trades: list[Trade],
    journal: list[dict[str, Any]],
    outcomes: list[dict[str, Any]],
    habits: list[str],
) -> dict[str, Any]:
    """``journal``: voci {kind, action}; ``outcomes``: decisioni del trimestre con
    {titolo, azione, giorno, rendimento, eccesso} (rendimenti fino a fine trimestre)."""
    done = [
        t for t in trades if t.status == "eseguito" and t.executed and start <= t.executed <= end
    ]
    kinds = Counter(str(j["kind"]) for j in journal)
    actions = Counter(str(j.get("action")) for j in journal if j["kind"] == "decisione")
    port = _ret(curve, start, end, bench=False)
    bench = _ret(curve, start, end, bench=True)
    scored = [o for o in outcomes if o.get("eccesso") is not None]
    scored.sort(key=lambda o: o["eccesso"], reverse=True)
    right = sum(
        1 for o in scored if (o["eccesso"] > 0) == (o["azione"] == "compro")
        and o["azione"] in ("compro", "vendo")
    )  # fmt: skip
    judged = sum(1 for o in scored if o["azione"] in ("compro", "vendo"))
    return {
        "dal": start.isoformat(),
        "al": end.isoformat(),
        "portafoglio": port,
        "benchmark": bench,
        "differenza": port - bench if port is not None and bench is not None else None,
        "ordini_eseguiti": len(done),
        "acquisti": sum(1 for t in done if t.side is Side.BUY),
        "vendite": sum(1 for t in done if t.side is Side.SELL),
        "realizzato_eur": round(sum(t.realized_eur or 0.0 for t in done), 2),
        "costi_eur": round(sum(t.costs_eur or 0.0 for t in done), 2),
        "decisioni": sum(actions.values()),
        "decisioni_per_azione": dict(actions.most_common()),
        "revisioni": kinds.get("revisione", 0),
        "attese": kinds.get("attesa", 0),
        "attese_annullate": kinds.get("annullata", 0),
        "migliori": scored[:TOP],
        "peggiori": list(reversed(scored[-TOP:])) if len(scored) > TOP else [],
        "decisioni_nella_direzione_giusta": right,
        "decisioni_valutate": judged,
        "abitudini": habits,
        "vuoto": not (done or journal),
        "versione_modello": MODEL_VERSION,
    }
