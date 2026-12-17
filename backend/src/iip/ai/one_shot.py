"""Chiamata AI singola su numeri gia' calcolati, con verifica, riuso e costo (ADR 0084).

Schema comune a "cosa mi sono perso", "confronto ragionato" e "bilancio del trimestre":
stessi dati, modello e istruzioni = testo riusato senza nuova chiamata; limite mensile
controllato prima; ogni numero del testo deve comparire nei dati (ADR 0081), altrimenti
il testo non viene mostrato e la riga e' salvata come ``partial``.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from datetime import datetime
from decimal import Decimal
from typing import Any

from iip.ai.analyst import BudgetExceededError, month_start
from iip.ai.llm import Request, StructuredClient, cost_usd, worst_case_usd
from iip.config import Settings
from iip.db.repository import Repository
from iip.db.schema import AiCommentRow

# output grezzo -> (testo da mostrare, numeri non trovati nei dati)
Parse = Callable[[dict[str, Any]], tuple[dict[str, Any], list[str]]]


def fingerprint(facts: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(facts, sort_keys=True).encode()).hexdigest()


def run_once(
    repo: Repository,
    client: StructuredClient,
    settings: Settings,
    *,
    kind: str,
    subject: str,
    facts: dict[str, Any],
    req: Request,
    prompt_version: str,
    at: datetime,
    parse: Parse,
) -> dict[str, Any]:
    fp = fingerprint(facts)
    for prev in repo.ai_comments(subject, kind, limit=20, statuses=("validated",)):
        if (prev.fingerprint, prev.model, prev.prompt_version) == (fp, req.model, prompt_version):
            return {"testo": prev.output, "riusato": True, "costo_usd": 0.0, "dati": facts}
    worst = worst_case_usd(req.model, req.prompt_chars(), req.max_tokens)
    spent = repo.ai_spend_since(month_start(at))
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
        try:
            parsed, wrong = parse(reply.output)
        except ValueError as exc:  # schema non rispettato
            validation = {"errore": str(exc)[:300]}
        else:
            detail = f"{wrong} non compaiono nei dati"
            violations = (
                [{"where": kind, "rule": "numero_non_corrispondente", "detail": detail}]
                if wrong
                else []
            )
            validation = {"first": {"statements_checked": 1, "violations": violations}}
            status = "partial" if wrong else "validated"
            output = None if wrong else parsed
    else:
        validation = {"errore": reply.error or "risposta vuota"}
    cost = cost_usd(req.model, reply.usage).quantize(Decimal("0.000001"))
    repo.save_ai_comment(
        AiCommentRow(
            created_at=at, kind=kind, instrument=subject, snapshot_id=None,
            fingerprint=fp, model=req.model, effort=req.effort,
            prompt_version=prompt_version, mode="subito", status=status,
            evidence_pack=facts, output=output, validation=validation,
            input_tokens=reply.usage.input_tokens, output_tokens=reply.usage.output_tokens,
            cache_read_tokens=reply.usage.cache_read_tokens,
            cache_write_tokens=reply.usage.cache_write_tokens, cost_usd=cost,
        )
    )  # fmt: skip
    return {
        "testo": output,
        "riusato": False,
        "costo_usd": float(cost),
        "dati": facts,
        "nota": None if output else "testo non mostrato: numeri non verificati o errore",
    }
