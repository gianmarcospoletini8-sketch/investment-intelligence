"""Campanelli d'allarme nei depositi SEC del titolo (ADR 0067)."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from iip.analysis.paper import local_day
from iip.core.watchlist import Watchlist
from iip.db.repository import Repository
from iip.engines.alerts.rules import Alert, red_flag_alert
from iip.engines.news import red_flags as rf

SOURCE = "sec_filings"
YEARS = 10
ALERT_DAYS = 14  # un campanello nuovo avvisa se depositato da al massimo 14 giorni


def _filings(repo: Repository, instrument: str, as_of: datetime, years: int) -> list[rf.Filing]:
    since = as_of - timedelta(days=round(365.25 * years))
    return [
        rf.Filing(
            day=n.published_at.date(),
            categories=tuple(n.categories),
            url=n.url,
            ref=n.provenance.source_ref or "",
        )
        for n in repo.news_items(instrument, as_of, since=since)
        if n.provenance.source_id == SOURCE
    ]


def red_flags_view(
    repo: Repository, wl: Watchlist, instrument: str, as_of: datetime, years: int = YEARS
) -> dict[str, Any]:
    item = wl.instrument(instrument)
    if item is None:
        raise LookupError(f"titolo sconosciuto: {instrument}")
    filings = _filings(repo, instrument, as_of, years)
    today = local_day(as_of)
    base: dict[str, Any] = {
        "instrument": instrument,
        "as_of": as_of.isoformat(),
        "anni": years,
        "depositi_letti": len(filings),
        "model_version": rf.MODEL_VERSION,
        "regole": [
            {"codice": r.code, "gravita": r.severity.value, "voce": r.label, "perche": r.why}
            for r in rf.RULES.values()
        ],
        "nota": (
            "Dai depositi ufficiali alla SEC salvati con le notizie: avvisi di ritardo (NT) e "
            "item dell'8-K. Un campanello e' un motivo per leggere il deposito, non un "
            "giudizio. Rosso = campanello grave negli ultimi 3 anni."
        ),
    }
    if not filings:
        return base | {
            "livello": "non_valutabile",
            "campanelli": [],
            "motivo": (
                "nessun deposito SEC salvato per questo titolo (societa' che non deposita "
                "alla SEC, o notizie non ancora scaricate)"
            ),
        }
    found = rf.flags(filings)
    return base | {
        "livello": rf.level(found, today),
        "dal": min(f.day for f in filings).isoformat(),
        "campanelli": [
            {
                "data": f.day.isoformat(),
                "codice": f.code,
                "gravita": f.severity.value,
                "voce": f.label,
                "perche": f.why,
                "url": f.url,
                "deposito": f.ref,
            }
            for f in found
        ],
    }


def red_flag_alerts(repo: Repository, wl: Watchlist, as_of: datetime) -> list[Alert]:
    """Un avviso per ogni campanello depositato negli ultimi 14 giorni (una volta sola)."""
    out: list[Alert] = []
    today = local_day(as_of)
    for item in wl.instruments:
        if not item.subject or item.riferimento:
            continue
        recent = _filings(repo, item.id, as_of, 1)
        for f in rf.flags(recent):
            if (today - f.day).days <= ALERT_DAYS:
                out.append(red_flag_alert(item.id, f.day, f.code, f.severity.value, f.label))
    return out
