"""Cosa mi sono perso, dal database (ADR 0083)."""

from __future__ import annotations

import hashlib
import json
import logging
from collections.abc import Callable
from datetime import datetime
from decimal import Decimal
from typing import Any

from iip.ai import absence_ai
from iip.ai.analyst import BudgetExceededError, month_start
from iip.ai.llm import StructuredClient, cost_usd, worst_case_usd
from iip.analysis.paper import holdings_eur
from iip.analysis.why_moved import _levels
from iip.config import Settings
from iip.core.watchlist import Watchlist
from iip.db.repository import Repository
from iip.db.schema import AiCommentRow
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
    repo: Repository, wl: Watchlist, settings: Settings, since: datetime, now: datetime
) -> dict[str, Any]:
    if since >= now:
        raise ValueError("la data dell'ultima visita e' nel futuro")
    day = since.date()
    stocks = [i.id for i in wl.instruments if i.subject and not i.riferimento]
    moves = {i: absence.change(_levels(repo, wl, i, now), day) for i in stocks}
    market = {
        m: absence.change(_levels(repo, wl, m, now), day)
        for m in MARKETS
        if wl.instrument(m) is not None
    }
    try:
        held = set(holdings_eur(repo, wl, now, settings)[0])
    except (LookupError, ValueError) as exc:  # portafoglio simulato non calcolabile
        log.warning("posizioni simulate non lette: %s", exc)
        held = set()
    for h in held - set(moves):
        moves[h] = absence.change(_levels(repo, wl, h, now), day)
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
    model = settings.ai_model_news
    fp = hashlib.sha256(json.dumps(facts, sort_keys=True).encode()).hexdigest()
    for prev in repo.ai_comments(SUBJECT, "assenza", limit=20, statuses=("validated",)):
        if (prev.fingerprint, prev.model, prev.prompt_version) == (
            fp, model, absence_ai.PROMPT_VERSION
        ):  # fmt: skip
            return {"testo": (prev.output or {}).get("riassunto"), "riusato": True,
                    "costo_usd": 0.0, "dati": facts}  # fmt: skip
    req = absence_ai.absence_request(model, facts)
    worst = worst_case_usd(model, req.prompt_chars(), req.max_tokens)
    spent = repo.ai_spend_since(month_start(t))
    if spent + worst > Decimal(str(settings.ai_monthly_budget_usd)):
        raise BudgetExceededError(
            f"limite mensile di {settings.ai_monthly_budget_usd} USD: spesi {spent:.2f}"
        )
    reply = client.call(req)
    output: dict[str, Any] | None = None
    validation: dict[str, Any] = {}
    status = "error"
    if reply.stop_reason == "refusal":
        status = "refused"
    elif reply.output is not None:
        text = absence_ai.AbsenceText.model_validate(reply.output).riassunto
        wrong = absence_ai.check_numbers(text, facts)
        violations = [{"where": "riassunto", "rule": "numero_non_corrispondente",
                       "detail": f"{wrong} non compaiono nei dati"}] if wrong else []  # fmt: skip
        validation = {"first": {"statements_checked": 1, "violations": violations}}
        status = "partial" if wrong else "validated"
        output = {"riassunto": None if wrong else text}
    else:
        validation = {"errore": reply.error or "risposta vuota"}
    cost = cost_usd(model, reply.usage).quantize(Decimal("0.000001"))
    repo.save_ai_comment(
        AiCommentRow(
            created_at=t, kind="assenza", instrument=SUBJECT, snapshot_id=None,
            fingerprint=fp, model=model, effort=req.effort,
            prompt_version=absence_ai.PROMPT_VERSION, mode="subito", status=status,
            evidence_pack=facts, output=output, validation=validation,
            input_tokens=reply.usage.input_tokens, output_tokens=reply.usage.output_tokens,
            cache_read_tokens=reply.usage.cache_read_tokens,
            cache_write_tokens=reply.usage.cache_write_tokens, cost_usd=cost,
        )
    )  # fmt: skip
    text_out = (output or {}).get("riassunto")
    return {
        "testo": text_out,
        "riusato": False,
        "costo_usd": float(cost),
        "dati": facts,
        "nota": None if text_out else "riassunto non mostrato: numeri non verificati o errore",
    }
