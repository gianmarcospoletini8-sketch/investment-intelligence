"""Pagina "Oggi" (ADR 0094): in 30 secondi cosa e' cambiato da ieri.

Mette insieme numeri gia' calcolati altrove, senza AI: movimento dall'ultima chiusura di
ieri (mercato, posizioni simulate, titoli), giudizi delle schede cambiati, avvisi delle
ultime 24 ore (ADR 0083), notizie rilevanti di ieri e oggi, risultati trimestrali dei
prossimi 7 giorni e movimenti anomali (ADR 0052).
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from iip.analysis import absence
from iip.analysis.news_moves import news_feed
from iip.config import Settings
from iip.core.watchlist import Watchlist
from iip.db.repository import Repository

EARNINGS_DAYS = 7
NOTE = (
    "Movimenti con dividendi dell'ultima seduta (o da ieri a quest'ora, se nel frattempo "
    "ci sono state piu' sedute); avvisi delle ultime 24 ore; notizie rilevanti = "
    "comunicati ufficiali e notizie che l'AI giudica sulla societa' con rilevanza media o "
    "alta. Nessun consiglio."
)


def view(repo: Repository, wl: Watchlist, settings: Settings, now: datetime) -> dict[str, Any]:
    since = now - timedelta(days=1)
    base = absence.view(repo, wl, settings, since, now, last_session=True)
    feed = news_feed(repo, wl, now, days=1)
    news = [
        {"titolo": r["instrument"], "notizie": r["notizie"]} for r in feed["titoli"] if r["notizie"]
    ]
    earnings = [
        {"titolo": r["instrument"]} | r["prossimi_risultati"]
        for r in feed["titoli"]
        if r["prossimi_risultati"] and r["prossimi_risultati"].get("giorni", 99) <= EARNINGS_DAYS
    ]
    unusual = [
        {"titolo": r["instrument"]} | r["ultimo_movimento"]
        for r in feed["titoli"]
        if r["ultimo_movimento"] and r["ultimo_movimento"].get("anomalo")
        and r["ultimo_movimento"]["seduta"] >= since.date().isoformat()
    ]  # fmt: skip
    keep = ("mercato", "posizioni", "giudizi_cambiati", "nuove_schede", "movimenti_maggiori",
            "titoli_oltre_5", "avvisi", "avvisi_totali")  # fmt: skip
    return {k: base[k] for k in keep} | {
        "notizie": news,
        "risultati_in_arrivo": earnings,
        "movimenti_anomali": unusual,
        "niente_di_nuovo": base["niente_di_nuovo"] and not (news or unusual),
        "dal": since.isoformat(),
        "as_of": now.isoformat(),
        "nota": NOTE,
    }
