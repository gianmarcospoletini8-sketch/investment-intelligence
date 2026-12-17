"""Promemoria automatici delle modalita' guidate (ADR 0092).

Il worker chiama ``run_notices`` a ogni aggiornamento:
- se la strategia del satellite cambia (promossa, tolta o sostituita) dopo una nuova
  taratura, manda subito un messaggio su Telegram;
- alla prima esecuzione di ogni mese manda "Cosa fare questo mese" con gli ordini della
  modalita' scelta e una pagella breve dall'Arena.
Lo stato (mese inviato, strategia vista) si salva in un calc_run 'modalita_avvisi':
nessuna nuova tabella. Senza bot Telegram non si registra nulla, cosi' il messaggio parte
appena il bot e' configurato.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from iip.analysis import arena as arena_analysis
from iip.analysis import modes as modes_analysis
from iip.core.watchlist import Watchlist
from iip.db.repository import Repository
from iip.engines.modes.notice import (
    NOTICE_VERSION,
    format_monthly,
    format_promotion,
    month_key,
    monthly_due,
    pagella_from_arena,
    promotion_change,
)
from iip.engines.modes.profile import Mode

log = logging.getLogger(__name__)
MODEL = "modalita_avvisi"
ROME = ZoneInfo("Europe/Rome")
Sender = Callable[[str], None]
Occasions = Callable[[], list[dict[str, Any]]]


def _arena_key(mode: Mode, promoted: bool) -> str | None:
    if mode == Mode.PILOTA:
        return "modo_pilota"
    if mode == Mode.PRUDENTE:
        return "modo_prudente"
    if mode == Mode.NUCLEO:
        # senza strategia promossa il nucleo coincide con il Pilota automatico
        return "modo_nucleo" if promoted else "modo_pilota"
    return None


def _pagella(
    repo: Repository, wl: Watchlist, config_dir: Path, mode: Mode, promoted: bool, t: datetime
) -> dict[str, Any] | None:
    try:
        data = arena_analysis.arena(repo, wl, config_dir, t)
    except (LookupError, ValueError) as exc:
        log.info("pagella: arena non disponibile (%s)", exc)
        return None
    return pagella_from_arena(data, _arena_key(mode, promoted))


def last_state(repo: Repository) -> dict[str, Any] | None:
    runs = repo.calc_runs(limit=1, model_name=MODEL)
    return dict(runs[0].output or {}) if runs else None


def run_notices(
    repo: Repository,
    wl: Watchlist,
    config_dir: Path,
    now: Callable[[], datetime],
    send: Sender | None,
    occasions: Occasions = list,
    force_monthly: bool = False,
) -> dict[str, Any]:
    t = now()
    today = t.astimezone(ROME).date()
    if send is None:
        return {"inviati": [], "nota": "bot Telegram non configurato"}
    state = last_state(repo)
    promo = modes_analysis.promotion(repo)
    sent: list[str] = []
    errors: list[str] = []

    def deliver(kind: str, text: str) -> bool:
        try:
            send(text)
        except Exception as exc:  # l'invio non deve fermare gli aggiornamenti
            errors.append(f"{kind}: {exc}")
            log.warning("avvisi modalita': %s", exc)
            return False
        sent.append(kind)
        return True

    old = state.get("scelta") if state else None
    seen = promo.scelta
    change = promotion_change(old, promo.scelta, first=state is None)
    if change is not None and not deliver(
        "cambio_satellite",
        format_promotion(change, old, promo.scelta, modes_analysis.STRATEGY_NAMES),
    ):
        seen = old  # si riprova al prossimo aggiornamento

    last_month = state.get("mese_inviato") if state else None
    month = last_month
    saved = modes_analysis.load_saved(config_dir)
    note = ""
    if saved is None:
        note = "nessuna modalita' scelta: nessun promemoria del mese"
    elif force_monthly or monthly_due(today, last_month):
        try:
            occ = occasions() if saved.modalita == Mode.CACCIATORE else []
            plan = modes_analysis.plan(repo, config_dir, saved, occ, t)
            pag = _pagella(repo, wl, config_dir, saved.modalita, promo.scelta is not None, t)
            if deliver("mese", format_monthly(plan, pag)):
                month = month_key(today)
        except (LookupError, ValueError) as exc:
            errors.append(f"mese: {exc}")
    if state is None or seen != old or month != last_month:
        repo.save_calc_run(
            MODEL,
            NOTICE_VERSION,
            {"giorno": today.isoformat()},
            {"scelta": seen, "mese": month},
            {"scelta": seen, "mese_inviato": month, "inviati": sent},
            t,
            now(),
        )
    return {"inviati": sent, "errori": errors, "nota": note}
