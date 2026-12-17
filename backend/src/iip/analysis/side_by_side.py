"""Confronto affiancato, dal database (ADR 0095)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from iip.analysis.series import load_series
from iip.core.watchlist import Watchlist
from iip.db.repository import Repository
from iip.engines import side_by_side as sbs
from iip.engines.decision.judge import ZONE_LABELS, Zone
from iip.engines.series.returns import ReturnKind

MIN, MAX = 2, 4
CARD_FACTS = ("pe", "rendimento_fcf", "roic", "margine_operativo", "debito_netto_ebitda")
NOTE = (
    "Rendimenti con dividendi, ognuno nella valuta di quotazione (un ETF in euro e uno in "
    "dollari non sono confrontabili alla lettera); 3 e 5 anni in media annua. Scheda: "
    "ultima scheda decisionale, solo per i titoli valutati. Non e' un consiglio."
)


def _card(repo: Repository, instrument: str) -> dict[str, Any] | None:
    rows = repo.decision_history(instrument, limit=1)
    if not rows:
        return None
    card = rows[-1].card
    zone = card.get("zone")
    facts = card.get("facts") or {}
    return {
        "giudizio": card.get("judgment"),
        "zona": ZONE_LABELS.get(Zone(zone)) if zone else None,
        "qualita": (card.get("quality") or {}).get("score"),
        "prezzo": (card.get("price_pillar") or {}).get("score"),
        "rischio": (card.get("risk") or {}).get("score"),
        "rialzo_base": card.get("upside_to_base"),
        **{k: facts.get(k) for k in CARD_FACTS},
    }


def view(repo: Repository, wl: Watchlist, ids: list[str], as_of: datetime) -> dict[str, Any]:
    ids = list(dict.fromkeys(i.strip() for i in ids if i.strip()))
    if not MIN <= len(ids) <= MAX:
        raise ValueError(f"scegli da {MIN} a {MAX} titoli o ETF")
    columns, levels = [], {}
    for i in ids:
        item = wl.instrument(i)
        if item is None:
            raise LookupError(f"titolo sconosciuto: {i}")
        try:
            s, _ = load_series(repo, i, list(item.sources), as_of, 6)
            lv = dict(s.levels(ReturnKind.TOTAL))
        except ValueError:
            lv = {}
        levels[i] = lv
        columns.append(
            {
                "id": i,
                "valuta": item.currency,
                "settore": item.sector,
                "tipo": "titolo" if item.subject and not item.riferimento else "etf_o_indice",
                "dal": min(lv).isoformat() if lv else None,
                **sbs.metrics(lv),
                "scheda": _card(repo, i) if item.subject else None,
            }
        )
    return {
        "colonne": columns,
        "correlazioni": sbs.correlations({k: v for k, v in levels.items() if v}),
        "as_of": as_of.isoformat(),
        "nota": NOTE,
    }
