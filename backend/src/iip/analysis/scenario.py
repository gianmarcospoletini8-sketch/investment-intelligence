"""Scenario a parole (ADR 0063): Claude traduce, Python calcola."""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from datetime import datetime
from decimal import Decimal
from typing import Any

from iip.ai import scenario_ai
from iip.ai.analyst import BudgetExceededError, month_start
from iip.ai.llm import StructuredClient, cost_usd, worst_case_usd
from iip.analysis import sensitivity
from iip.analysis.paper import holdings_eur
from iip.config import Settings
from iip.core.watchlist import Watchlist
from iip.db.repository import Repository
from iip.db.schema import AiCommentRow
from iip.engines.portfolio import scenario as sc

OK = ("validated",)
DISCLAIMER = (
    "Stima che combina gli shock con le sensibilita' degli ultimi 3 anni: un ordine di "
    "grandezza, non una previsione. Strumento di ricerca, non consulenza finanziaria."
)


def _fingerprint(text: str) -> str:
    return hashlib.sha256(" ".join(text.lower().split()).encode()).hexdigest()


def translate(
    repo: Repository,
    client: StructuredClient,
    settings: Settings,
    text: str,
    now: Callable[[], datetime],
) -> tuple[AiCommentRow, bool]:
    """Shock dello scenario da Claude; la stessa frase con lo stesso modello non si richiede
    due volte. Ritorna (riga, riusata)."""
    text = text.strip()
    if len(text) < 5:
        raise ValueError("descrivi lo scenario in almeno qualche parola")
    if len(text) > scenario_ai.MAX_TEXT:
        raise ValueError(f"scenario troppo lungo: al massimo {scenario_ai.MAX_TEXT} caratteri")
    model = settings.ai_model_routine
    fp = _fingerprint(text)
    for prev in repo.ai_comments("SCENARIO", "scenario", limit=200, statuses=OK):
        if (prev.fingerprint, prev.model, prev.prompt_version) == (
            fp, model, scenario_ai.PROMPT_VERSION
        ):  # fmt: skip
            return prev, True
    req = scenario_ai.scenario_request(model, "low", text)
    t = now()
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
        parsed = scenario_ai.ScenarioShock.model_validate(reply.output)
        shocks, notes = sc.clip(sc.Shocks(**parsed.model_dump(
            include={"mercato_pct", "tassi_pb", "petrolio_pct", "dollaro_pct"})))  # fmt: skip
        output = {**parsed.model_dump(mode="json"), **shocks.model_dump()}
        validation = {"limiti": notes}
        status = "validated"
    else:
        validation = {"errore": reply.error or "risposta vuota"}
    row = AiCommentRow(
        created_at=t,
        kind="scenario",
        instrument="SCENARIO",
        snapshot_id=None,
        fingerprint=fp,
        model=model,
        effort=req.effort,
        prompt_version=scenario_ai.PROMPT_VERSION,
        mode="subito",
        status=status,
        evidence_pack={"testo": text},
        output=output,
        validation=validation,
        input_tokens=reply.usage.input_tokens,
        output_tokens=reply.usage.output_tokens,
        cache_read_tokens=reply.usage.cache_read_tokens,
        cache_write_tokens=reply.usage.cache_write_tokens,
        cost_usd=cost_usd(model, reply.usage).quantize(Decimal("0.000001")),
    )
    repo.save_ai_comment(row)
    return row, False


def impact_view(
    repo: Repository, wl: Watchlist, settings: Settings, as_of: datetime, shocks: sc.Shocks
) -> dict[str, Any]:
    """Impatto degli shock su ogni titolo della watchlist e sul portafoglio simulato."""
    shocks, limits = sc.clip(shocks)
    rows, notes, bench = sensitivity.compute(repo, wl, as_of, settings)
    held, _ = holdings_eur(repo, wl, as_of, settings)
    res = sc.impact(shocks, rows, held or None)
    if not held:
        notes = [*notes, "portafoglio simulato vuoto: solo l'effetto sui singoli titoli"]
    return {
        "as_of": as_of.isoformat(),
        "shock": shocks.model_dump(),
        "limiti": limits,
        "titoli": [m.model_dump(mode="json") for m in res.moves],
        "portafoglio": {
            "movimento": res.portfolio_move,
            "banda": res.portfolio_band,
            "coperto": res.covered_weight,
            "valore_eur": sum(held.values()) if held else None,
        },
        "benchmark_mercato": bench,
        "note": notes + res.notes,
        "versione_modello": sc.MODEL_VERSION,
        "avvertenza": DISCLAIMER,
    }


def ask(
    repo: Repository,
    client: StructuredClient,
    wl: Watchlist,
    settings: Settings,
    text: str,
    as_of: datetime,
    now: Callable[[], datetime],
) -> dict[str, Any]:
    row, reused = translate(repo, client, settings, text, now)
    out: dict[str, Any] = {
        "id": row.id,
        "testo": text.strip(),
        "riusato": reused,
        "stato": row.status,
        "modello": row.model,
        "costo_usd": float(row.cost_usd),
        "traduzione": row.output,
        "nota": (row.validation or {}).get("errore"),
    }
    if row.output is not None:
        shocks = sc.Shocks(**{k: row.output.get(k) for k in sc.Shocks.model_fields})
        out["impatto"] = impact_view(repo, wl, settings, as_of, shocks)
    return out


def history(repo: Repository, limit: int = 20) -> list[dict[str, Any]]:
    return [
        {
            "id": r.id,
            "creato": r.created_at.isoformat(),
            "testo": (r.evidence_pack or {}).get("testo", ""),
            "stato": r.status,
            "traduzione": r.output,
        }
        for r in repo.ai_comments("SCENARIO", "scenario", limit=limit)
    ]
