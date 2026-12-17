"""Revisione della quarantena, dal database (ADR 0086)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from iip.dal.models import PriceBar
from iip.db.repository import Repository
from iip.engines import quarantine as q

NOTE = (
    "Dati rifiutati dai controlli automatici, raggruppati per fonte e tipo di motivo. "
    "Scartare li toglie dall'elenco e dal controllo notturno; accettare (solo per i prezzi "
    "giornalieri) li salva come prezzi da una sola fonte. Le righe uguali gia' decise non "
    "tornano anche se la fonte le ripropone."
)


def _rows(repo: Repository) -> list[dict[str, Any]]:
    return [
        {"id": r.id, "source_id": r.source_id, "entity": r.entity, "reason": r.reason,
         "payload": r.payload, "detected_at": r.detected_at}
        for r in repo.open_quarantine()
    ]  # fmt: skip


def view(repo: Repository) -> dict[str, Any]:
    rows = _rows(repo)
    gs = q.groups(rows)
    return {"righe_aperte": len(rows), "gruppi": gs, "nota": NOTE}


def resolve(repo: Repository, key: str, action: str, at: datetime) -> dict[str, Any]:
    if action not in ("scarta", "accetta"):
        raise ValueError("azione: scarta o accetta")
    rows = [r for r in _rows(repo) if q.group_key(r["source_id"], r["reason"]) == key]
    if not rows:
        raise LookupError("gruppo non trovato o gia' deciso")
    restored = 0
    if action == "accetta":
        bars = [b for r in rows if (b := q.restorable(r["payload"])) is not None]
        if not bars:
            raise ValueError(
                "in questo gruppo non ci sono prezzi da rimettere: si puo' solo scartare"
            )
        restored = repo.add_bars([PriceBar.model_validate(b) for b in bars], "single_source")
    note = "accettato a mano" if action == "accetta" else "scartato a mano"
    done = repo.resolve_quarantine([r["id"] for r in rows], note, at)
    return {"chiave": key, "azione": action, "righe": done, "prezzi_salvati": restored}
