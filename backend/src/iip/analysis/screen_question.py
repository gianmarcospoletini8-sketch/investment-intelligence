"""Domanda in italiano -> screen (ADR 0128): Claude traduce, Python valida ed esegue."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any

from iip.ai import screen_ai
from iip.ai.llm import StructuredClient
from iip.ai.one_shot import run_once
from iip.config import Settings
from iip.db.repository import Repository

SUBJECT = "SCREENER"
NOTE = (
    "Traduzione automatica della domanda nei campi dello screener: controlla i filtri prima di "
    "usarla. Le soglie per parole vaghe ('poco indebitate') sono scelte dall'AI e dichiarate. "
    "I risultati li calcola Python sui dati salvati. Non e' un consiglio di investimento."
)


def clean(question: str) -> str:
    q = " ".join(question.split())
    if len(q) < 5:
        raise ValueError("scrivi una domanda di almeno qualche parola")
    if len(q) > screen_ai.MAX_QUESTION:
        raise ValueError(f"domanda troppo lunga (massimo {screen_ai.MAX_QUESTION} caratteri)")
    return q


def translate(
    repo: Repository,
    client: StructuredClient,
    settings: Settings,
    question: str,
    now: Callable[[], datetime],
) -> dict[str, Any]:
    q = clean(question)
    facts = {"domanda": q.lower(), "campi": sorted(f["campo"] for f in screen_ai.catalog())}
    out = run_once(
        repo, client, settings, kind="domanda", subject=SUBJECT, facts=facts,
        req=screen_ai.request(settings.ai_model_routine, "low", q),
        prompt_version=screen_ai.PROMPT_VERSION, at=now(), parse=screen_ai.parse,
    )  # fmt: skip
    if not out.get("testo"):
        raise ValueError("non sono riuscito a tradurre la domanda in filtri validi: riformulala")
    return {**out["testo"], "riusato": out["riusato"], "costo_usd": out["costo_usd"], "nota": NOTE}
