"""Revisione della quarantena (ADR 0086): dati messi da parte, raggruppati per decidere in blocco.

Funzioni pure. Un gruppo = stessa fonte e stesso tipo di motivo (il motivo con i numeri
tolti), cosi' migliaia di righe simili diventano poche decisioni. Si possono rimettere nel
database solo i prezzi giornalieri (una barra, o la barra della fonte principale quando due
fonti non erano d'accordo); per gli altri dati si puo' solo scartare.
"""

from __future__ import annotations

import hashlib
import re
from datetime import datetime
from typing import Any

EXAMPLES = 5
_NUM = re.compile(r"[-+]?\d+(?:[.,]\d+)*%?")
_PRICE_KEYS = {"instrument", "trade_date", "close", "currency", "provenance"}


def kind_of(reason: str) -> str:
    """Il motivo senza numeri, per riconoscere i motivi dello stesso tipo."""
    return _NUM.sub("#", reason).strip()


def group_key(source_id: str, reason: str) -> str:
    return hashlib.sha256(f"{source_id}|{kind_of(reason)}".encode()).hexdigest()[:16]


def restorable(payload: dict[str, Any]) -> dict[str, Any] | None:
    """La barra di prezzo da rimettere, se il dato e' un prezzo giornaliero."""
    if _PRICE_KEYS <= set(payload):
        return payload
    primary = payload.get("primary")
    if isinstance(primary, dict) and _PRICE_KEYS <= set(primary):
        return primary
    return None


def groups(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """``rows``: {id, source_id, entity, reason, payload, detected_at}; gruppi dal piu' grande."""
    out: dict[str, dict[str, Any]] = {}
    for r in rows:
        key = group_key(r["source_id"], r["reason"])
        g = out.setdefault(
            key,
            {"chiave": key, "fonte": r["source_id"], "motivo": kind_of(r["reason"]),
             "righe": 0, "entita": set(), "esempi": [], "ripristinabili": 0,
             "dal": r["detected_at"], "al": r["detected_at"]},
        )  # fmt: skip
        g["righe"] += 1
        g["entita"].add(r["entity"])
        if len(g["esempi"]) < EXAMPLES:
            g["esempi"].append({"entita": r["entity"], "motivo": r["reason"]})
        if restorable(r["payload"]) is not None:
            g["ripristinabili"] += 1
        t: datetime = r["detected_at"]
        g["dal"], g["al"] = min(g["dal"], t), max(g["al"], t)
    result = []
    for g in sorted(out.values(), key=lambda x: (-x["righe"], x["fonte"], x["motivo"])):
        g["entita"] = len(g["entita"])
        g["dal"], g["al"] = g["dal"].isoformat(), g["al"].isoformat()
        result.append(g)
    return result
