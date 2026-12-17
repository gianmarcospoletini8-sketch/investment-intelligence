"""Revisione di fine anno (ADR 0065): lista guidata di dicembre.

Mette insieme cio' che la piattaforma sa gia' calcolare: minusvalenze che scadono il 31
dicembre, posizioni oltre i limiti, bollo o IVAFE dell'anno, decisioni da rivedere e tesi
rotte. Le voci senza dati restano come promemoria con il link alla pagina giusta.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from iip.analysis.paper import broken_theses, holdings_eur, journal_view, local_day
from iip.analysis.tax import paper_tax, regime_of
from iip.config import Settings
from iip.core.watchlist import Watchlist
from iip.db.repository import Repository
from iip.engines.alerts.rules import Alert, year_end_alert
from iip.engines.tax.italy import Regime

MODEL_VERSION = "1.0"
REMINDER_MONTH = 12
DISCLAIMER = (
    "Promemoria calcolati sul portafoglio simulato e sulle impostazioni: per il portafoglio "
    "reale vale cio' che dice la banca o il commercialista. Non e' consulenza fiscale o "
    "finanziaria."
)


def _item(key: str, title: str, status: str, detail: str, link: str) -> dict[str, Any]:
    return {"chiave": key, "titolo": title, "stato": status, "dettaglio": detail, "pagina": link}


def review(repo: Repository, wl: Watchlist, as_of: datetime, settings: Settings) -> dict[str, Any]:
    today = local_day(as_of)
    year_end = date(today.year, 12, 31)
    items: list[dict[str, Any]] = []

    tax = paper_tax(repo, wl, as_of, settings, None)
    expiring = [c for c in tax["zainetto"] if date.fromisoformat(c["scade"]) <= year_end]
    if expiring:
        total = sum(float(c["amount_eur"]) for c in expiring)
        ideas = ", ".join(i["instrument"] for i in tax.get("idee_zainetto", [])[:3])
        items.append(_item(
            "minusvalenze", "Minusvalenze che scadono il 31 dicembre", "da_fare",
            f"{total:,.0f} EUR nello zainetto scadono a fine anno"
            + (f"; plusvalenze latenti utilizzabili: {ideas}" if ideas else ""),
            "/fiscale",
        ))  # fmt: skip
    else:
        items.append(_item("minusvalenze", "Minusvalenze che scadono il 31 dicembre", "ok",
                           "nessuna minusvalenza in scadenza quest'anno", "/fiscale"))  # fmt: skip

    by_stock, by_sector = holdings_eur(repo, wl, as_of, settings)
    total = sum(by_stock.values())
    over = []
    if total > 0:
        over += [f"{k} {v / total:.0%}" for k, v in by_stock.items()
                 if v / total > settings.decision_max_stock]  # fmt: skip
        over += [f"settore {k} {v / total:.0%}" for k, v in by_sector.items()
                 if v / total > settings.decision_max_sector]  # fmt: skip
    if not total:
        items.append(_item("ribilanciamento", "Ribilanciamento", "info",
                           "portafoglio simulato vuoto", "/simulato"))  # fmt: skip
    elif over:
        items.append(_item(
            "ribilanciamento", "Ribilanciamento", "da_fare",
            f"oltre i limiti ({settings.decision_max_stock:.0%} per titolo, "
            f"{settings.decision_max_sector:.0%} per settore): {', '.join(over)}. Con i "
            "versamenti si puo' riequilibrare senza vendere (e senza imposte).",
            "/simulato",
        ))  # fmt: skip
    else:
        items.append(_item("ribilanciamento", "Ribilanciamento", "ok",
                           "tutte le posizioni dentro i limiti", "/simulato"))  # fmt: skip

    regime = regime_of(None, settings)
    bollo = float(tax.get("bollo_stimato_eur") or 0)
    if regime is Regime.DECLARATIVE:
        items.append(_item(
            "ivafe", "IVAFE e quadro RW", "da_fare",
            f"regime dichiarativo: IVAFE stimata {bollo:,.2f} EUR sul simulato; nella "
            "dichiarazione dei redditi vanno il quadro RW (attivita' all'estero) e il quadro "
            "RT (plusvalenze e minusvalenze dell'anno)",
            "/fiscale",
        ))  # fmt: skip
    else:
        items.append(_item(
            "ivafe", "Imposta di bollo", "info",
            f"regime amministrato: la banca trattiene il bollo (stimato {bollo:,.2f} EUR sul "
            "simulato); niente quadro RW per i conti italiani",
            "/fiscale",
        ))  # fmt: skip

    due = journal_view(repo, wl, as_of, settings)["da_rivedere"] if repo.journal() else []
    broken = broken_theses(repo, as_of) if repo.journal() else []
    if due or broken:
        parts = []
        if due:
            parts.append(f"{len(due)} revisioni da scrivere")
        if broken:
            parts.append(f"{len(broken)} tesi rotte")
        items.append(_item("diario", "Diario delle decisioni", "da_fare", ", ".join(parts),
                           "/diario"))  # fmt: skip
    else:
        items.append(_item("diario", "Diario delle decisioni", "ok",
                           "nessuna revisione in sospeso", "/diario"))  # fmt: skip

    items += [
        _item("obiettivi", "Obiettivi e PAC", "info",
              "rifai la simulazione con le cifre aggiornate e controlla il fondo di emergenza",
              "/obiettivi"),
        _item("errori", "Errori ricorrenti", "info",
              "rileggi le abitudini che il diario ha trovato quest'anno", "/diario"),
        _item("taratura", "Taratura della strategia", "info",
              "rilancia la taratura con un anno di dati in piu'", "/taratura"),
    ]  # fmt: skip
    return {
        "anno": today.year,
        "as_of": as_of.isoformat(),
        "dicembre": today.month == REMINDER_MONTH,
        "voci": items,
        "da_fare": sum(1 for i in items if i["stato"] == "da_fare"),
        "versione_modello": MODEL_VERSION,
        "avvertenza": DISCLAIMER,
    }


def year_end_alerts(
    repo: Repository, wl: Watchlist, as_of: datetime, settings: Settings
) -> list[Alert]:
    """A dicembre un avviso (una volta l'anno) con le voci da fare."""
    today = local_day(as_of)
    if today.month != REMINDER_MONTH:
        return []
    r = review(repo, wl, as_of, settings)
    todo = [i["titolo"] for i in r["voci"] if i["stato"] == "da_fare"]
    return [year_end_alert(today.year, todo)]
