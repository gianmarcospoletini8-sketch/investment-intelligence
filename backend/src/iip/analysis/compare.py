"""Confronto ragionato tra due titoli, dal database (ADR 0084)."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any

from iip.ai import compare_ai
from iip.ai.card_pack import build_card_pack
from iip.ai.decision_ai import card_of
from iip.ai.llm import StructuredClient
from iip.ai.one_shot import run_once
from iip.config import Settings
from iip.db.repository import Repository
from iip.engines import compare
from iip.engines.decision.judge import NOT_EVALUABLE

NOTE = (
    "Stesse voci delle due schede decisionali piu' recenti. 'Meglio' e' deciso da Python solo "
    "dove la direzione e' chiara (per esempio ROIC piu' alto, debito piu' basso); valori e "
    "prezzo di ingresso dipendono dalle ipotesi. Non e' un consiglio di acquisto."
)


def _card(repo: Repository, instrument: str) -> dict[str, Any]:
    rows = repo.decision_history(instrument, limit=1)
    if not rows:
        raise LookupError(f"nessuna scheda decisionale per {instrument}")
    return card_of(rows[-1])


def _items(card: dict[str, Any]) -> dict[str, dict[str, Any]]:
    pack = build_card_pack(card, card["calc_run_id"])
    return {e.id: {"label": e.label, "text": e.text, "value": e.value} for e in pack.evidence}


def view(repo: Repository, a: str, b: str) -> dict[str, Any]:
    if a == b:
        raise ValueError("scegli due titoli diversi")
    ca, cb = _card(repo, a), _card(repo, b)
    out = compare.table(_items(ca), _items(cb))
    return out | {
        "a": a,
        "b": b,
        "schede": {a: ca["as_of"], b: cb["as_of"]},
        "valutabili": ca.get("judgment") != NOT_EVALUABLE and cb.get("judgment") != NOT_EVALUABLE,
        "nota": NOTE,
    }


def explain(
    repo: Repository,
    client: StructuredClient,
    settings: Settings,
    a: str,
    b: str,
    now: Callable[[], datetime],
) -> dict[str, Any]:
    """Claude (modello delle analisi di routine) spiega i compromessi tra i due titoli."""
    v = view(repo, a, b)
    if not v["valutabili"]:
        raise ValueError("una delle due schede non e' valutabile: niente da confrontare")
    facts = compare_ai.facts_for(a, b, v)
    req = compare_ai.compare_request(settings.ai_model_routine, settings.ai_comment_effort, facts)
    return run_once(
        repo, client, settings, kind="confronto", subject=f"{a}|{b}", facts=facts, req=req,
        prompt_version=compare_ai.PROMPT_VERSION, at=now(),
        parse=lambda raw: compare_ai.parse(raw, facts),
    )  # fmt: skip
