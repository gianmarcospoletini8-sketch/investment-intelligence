"""Report settimanale dal database (Fase 5.6, ADR 0037).

Flusso:
1. ``prepare_weekly``: dopo la chiusura del venerdi' (o alla prima esecuzione successiva)
   Python calcola i fatti della settimana e li salva; se c'e' la chiave di Claude e il
   limite di spesa lo permette, invia il commento in blocco (Sonnet, meta' prezzo).
2. ``deliver_weekly``: dal sabato alle 8 registra il commento di Claude se il blocco e'
   finito e manda il messaggio su Telegram. Se a mezzogiorno di sabato Claude non ha
   ancora risposto, parte il report con i soli numeri di Python (il commento resta
   visibile nella pagina quando arriva).

Il worker chiama ``deliver_weekly`` ogni mezz'ora tra un aggiornamento e l'altro: con
nessun report in attesa e' una sola lettura dal database.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import replace
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

from iip.ai.analyst import month_start
from iip.ai.decision_ai import evaluate_reply
from iip.ai.llm import Reply, StructuredClient, Usage, worst_case_usd
from iip.ai.weekly_report import PROMPT_VERSION, build_report_pack, report_request
from iip.analysis.paper import journal_view, paper_state
from iip.analysis.screener import default_universe
from iip.analysis.series import load_series
from iip.config import Settings
from iip.core.watchlist import Watchlist
from iip.db.repository import Repository
from iip.db.schema import AiBatchRow, AiCommentRow, WeeklyReportRow, WeeklyReportSentRow
from iip.engines.ai_usage import routine_model
from iip.engines.report.weekly import (
    MAX_ALERT_LINES,
    MODEL_VERSION,
    ai_wait_over,
    buy_zone,
    card_changes,
    curve_change,
    fingerprint,
    format_message,
    may_send,
    period_return,
    top_moves,
    week_end_for,
    week_start,
)
from iip.engines.series.returns import ReturnKind

log = logging.getLogger("iip")
ROME = ZoneInfo("Europe/Rome")
BATCH_MAX_AGE_DAYS = 29

Sender = Callable[[str], None]


def _close(day: date) -> datetime:
    """Fine della giornata di Roma: i dati noti a quell'ora."""
    return datetime.combine(day, time(23, 59), tzinfo=ROME)


def _card(r: Any) -> dict[str, Any]:
    card = r.card or {}
    return {
        "as_of": r.as_of.isoformat(),
        "judgment": r.judgment,
        "zone": r.zone,
        "zone_label": card.get("zone_label"),
        "base": float(r.base_value) if r.base_value is not None else None,
        "price": float(r.price) if r.price is not None else None,
        "entry": float(r.entry_price) if r.entry_price is not None else None,
        "currency": r.currency,
    }


def _moves(
    repo: Repository, wl: Watchlist, ids: list[str], start: date, end: date
) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for iid in ids:
        item = wl.instrument(iid)
        if item is None:
            continue
        try:
            series, _ = load_series(repo, iid, list(item.sources), _close(end), 1)
        except ValueError:
            continue
        r = period_return(series.levels(ReturnKind.TOTAL), start, end)
        if r is not None:
            out[iid] = r
    return out


def gather_facts(
    repo: Repository, wl: Watchlist, settings: Settings, week_end: date, now: datetime
) -> dict[str, Any]:
    """I fatti della settimana, tutti calcolati da Python con i dati noti a venerdi'."""
    start = week_start(week_end)
    end_dt = _close(week_end)
    universe = default_universe(wl)
    refs = sorted(
        {i.id for i in wl.instruments if i.riferimento}
        | {i.benchmark for i in wl.instruments if i.benchmark}
    )
    moves = _moves(repo, wl, universe, start, week_end)
    up, down = top_moves(moves)
    before = {r.instrument: _card(r) for r in repo.latest_decisions(_close(start))}
    after = {r.instrument: _card(r) for r in repo.latest_decisions(end_dt)}
    alerts = [a for a in repo.recent_alerts(_close(start)) if a.created_at <= end_dt]
    facts: dict[str, Any] = {
        "versione_modello": MODEL_VERSION,
        "creato": now.isoformat(),
        "dal": (start + timedelta(days=1)).isoformat(),
        "al": week_end.isoformat(),
        "titoli_con_prezzi": len(moves),
        "migliori": up,
        "peggiori": down,
        "riferimenti": _moves(repo, wl, refs, start, week_end),
        "schede_cambiate": card_changes(before, after),
        "in_zona_acquisto": buy_zone(after),
        "avvisi": {
            "totale": len(alerts),
            "per_tipo": _count(a.kind for a in alerts),
            "testi": [a.text for a in alerts[:MAX_ALERT_LINES]],
        },
        "simulato": None,
        "da_rivedere": [],
        "spesa_ai": {
            "spesa": float(repo.ai_spend_since(month_start(now))),
            "limite": settings.ai_monthly_budget_usd,
        },
    }
    if repo.paper_orders():
        state = paper_state(repo, wl, end_dt, settings)
        facts["simulato"] = {
            "valore_eur": state.get("nav"),
            "totale": state.get("total_return"),
            "benchmark_totale": state.get("benchmark_return"),
            "settimana": curve_change(state.get("curve") or [], start),
        }
    if repo.journal():
        facts["da_rivedere"] = journal_view(repo, wl, end_dt, settings)["da_rivedere"]
    return facts


def _count(kinds: Any) -> dict[str, int]:
    out: dict[str, int] = {}
    for k in kinds:
        out[k] = out.get(k, 0) + 1
    return out


def _previous_ai(repo: Repository, before: date) -> dict[str, Any] | None:
    for r in repo.ai_comments(instrument="REPORT", kind="report", limit=5):
        if r.output and r.evidence_pack.get("as_of", "") < before.isoformat():
            return r.output
    return None


def prepare_weekly(
    repo: Repository,
    wl: Watchlist,
    settings: Settings,
    client: StructuredClient | None,
    now: Callable[[], datetime],
    force: bool = False,
) -> dict[str, Any]:
    """Calcola e salva il report della settimana appena chiusa; invia il commento in blocco.

    Una sola volta per settimana; ``force`` lo rifa' (nuova riga, la vecchia resta)."""
    t = now()
    week_end = week_end_for(t.astimezone(ROME))
    existing = repo.weekly_report_for(week_end)
    if existing is not None and not force:
        return {"preparato": False, "motivo": "report di questa settimana gia' preparato"}
    facts = gather_facts(repo, wl, settings, week_end, t)
    batch_id, note, model, reduced = None, "", "", False
    if client is None:
        note = "chiave di Claude non configurata"
    else:
        pack = build_report_pack(facts)
        spent = repo.ai_spend_since(month_start(t))
        model, reduced = routine_model(
            settings.ai_model_report, spent, settings.ai_monthly_budget_usd,
            settings.ai_downgrade_share,
        )  # fmt: skip
        req = report_request(model, settings.ai_comment_effort, pack, _previous_ai(repo, week_end))
        worst = worst_case_usd(model, req.prompt_chars(), req.max_tokens, batch=True)
        if spent + worst > Decimal(str(settings.ai_monthly_budget_usd)):
            note = "limite di spesa AI del mese raggiunto"
        else:
            try:
                provider_id = client.submit({"report": req})
                batch_id = repo.save_ai_batch(
                    AiBatchRow(
                        created_at=t,
                        provider_id=provider_id,
                        kind="report",
                        model=model,
                        items={
                            "report": {"messages": req.messages, "week_end": week_end.isoformat()}
                        },
                    )
                )
            except Exception as exc:  # l'AI non deve fermare il report
                note = f"invio a Claude non riuscito: {exc}"
                log.warning("report settimanale: %s", note)
    rid = repo.save_weekly_report(
        WeeklyReportRow(
            created_at=t,
            week_end=week_end,
            facts=facts,
            fingerprint=fingerprint(facts),
            batch_id=batch_id,
            ai_note=note,
        )
    )
    out: dict[str, Any] = {
        "preparato": True,
        "report": rid,
        "settimana": week_end.isoformat(),
        "nota_ai": note,
    }
    if reduced:  # spesa del mese vicina al limite: modello di un gradino sotto (ADR 0057)
        out["modello_ridotto"] = model
    return out


def _collect_ai(
    repo: Repository,
    client: StructuredClient | None,
    settings: Settings,
    report: WeeklyReportRow,
    t: datetime,
) -> tuple[AiCommentRow | None, bool]:
    """(commento registrato, ancora in attesa)."""
    if report.batch_id is None:
        return None, False
    done = repo.ai_comment_for_batch(report.batch_id)
    if done is not None:
        return done, False
    batch = repo.ai_batch(report.batch_id)
    if batch is None or client is None:
        return None, False
    pack = build_report_pack(report.facts)
    req = replace(
        report_request(batch.model, settings.ai_comment_effort, pack, None),
        messages=batch.items["report"]["messages"],
    )
    state = client.state(batch.provider_id)
    expired = t - batch.created_at > timedelta(days=BATCH_MAX_AGE_DAYS)
    if not state.ended and not expired:
        return None, True
    replies = client.results(batch.provider_id, {"report": req}) if state.ended else {}
    reply = replies.get("report") or Reply(
        output=None,
        stop_reason=None,
        model=req.model,
        usage=Usage(),
        error="nessun esito nel blocco" if state.ended else "blocco scaduto senza esito",
    )
    out = evaluate_reply(req, pack, reply, batch=True)
    row = AiCommentRow(
        created_at=t,
        kind="report",
        instrument="REPORT",
        snapshot_id=None,
        fingerprint=report.fingerprint,
        model=req.model,
        effort=req.effort,
        prompt_version=PROMPT_VERSION,
        mode="blocco",
        status=out.status,
        batch_id=batch.id,
        evidence_pack=pack.model_dump(mode="json"),
        output=out.output,
        validation=out.validation,
        input_tokens=out.usage.input_tokens,
        output_tokens=out.usage.output_tokens,
        cache_read_tokens=out.usage.cache_read_tokens,
        cache_write_tokens=out.usage.cache_write_tokens,
        cost_usd=out.cost.quantize(Decimal("0.000001")),
    )
    repo.save_ai_comment(row)
    return row, False


def deliver_weekly(
    repo: Repository,
    settings: Settings,
    client: StructuredClient | None,
    now: Callable[[], datetime],
    send: Sender | None,
    force: bool = False,
) -> dict[str, Any]:
    """Registra il commento di Claude se pronto e manda il report del sabato (una volta)."""
    t = now()
    local = t.astimezone(ROME)
    reports = repo.weekly_reports(limit=1)
    if not reports:
        return {"inviato": False, "motivo": "nessun report preparato"}
    report = reports[0]
    ai_row, waiting = _collect_ai(repo, client, settings, report, t)
    week_end = report.week_end
    same_week = [r for r in repo.weekly_reports(limit=6) if r.week_end == report.week_end]
    if not force and any(s.sent for r in same_week for s in repo.report_sends(r.id)):
        return {"inviato": False, "motivo": "report gia' inviato"}
    if not force and not may_send(local, week_end):
        return {
            "inviato": False,
            "motivo": "il report parte il sabato mattina",
            "in_attesa_ai": waiting,
        }
    if waiting and not force and not ai_wait_over(local, week_end):
        return {
            "inviato": False,
            "motivo": "in attesa del commento di Claude",
            "in_attesa_ai": True,
        }
    ai_out = (
        ai_row.output if ai_row is not None and ai_row.status in ("validated", "partial") else None
    )
    note = report.ai_note
    if ai_out is None and not note:
        note = "Claude non ha ancora risposto" if waiting else "commento non valido"
    message = format_message(report.facts, ai_out, note)
    sent, send_note = False, ""
    if send is None:
        send_note = "bot Telegram non configurato"
    else:
        try:
            send(message)
            sent = True
        except Exception as exc:  # l'invio non deve fermare gli aggiornamenti
            send_note = f"invio non riuscito: {exc}"
            log.warning("report settimanale: %s", send_note)
    repo.save_report_sent(
        WeeklyReportSentRow(
            created_at=t,
            report_id=report.id,
            with_ai=ai_out is not None,
            sent=sent,
            note=send_note,
            text=message,
        )
    )
    return {"inviato": sent, "report": report.id, "con_ai": ai_out is not None, "nota": send_note}


def report_view(repo: Repository, limit: int = 12) -> dict[str, Any]:
    """Report per la pagina, dal piu' recente."""
    out = []
    for r in repo.weekly_reports(limit=limit):
        ai = repo.ai_comment_for_batch(r.batch_id) if r.batch_id is not None else None
        sends = repo.report_sends(r.id)
        out.append(
            {
                "id": r.id,
                "creato": r.created_at.isoformat(),
                "settimana": r.week_end.isoformat(),
                "fatti": r.facts,
                "ai": {
                    "stato": ai.status if ai else ("in_attesa" if r.batch_id else "assente"),
                    "testo": ai.output if ai else None,
                    "modello": ai.model if ai else None,
                    "costo_usd": float(ai.cost_usd) if ai else None,
                    "frasi_tolte": len(
                        ((ai.validation or {}).get("final") or {}).get("violations", [])
                    )
                    if ai
                    else 0,
                    "nota": r.ai_note,
                },
                "invii": [
                    {
                        "il": s.created_at.isoformat(),
                        "inviato": s.sent,
                        "con_ai": s.with_ai,
                        "nota": s.note,
                    }
                    for s in sends
                ],
                "messaggio": sends[-1].text
                if sends
                else format_message(r.facts, ai.output if ai else None, r.ai_note),
            }
        )
    return {"report": out, "versione_modello": MODEL_VERSION}
