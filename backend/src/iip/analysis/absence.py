"""Cosa mi sono perso, dal database (ADR 0083)."""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import datetime
from typing import Any

from iip.ai import absence_ai
from iip.ai.llm import StructuredClient
from iip.ai.one_shot import run_once
from iip.analysis.paper import holdings_eur
from iip.analysis.why_moved import _levels
from iip.config import Settings
from iip.core.watchlist import Watchlist
from iip.db.repository import Repository
from iip.engines import absence

log = logging.getLogger(__name__)
MARKETS = ("SPY", "EXSA")
SUBJECT = "ASSENZA"  # i riassunti non riguardano un solo titolo
NOTE = (
    "Rendimenti con dividendi dall'ultima chiusura prima della tua ultima visita all'ultima "
    "disponibile. Giudizi: ultima scheda prima della visita contro l'ultima di oggi. La data "
    "dell'ultima visita e' salvata solo in questo browser."
)


def view(
    repo: Repository,
    wl: Watchlist,
    settings: Settings,
    since: datetime,
    now: datetime,
    last_session: bool = False,
) -> dict[str, Any]:
    if since >= now:
        raise ValueError("la data dell'ultima visita e' nel futuro")
    day = since.date()
    stocks = [i.id for i in wl.instruments if i.subject and not i.riferimento]
    moves = {i: absence.change(_levels(repo, wl, i, now), day, last_session) for i in stocks}
    market = {
        m: absence.change(_levels(repo, wl, m, now), day, last_session)
        for m in MARKETS
        if wl.instrument(m) is not None
    }
    try:
        held = set(holdings_eur(repo, wl, now, settings)[0])
    except (LookupError, ValueError) as exc:  # portafoglio simulato non calcolabile
        log.warning("posizioni simulate non lette: %s", exc)
        held = set()
    for h in held - set(moves):
        moves[h] = absence.change(_levels(repo, wl, h, now), day, last_session)
    before = {r.instrument: (r.judgment, r.zone) for r in repo.latest_decisions(as_of=since)}
    after = {r.instrument: (r.judgment, r.zone) for r in repo.latest_decisions(as_of=now)}
    alerts = [
        {"tipo": a.kind, "titolo": a.instrument, "testo": a.text,
         "quando": a.created_at.isoformat()}
        for a in repo.recent_alerts(since, limit=200)
    ]  # fmt: skip
    out = absence.summarize(since, now, moves, held, before, after, alerts, market)
    return out | {"as_of": now.isoformat(), "nota": NOTE}


def explain(
    repo: Repository,
    client: StructuredClient,
    wl: Watchlist,
    settings: Settings,
    since: datetime,
    now: Callable[[], datetime],
) -> dict[str, Any]:
    """Poche frasi di Claude Haiku sul riassunto; stessi numeri = testo riusato."""
    t = now()
    summary = view(repo, wl, settings, since, t)
    if summary["stato"] != "ok":
        raise ValueError(f"assenza troppo breve: meno di {absence.MIN_DAYS} giorni")
    facts = absence_ai.facts_for(summary)

    def parse(raw: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
        text = absence_ai.AbsenceText.model_validate(raw).riassunto
        return {"riassunto": text}, absence_ai.check_numbers(text, facts)

    out = run_once(
        repo, client, settings, kind="assenza", subject=SUBJECT, facts=facts,
        req=absence_ai.absence_request(settings.ai_model_news, facts),
        prompt_version=absence_ai.PROMPT_VERSION, at=t, parse=parse,
    )  # fmt: skip
    return out | {"testo": (out["testo"] or {}).get("riassunto")}
