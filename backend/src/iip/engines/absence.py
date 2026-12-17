"""Cosa mi sono perso (ADR 0083): cosa e' cambiato mentre eri via, in numeri.

Funzioni pure: ricevono i movimenti gia' calcolati, i giudizi delle schede prima e dopo
l'assenza e gli avvisi del periodo, e restituiscono un riassunto ordinato per importanza
(prima le tue posizioni simulate, poi i giudizi cambiati, poi i movimenti piu' grandi).
"""

from __future__ import annotations

from collections import Counter
from datetime import datetime
from typing import Any

MIN_DAYS = 3  # sotto i 3 giorni non c'e' un'assenza da riassumere
TOP_MOVES = 5
MAX_ALERTS = 10
BIG_MOVE = 0.05  # movimento da segnalare anche per i titoli non in portafoglio


def summarize(
    since: datetime,
    now: datetime,
    moves: dict[str, float | None],
    held: set[str],
    before: dict[str, tuple[str, str | None]],
    after: dict[str, tuple[str, str | None]],
    alerts: list[dict[str, Any]],
    market: dict[str, float | None],
) -> dict[str, Any]:
    """Riassunto dell'assenza; ``moves`` e ``market`` sono rendimenti con dividendi."""
    days = (now - since).days
    positions = [
        {"titolo": i, "movimento": moves.get(i), "giudizio": after.get(i, ("", None))[0] or None}
        for i in sorted(held)
    ]
    changed = []
    for i in sorted(set(before) & set(after)):
        (j0, z0), (j1, z1) = before[i], after[i]
        if (j0, z0) != (j1, z1):
            changed.append(
                {"titolo": i, "prima": j0, "zona_prima": z0, "ora": j1, "zona_ora": z1,
                 "in_portafoglio": i in held}
            )  # fmt: skip
    new_cards = sorted(set(after) - set(before))
    ranked = sorted(
        ((i, m) for i, m in moves.items() if m is not None and i not in held),
        key=lambda x: abs(x[1]),
        reverse=True,
    )
    biggest = [{"titolo": i, "movimento": m} for i, m in ranked[:TOP_MOVES]]
    kinds = Counter(str(a.get("tipo")) for a in alerts)
    big = sum(1 for _, m in ranked if abs(m) >= BIG_MOVE)
    return {
        "stato": "ok" if days >= MIN_DAYS else "breve",
        "dal": since.isoformat(),
        "giorni": days,
        "mercato": [{"indice": k, "movimento": v} for k, v in market.items()],
        "posizioni": positions,
        "giudizi_cambiati": changed,
        "nuove_schede": new_cards,
        "movimenti_maggiori": biggest,
        "titoli_oltre_5": big,
        "avvisi_per_tipo": dict(kinds.most_common()),
        "avvisi": alerts[:MAX_ALERTS],
        "avvisi_totali": len(alerts),
        "niente_di_nuovo": not (changed or new_cards or alerts or big),
    }


def change(levels: dict[Any, float], since_day: Any, last_session: bool = False) -> float | None:
    """Rendimento dall'ultimo livello noto al giorno ``since_day`` all'ultimo disponibile.
    Con ``last_session``, se dopo ``since_day`` non c'e' ancora una seduta nuova, il
    movimento dell'ultima seduta (penultimo livello contro ultimo)."""
    days = sorted(levels)
    start = [d for d in days if d <= since_day]
    if last_session and len(days) >= 2 and start and start[-1] == days[-1]:
        start = start[:-1]
    if not start or days[-1] <= start[-1]:
        return None
    a, b = levels[start[-1]], levels[days[-1]]
    return None if not a else b / a - 1
