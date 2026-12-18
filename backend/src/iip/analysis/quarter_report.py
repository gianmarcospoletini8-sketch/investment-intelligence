"""Ultimo trimestre di una societa' e riassunto dell'AI (ADR 0129)."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any

from iip.ai import results_ai
from iip.ai.llm import StructuredClient
from iip.ai.one_shot import run_once
from iip.config import Settings
from iip.core.watchlist import Watchlist
from iip.db.repository import Repository
from iip.engines.fundamentals import quarter_report as qr
from iip.engines.fundamentals.concepts import ALL_CONCEPTS
from iip.engines.fundamentals.quarterly import build_quarters

NOTE = (
    "Numeri dei depositi ufficiali (10-Q, 10-K o semestrali ESEF), confrontati con lo stesso "
    "periodo dell'anno prima. Il flusso libero e' flusso operativo meno investimenti. Senza "
    "stime degli analisti non si puo' dire se il trimestre ha battuto le attese."
)


def view(repo: Repository, wl: Watchlist, instrument: str, as_of: datetime) -> dict[str, Any]:
    item = wl.instrument(instrument)
    if item is None:
        raise LookupError(f"titolo sconosciuto: {instrument}")
    if not item.subject:
        raise ValueError(f"{instrument} non ha bilanci collegati")
    facts = repo.subject_facts_as_of(item.subject, ALL_CONCEPTS, as_of)
    rep = qr.report(build_quarters(facts, item.subject, as_of))
    if rep is None:
        raise ValueError(f"nessun trimestre o semestre disponibile per {instrument}")
    return {"instrument": instrument, "as_of": as_of.isoformat(), **rep, "nota": NOTE}


def explain(
    repo: Repository,
    client: StructuredClient,
    settings: Settings,
    wl: Watchlist,
    instrument: str,
    now: Callable[[], datetime],
) -> dict[str, Any]:
    t = now()
    v = view(repo, wl, instrument, t)
    facts = qr.ai_facts(instrument, v)
    if len(facts["voci"]) < 2:
        raise ValueError("troppo pochi numeri per un riassunto")
    return run_once(
        repo, client, settings, kind="trimestrale", subject=instrument, facts=facts,
        req=results_ai.request(settings.ai_model_news, facts),
        prompt_version=results_ai.PROMPT_VERSION, at=t,
        parse=lambda raw: results_ai.parse(raw, facts),
    )  # fmt: skip
