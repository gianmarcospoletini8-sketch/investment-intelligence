"""Avvisi notturni dal database (ADR 0027).

1. Per ogni titolo confronta l'ultima scheda decisionale con la precedente, se l'ultima
   e' stata salvata negli ultimi giorni (``lookback``): zona di ingresso, il tuo prezzo di
   ingresso, giudizio, valore Base.
2. Correlazioni tra i titoli della watchlist: ultimi 60 giorni contro 2 anni.
3. Toglie quanto gia' inviato o ripetuto entro 7 giorni, compone un solo messaggio e lo
   passa a ``send`` (il bot Telegram, fornito da chi chiama). Ogni avviso nuovo viene
   registrato in ``alert_log``, inviato o no.

4. Con il portafoglio simulato (5.4): VaR oltre la soglia e decisioni del diario arrivate
   alla revisione a 3, 6 o 12 mesi.

5. Notizie (ADR 0052): movimento anomalo dell'ultima seduta con le notizie del giorno e
   risultati in arrivo entro una settimana.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from iip.analysis.ai_quality import quality_alerts
from iip.analysis.ai_usage import budget_alerts, key_alerts, month_review_alerts
from iip.analysis.crash_plan import crash_alerts
from iip.analysis.decision import value_change
from iip.analysis.news_moves import news_alerts
from iip.analysis.paper import broken_theses, journal_view, paper_state, ready_waits
from iip.analysis.red_flags import red_flag_alerts
from iip.analysis.screener import default_universe
from iip.analysis.series import load_series
from iip.analysis.tax import expiring_losses
from iip.analysis.year_end import year_end_alerts
from iip.config import Settings
from iip.core.watchlist import Watchlist
from iip.db.repository import Repository
from iip.db.schema import AlertLogRow, DecisionSnapshotRow
from iip.engines.alerts.rules import (
    MODEL_VERSION,
    REPEAT_DAYS,
    Alert,
    CardView,
    card_alerts,
    cooling_alert,
    correlation_alerts,
    format_message,
    review_alert,
    select_new,
    tax_loss_alert,
    thesis_alert,
    var_alert,
)
from iip.engines.paper.thesis import value_text
from iip.engines.series.returns import ReturnKind

log = logging.getLogger("iip")

LOOKBACK = timedelta(days=3)
CORR_YEARS = 3

Sender = Callable[[str], None]
TAX_LOSS_WARN_DAYS = 90  # avviso sulle minusvalenze che scadono entro 3 mesi (ADR 0047)


def _view(r: DecisionSnapshotRow) -> CardView:
    card = r.card or {}
    values = card.get("values") or {}
    return CardView(
        snapshot_id=r.id,
        instrument=r.instrument,
        as_of=r.as_of.isoformat(),
        model_version=r.model_version,
        judgment=r.judgment,
        zone=r.zone,
        zone_label=card.get("zone_label"),
        price=float(card.get("prezzo_quotazione") or r.price),
        currency=card.get("valuta_quotazione") or r.currency,
        base=values.get("base"),
        method=card.get("method"),
    )


def _base_cause(prev: DecisionSnapshotRow, cur: DecisionSnapshotRow) -> str | None:
    change = value_change(prev, cur)
    contrib = (change or {}).get("contributi") or []
    if not contrib:
        return None
    top = max(contrib, key=lambda c: abs(c["change"]))
    amount = f"{top['change']:+,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{top['label'].split(' (')[0].lower()} ({amount} per azione)"


def _card_alerts(repo: Repository, wl: Watchlist, now: datetime) -> list[Alert]:
    targets = repo.entry_targets()
    out: list[Alert] = []
    for iid in default_universe(wl):
        rows = repo.decision_history(iid, limit=2)
        if len(rows) < 2 or rows[1].created_at < now - LOOKBACK:
            continue
        prev, cur = rows
        pe = targets.get(iid)
        out += card_alerts(
            _view(prev),
            _view(cur),
            float(pe.price) if pe is not None and pe.price is not None else None,
            _base_cause(prev, cur),
        )
    return out


def _returns(repo: Repository, wl: Watchlist, as_of: datetime) -> dict[str, dict[date, float]]:
    out: dict[str, dict[date, float]] = {}
    for iid in default_universe(wl):
        item = wl.instrument(iid)
        assert item is not None
        try:
            series, _ = load_series(repo, iid, list(item.sources), as_of, CORR_YEARS)
        except ValueError:
            continue
        levels = series.levels(ReturnKind.TOTAL)
        out[iid] = {d1: x1 / x0 - 1 for (_, x0), (d1, x1) in zip(levels, levels[1:], strict=False)}
    return out


def _paper_alerts(
    repo: Repository, wl: Watchlist, as_of: datetime, settings: Settings
) -> list[Alert]:
    out: list[Alert] = []
    if repo.paper_orders():
        state = paper_state(repo, wl, as_of, settings)
        risk = state.get("rischio")
        if risk:
            a = var_alert(risk["var"], settings.alert_var_threshold, as_of.date())
            if a is not None:
                out.append(a)
    if repo.journal():
        for d in journal_view(repo, wl, as_of, settings)["da_rivedere"]:
            out.append(review_alert(d["id"], d["titolo"], d["mesi"]))
        for b in broken_theses(repo, as_of):
            c = b["condizione"]
            out.append(
                thesis_alert(
                    b["id"],
                    b["titolo"],
                    c.text,
                    value_text(c.metric, c.value),
                    f"{c.metric}:{c.op}:{c.threshold:g}",
                )  # fmt: skip
            )
        for w in ready_waits(repo, as_of):
            out.append(cooling_alert(w["id"], w["titolo"], w["motivi"]))
    out += crash_alerts(repo, wl, Path(settings.watchlist_path), as_of)
    for c in expiring_losses(repo, wl, as_of, settings, TAX_LOSS_WARN_DAYS):
        ideas = [
            f"vendere il {i['share_to_sell']:.0%} di {i['instrument']} "
            f"(risparmio {i['tax_saved_eur']:.0f} euro)"
            for i in c["idee"]
        ]
        out.append(
            tax_loss_alert(c["year"], c["amount_eur"], date.fromisoformat(c["scade"]), ideas)
        )
    return out


def _safe_news_alerts(
    repo: Repository, wl: Watchlist, as_of: datetime, now: datetime
) -> list[Alert]:
    """Gli avvisi sulle notizie non devono mai fermare gli altri."""
    try:
        with repo.s.begin_nested():  # un errore del database non guasta la transazione
            return news_alerts(repo, wl, as_of, now)
    except Exception as exc:  # noqa: BLE001
        log.warning("avvisi sulle notizie non calcolati: %s", exc)
        return []


def evaluate_alerts(
    repo: Repository,
    wl: Watchlist,
    as_of: datetime,
    now: datetime,
    settings: Settings | None = None,
) -> list[Alert]:
    """Tutti gli avvisi candidati, prima di togliere le ripetizioni."""
    out = _card_alerts(repo, wl, now) + correlation_alerts(_returns(repo, wl, as_of))
    if settings is not None:
        out += budget_alerts(repo, settings, now) + month_review_alerts(repo, settings, now)
        out += quality_alerts(repo, settings, now) + key_alerts(settings, now)
        out += year_end_alerts(repo, wl, as_of, settings)
    out += _safe_news_alerts(repo, wl, as_of, now)
    out += red_flag_alerts(repo, wl, as_of)
    if settings is not None:
        out += _paper_alerts(repo, wl, as_of, settings)
    return out


def run_alerts(
    repo: Repository,
    wl: Watchlist,
    as_of: datetime,
    now: Callable[[], datetime],
    send: Sender | None = None,
    save: bool = True,
    repeat_days: int = REPEAT_DAYS,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Avvisi nuovi della notte, inviati in un solo messaggio e registrati. Con
    ``settings`` anche rischio del portafoglio simulato e revisioni del diario."""
    t = now()
    candidates = evaluate_alerts(repo, wl, as_of, t, settings)
    sent_refs = repo.alert_refs([a.ref for a in candidates])
    recent = repo.alert_keys_since(t - timedelta(days=repeat_days))
    new = select_new(candidates, sent_refs, recent, t, repeat_days)
    message = format_message(new, as_of.date()) if new else None
    sent, note = False, ""
    if message is None:
        note = "nessun avviso nuovo"
    elif send is None:
        note = "invio non richiesto o bot Telegram non configurato"
    else:
        try:
            send(message)
            sent = True
        except Exception as exc:  # l'invio non deve mai fermare gli aggiornamenti
            note = f"invio non riuscito: {exc}"
            log.warning("avvisi: %s", note)
    if save and new:
        repo.save_alerts(
            [
                AlertLogRow(
                    created_at=t,
                    kind=a.kind.value,
                    instrument=a.instrument,
                    key=a.key,
                    ref=a.ref,
                    text=a.text,
                    data=a.data,
                    sent=sent,
                    send_note=note,
                )
                for a in new
            ]
        )
    return {
        "as_of": as_of.isoformat(),
        "candidati": len(candidates),
        "nuovi": [a.model_dump(mode="json") for a in new],
        "messaggio": message,
        "inviato": sent,
        "nota": note,
        "versione_modello": MODEL_VERSION,
    }


def recent_alerts(repo: Repository, now: datetime, days: int = 30) -> dict[str, Any]:
    rows = repo.recent_alerts(now - timedelta(days=days))
    return {
        "giorni": days,
        "avvisi": [
            {
                "id": r.id,
                "creato": r.created_at.isoformat(),
                "tipo": r.kind,
                "titolo": r.instrument,
                "testo": r.text,
                "inviato": r.sent,
                "nota": r.send_note,
            }
            for r in rows
        ],
    }
