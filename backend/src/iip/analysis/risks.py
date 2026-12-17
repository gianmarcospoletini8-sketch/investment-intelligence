"""Nuovi rischi nel 10-K: lettura, confronto e riassunto AI (ADR 0072)."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from decimal import Decimal
from typing import Any

from iip.ai import risks_ai
from iip.ai.analyst import month_start
from iip.ai.llm import StructuredClient, cost_usd, worst_case_usd
from iip.analysis.segments import sec_cik_of
from iip.config import Settings
from iip.core.watchlist import Watchlist
from iip.dal.adapters.sec_risks import SecRisksAdapter
from iip.dal.contracts import ProviderError
from iip.db.repository import Repository
from iip.db.schema import AiCommentRow, RiskSectionRow
from iip.engines.fundamentals import risks as rk

SHOWN = 30
OK = ("validated", "partial")  # partial: rischi con numeri sbagliati tolti (ADR 0081)


def ingest_risks(
    repo: Repository,
    wl: Watchlist,
    adapter: SecRisksAdapter,
    now: Callable[[], datetime],
    only: list[str] | None = None,
) -> dict[str, Any]:
    """Primo giro: gli ultimi due 10-K. Poi solo i 10-K piu' recenti dell'ultimo letto."""
    wanted = {x.upper() for x in only} if only else None
    out: dict[str, Any] = {}
    errors = tried = 0
    for item in wl.instruments:
        cik = sec_cik_of(item)
        if not cik or not item.subject or item.riferimento:
            continue
        if wanted is not None and item.id.upper() not in wanted:
            continue
        tried += 1
        try:
            filings = adapter.filings(cik)
            done = repo.risk_accessions(item.subject)
            if not done:
                todo = filings[:2]
            else:
                newest = max((f["filed"] for f in filings if f["accession"] in done), default=None)
                todo = [
                    f
                    for f in filings
                    if f["accession"] not in done and (newest is None or f["filed"] > newest)
                ]
            added = sum(repo.add_risk_section(adapter.read(cik, item.subject, f)) for f in todo)
            out[item.id] = {"nuove": added}
        except ProviderError as exc:
            out[item.id] = {"errore": str(exc)[:200]}
            errors += 1
    if tried and errors == tried:
        raise ProviderError(f"rischi: nessun 10-K letto ({out})")
    return {"titoli": out, "errori": errors}


Pair = tuple[RiskSectionRow, RiskSectionRow]


def _pair(repo: Repository, subject: str, as_of: datetime) -> Pair | None:
    rows = repo.risk_sections(subject, as_of, 2)
    return (rows[0], rows[1]) if len(rows) == 2 else None


def _fp(now_row: RiskSectionRow, before: RiskSectionRow) -> str:
    return f"{before.accession}>{now_row.accession}"


def summarize(
    repo: Repository,
    client: StructuredClient,
    settings: Settings,
    wl: Watchlist,
    now: Callable[[], datetime],
) -> dict[str, Any]:
    """Riassunto AI dei paragrafi nuovi, una volta per coppia di 10-K."""
    model = settings.ai_model_news
    out: dict[str, Any] = {}
    for item in wl.instruments:
        if not item.subject or item.riferimento:
            continue
        t = now()
        pair = _pair(repo, item.subject, t)
        if pair is None:
            continue
        cur, prev = pair
        fp = _fp(cur, prev)
        done = repo.ai_comments(item.id, "rischi", limit=5, statuses=OK)
        if any(r.fingerprint == fp and r.prompt_version == risks_ai.PROMPT_VERSION for r in done):
            continue
        d = rk.diff(list(prev.paragraphs), list(cur.paragraphs))
        if not d.new:
            out[item.id] = "nessun paragrafo nuovo"
            continue
        req = risks_ai.risks_request(model, item.id, [cur.paragraphs[i] for i in d.new])
        worst = worst_case_usd(model, req.prompt_chars(), req.max_tokens)
        if repo.ai_spend_since(month_start(t)) + worst > Decimal(
            str(settings.ai_monthly_budget_usd)
        ):
            out[item.id] = "limite mensile AI raggiunto"
            break
        reply = client.call(req)
        output: dict[str, Any] | None = None
        status = "error"
        validation: dict[str, Any] = {"errore": reply.error or "risposta vuota"}
        if reply.stop_reason == "refusal":
            status = "refused"
        elif reply.output is not None:
            clean, validation = risks_ai.check_numbers(
                risks_ai.RiskSummary.model_validate(reply.output),
                [cur.paragraphs[i] for i in d.new],
            )
            output = clean.model_dump(mode="json")
            status = "partial" if validation["first"]["violations"] else "validated"
        repo.save_ai_comment(
            AiCommentRow(
                created_at=t, kind="rischi", instrument=item.id, snapshot_id=None,
                fingerprint=fp, model=model, effort=req.effort,
                prompt_version=risks_ai.PROMPT_VERSION, mode="subito", status=status,
                evidence_pack={"prima": prev.accession, "dopo": cur.accession,
                               "paragrafi": list(d.new[: risks_ai.MAX_PARAGRAPHS])},
                output=output, validation=validation,
                input_tokens=reply.usage.input_tokens, output_tokens=reply.usage.output_tokens,
                cache_read_tokens=reply.usage.cache_read_tokens,
                cache_write_tokens=reply.usage.cache_write_tokens,
                cost_usd=cost_usd(model, reply.usage).quantize(Decimal("0.000001")),
            )
        )  # fmt: skip
        out[item.id] = status
    return out


def risks_view(repo: Repository, wl: Watchlist, instrument: str, as_of: datetime) -> dict[str, Any]:
    item = wl.instrument(instrument)
    if item is None:
        raise LookupError(f"titolo sconosciuto: {instrument}")
    base: dict[str, Any] = {
        "instrument": instrument,
        "as_of": as_of.isoformat(),
        "model_version": rk.MODEL_VERSION,
        "nota": (
            "Confronto automatico dei paragrafi della sezione 'Risk Factors' (Item 1A) degli "
            "ultimi due 10-K: nuovi = senza un paragrafo simile l'anno prima. Il riassunto, "
            "se c'e', e' scritto da Claude leggendo solo quei paragrafi."
        ),
    }
    if not item.subject or not sec_cik_of(item):
        return base | {"stato": "non_valutabile", "motivo": "solo per i 10-K depositati alla SEC"}
    pair = _pair(repo, item.subject, as_of)
    if pair is None:
        return base | {
            "stato": "non_valutabile",
            "motivo": "servono due 10-K letti con la sezione dei rischi",
        }
    cur, prev = pair
    d = rk.diff(list(prev.paragraphs), list(cur.paragraphs))
    ai = next(
        (
            r
            for r in repo.ai_comments(instrument, "rischi", limit=5, statuses=OK)
            if r.fingerprint == _fp(cur, prev) and r.created_at <= as_of
        ),
        None,
    )
    return base | {
        "stato": "ok",
        "dopo": {"deposito": cur.accession, "esercizio": _iso(cur), "parole": d.words_now},
        "prima": {"deposito": prev.accession, "esercizio": _iso(prev), "parole": d.words_before},
        "paragrafi_dopo": len(cur.paragraphs),
        "nuovi": [{"n": i + 1, "testo": cur.paragraphs[i][:600]} for i in d.new[:SHOWN]],
        "quanti_nuovi": len(d.new),
        "quanti_rimossi": len(d.removed),
        "rimossi": [prev.paragraphs[i][:300] for i in d.removed[:10]],
        "riassunto": ai.output if ai else None,
        "riassunto_modello": ai.model if ai else None,
    }


def _iso(r: RiskSectionRow) -> str | None:
    return r.report_date.isoformat() if r.report_date else None
