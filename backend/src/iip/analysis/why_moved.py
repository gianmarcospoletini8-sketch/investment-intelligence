"""Perche' si e' mosso un titolo, dal database (ADR 0082)."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any

from iip.ai import move_ai
from iip.ai.analyst import BudgetExceededError, month_start
from iip.ai.llm import StructuredClient, cost_usd, worst_case_usd
from iip.analysis.series import load_series
from iip.config import Settings
from iip.core.watchlist import Watchlist
from iip.db.repository import Repository
from iip.db.schema import AiCommentRow
from iip.engines.news import why_moved as wm
from iip.engines.series.returns import ReturnKind

# Settore della watchlist -> ETF settoriale USA (SPDR), anche per i titoli europei
SECTOR_ETF = {
    "Tecnologia": "XLK",
    "Finanza": "XLF",
    "Energia": "XLE",
    "Sanita'": "XLV",
    "Consumi discrezionali": "XLY",
    "Beni di consumo": "XLP",
    "Industria": "XLI",
    "Materiali": "XLB",
    "Servizi pubblici": "XLU",
    "Immobiliare": "XLRE",
    "Comunicazioni": "XLC",
}
MARKET = {"US": "SPY", "EU": "EXSA"}
NOTE = (
    "Rendimenti con dividendi. Mercato: SPY per i titoli USA, EXSA per quelli europei; "
    "settore: ETF settoriale USA (anche per i titoli europei, come approssimazione). Pesi "
    "stimati sui 250 giorni prima del periodo. Python calcola, l'AI scrive solo il commento."
)


def _levels(repo: Repository, wl: Watchlist, instrument: str, as_of: datetime) -> dict[Any, float]:
    item = wl.instrument(instrument)
    prefs = list(item.sources) if item else ["yfinance"]
    try:
        s, _ = load_series(repo, instrument, prefs, as_of, 2)
    except ValueError:
        return {}
    return dict(s.levels(ReturnKind.TOTAL))


def view(repo: Repository, wl: Watchlist, instrument: str, as_of: datetime) -> dict[str, Any]:
    item = wl.instrument(instrument)
    if item is None:
        raise LookupError(f"titolo sconosciuto: {instrument}")
    market_id = item.benchmark or MARKET["US" if item.currency == "USD" else "EU"]
    sector_id = SECTOR_ETF.get(item.sector or "")
    stock = _levels(repo, wl, instrument, as_of)
    market = _levels(repo, wl, market_id, as_of)
    sector = _levels(repo, wl, sector_id, as_of) if sector_id else {}
    out = wm.decompose(stock, market, sector or None) if stock and market else {
        "stato": "non_valutabile", "motivo": "prezzi del titolo o del mercato mancanti",
    }  # fmt: skip
    news = [
        {"giorno": n.published_at.date().isoformat(), "titolo": n.headline}
        for n in repo.news_items(instrument, as_of, since=as_of - timedelta(days=31), limit=30)
    ]
    return out | {
        "instrument": instrument,
        "mercato": market_id,
        "settore": sector_id if sector else None,
        "notizie": news,
        "as_of": as_of.isoformat(),
        "nota": NOTE,
    }


def explain(
    repo: Repository,
    client: StructuredClient,
    wl: Watchlist,
    settings: Settings,
    instrument: str,
    days: int,
    now: Callable[[], datetime],
) -> dict[str, Any]:
    """Due righe di Claude Haiku sul periodo scelto; stesso giorno e periodo = testo riusato."""
    t = now()
    v = view(repo, wl, instrument, t)
    if v.get("stato") != "ok":
        raise ValueError(v.get("motivo", "movimento non calcolabile"))
    period = next((p for p in v["periodi"] if p["giorni"] == days), None)
    if period is None:
        raise ValueError(f"periodo non previsto: {days} giorni")
    since = period["dal"]
    headlines = [n["titolo"] for n in v["notizie"] if n["giorno"] > since]
    facts = move_ai.facts_for(instrument, period, headlines)
    model = settings.ai_model_news
    fp = hashlib.sha256(json.dumps(facts, sort_keys=True).encode()).hexdigest()
    for prev in repo.ai_comments(instrument, "movimento", limit=20, statuses=("validated",)):
        if (prev.fingerprint, prev.model, prev.prompt_version) == (
            fp, model, move_ai.PROMPT_VERSION
        ):  # fmt: skip
            return {"testo": (prev.output or {}).get("spiegazione"), "riusato": True,
                    "costo_usd": 0.0, "dati": facts}  # fmt: skip
    req = move_ai.move_request(model, facts)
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
        text = move_ai.MoveText.model_validate(reply.output).spiegazione
        wrong = move_ai.check_numbers(text, facts)
        violations = [{"where": "spiegazione", "rule": "numero_non_corrispondente",
                       "detail": f"{wrong} non compaiono nei dati"}] if wrong else []  # fmt: skip
        validation = {"first": {"statements_checked": 1, "violations": violations}}
        status = "partial" if wrong else "validated"
        output = {"spiegazione": None if wrong else text}
    else:
        validation = {"errore": reply.error or "risposta vuota"}
    cost = cost_usd(model, reply.usage).quantize(Decimal("0.000001"))
    repo.save_ai_comment(
        AiCommentRow(
            created_at=t, kind="movimento", instrument=instrument, snapshot_id=None,
            fingerprint=fp, model=model, effort=req.effort,
            prompt_version=move_ai.PROMPT_VERSION, mode="subito", status=status,
            evidence_pack=facts, output=output, validation=validation,
            input_tokens=reply.usage.input_tokens, output_tokens=reply.usage.output_tokens,
            cache_read_tokens=reply.usage.cache_read_tokens,
            cache_write_tokens=reply.usage.cache_write_tokens, cost_usd=cost,
        )
    )  # fmt: skip
    text_out = (output or {}).get("spiegazione")
    return {
        "testo": text_out,
        "riusato": False,
        "costo_usd": float(cost),
        "dati": facts,
        "nota": None if text_out else "commento non mostrato: numeri non verificati o errore",
    }
