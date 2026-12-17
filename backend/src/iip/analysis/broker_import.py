"""Import dal broker (ADR 0121): legge il CSV, calcola le posizioni, le collega agli
strumenti noti e aggiunge l'ultimo prezzo salvato. Non salva nulla: il risultato si puo'
usare come portafoglio nella pagina Portafogli."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from sqlalchemy.orm import Session

from iip.analysis.reports import price_history
from iip.core.watchlist import Watchlist
from iip.engines import broker_import as bi

RISK_WINDOW_DAYS = 365
BENCHMARK = {"SPY": 0.6, "EXSA": 0.4}


def view(
    session: Session,
    wl: Watchlist,
    known: list[dict[str, Any]],
    text: str,
    as_of: datetime,
) -> dict[str, Any]:
    fmt, trades, skipped = bi.parse(text)
    rows = bi.positions(trades)
    held: dict[str, float] = {}
    for p in rows:
        iid = bi.match(p, known)
        p["id"] = iid
        p["prezzo_attuale"] = p["prezzo_al"] = p["valore"] = p["non_realizzato"] = None
        if iid is None or not p["aperta"]:
            continue
        held[iid] = held.get(iid, 0.0) + p["quantita"]
        ph = price_history(session, wl, iid, as_of, 10)
        if not ph["close"]:
            continue
        last = ph["close"][-1]
        p["prezzo_attuale"], p["prezzo_al"] = last, ph["last_date"]
        if ph["currency"] == p["valuta"]:
            p["valore"] = p["quantita"] * last
            p["non_realizzato"] = p["valore"] - p["costo_totale"]
        else:
            p["avvisi"].append(
                f"prezzo salvato in {ph['currency']}, operazioni in {p['valuta']}: "
                "valore non calcolato"
            )
    spec = None
    if held:
        spec = {
            "_nota": (
                "Posizioni aperte importate dal broker, tenute ferme nell'ultimo anno per "
                "misurarne rischio e andamento (non e' lo storico reale delle operazioni)."
            ),
            "nome": "Portafoglio importato dal broker",
            "dal": (as_of.date() - timedelta(days=RISK_WINDOW_DAYS)).isoformat(),
            "quantita": {k: round(v, 6) for k, v in sorted(held.items())},
            "ribilanciamento": "nessuno",
            "benchmark": BENCHMARK,
            "tasse_plusvalenze": True,
        }
    return {
        "formato": fmt,
        "operazioni": len(trades),
        "scartate": skipped,
        "posizioni": rows,
        "non_riconosciute": [p["chiave"] for p in rows if p["aperta"] and p["id"] is None],
        "specifica": spec,
        "nota": (
            "Costo medio ponderato con le commissioni d'acquisto (metodo del fisco italiano). "
            "Il file non viene salvato. Gli strumenti non riconosciuti vanno prima aggiunti "
            "alla watchlist (con il loro ISIN nel file della watchlist per i titoli europei)."
        ),
    }
