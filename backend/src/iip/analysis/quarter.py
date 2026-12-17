"""Bilancio del trimestre personale, dal database (ADR 0085)."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime
from typing import Any

from iip.ai import quarter_ai
from iip.ai.llm import StructuredClient
from iip.ai.one_shot import run_once
from iip.analysis.paper import Market, _excess, journal_patterns, ledger, local_day
from iip.config import Settings
from iip.core.watchlist import Watchlist
from iip.db.repository import Repository
from iip.engines.paper import quarter

NOTE = (
    "Trimestre solare. Rendimenti in euro con dividendi; benchmark del portafoglio simulato. "
    "Esito di una decisione = rendimento del titolo meno quello del benchmark dal giorno della "
    "decisione a fine trimestre (o a oggi, se il trimestre e' in corso). Con poche decisioni "
    "i numeri dicono poco."
)


def _pick(today: date, year: int | None, q: int | None) -> tuple[int, int]:
    if year is None or q is None:
        return quarter.last_closed(today)
    return year, q


def view(
    repo: Repository,
    wl: Watchlist,
    settings: Settings,
    as_of: datetime,
    year: int | None = None,
    q: int | None = None,
) -> dict[str, Any]:
    today = local_day(as_of)
    y, qq = _pick(today, year, q)
    start, end = quarter.bounds(y, qq)
    if start > today:
        raise ValueError("trimestre futuro")
    stop = min(end, today)
    journal = [r for r in repo.journal() if start <= r.decided <= stop]
    curve, trades = [], []
    if repo.paper_orders():
        res, _, _ = ledger(repo, wl, as_of, settings)
        curve, trades = res.curve, res.trades
    decisions = [r for r in journal if r.kind == "decisione"]
    outcomes = []
    if decisions:
        w = settings.paper_benchmark
        market = Market(repo, wl, {r.instrument for r in decisions} | set(w), as_of)
        for d in decisions:
            outcomes.append(
                {
                    "titolo": d.instrument,
                    "azione": d.action or "aspetto",
                    "giorno": d.decided.isoformat(),
                    "rendimento": market.ret(d.instrument, d.decided, stop),
                    "eccesso": _excess(market, w, d.instrument, d.decided, stop),
                }
            )
    habits = [
        p["label"] for p in journal_patterns(repo, wl, as_of, settings)["abitudini"] if p["found"]
    ]
    out = quarter.review(
        start, stop, curve, trades,
        [{"kind": r.kind, "action": r.action} for r in journal], outcomes, habits,
    )  # fmt: skip
    return out | {
        "trimestre": f"{y}-T{qq}",
        "anno": y,
        "numero": qq,
        "in_corso": end > today,
        "as_of": as_of.isoformat(),
        "nota": NOTE,
    }


def explain(
    repo: Repository,
    client: StructuredClient,
    wl: Watchlist,
    settings: Settings,
    now: Callable[[], datetime],
    year: int | None = None,
    q: int | None = None,
) -> dict[str, Any]:
    """Claude (modello delle analisi di routine) rilegge il trimestre; stessi numeri = riuso."""
    t = now()
    v = view(repo, wl, settings, t, year, q)
    if v["vuoto"]:
        raise ValueError("nessun ordine e nessuna voce del diario nel trimestre")
    facts = quarter_ai.facts_for(v["trimestre"], v)
    req = quarter_ai.quarter_request(settings.ai_model_routine, settings.ai_comment_effort, facts)
    return run_once(
        repo, client, settings, kind="bilancio", subject=f"BILANCIO:{v['trimestre']}",
        facts=facts, req=req, prompt_version=quarter_ai.PROMPT_VERSION, at=t,
        parse=lambda raw: quarter_ai.parse(raw, facts),
    )  # fmt: skip
