"""Messaggi automatici delle modalita' guidate (ADR 0092).

Funzioni pure: decidono quando mandare il promemoria del mese, quando una strategia e'
stata promossa o tolta dal satellite e quando e' ora di riscaricare i portafogli 13F dei
grandi gestori; scrivono i testi in chiaro per Telegram. Nessun accesso al database.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

NOTICE_VERSION = "1.0"
# I 13F arrivano entro 45 giorni dalla fine del trimestre: si riscarica due giorni dopo.
FILING_DEADLINES = ((2, 14), (5, 15), (8, 14), (11, 14))
DEADLINE_MARGIN_DAYS = 2
MAX_ORDERS_IN_MESSAGE = 8


def _eur(x: float) -> str:
    return f"{x:,.0f}".replace(",", ".") + " EUR"


def _pct(x: float) -> str:
    return f"{x * 100:+.1f}%".replace(".", ",")


def month_key(d: date) -> str:
    return d.strftime("%Y-%m")


def monthly_due(today: date, last_sent_month: str | None) -> bool:
    """Il promemoria parte una volta al mese, alla prima esecuzione del mese."""
    return last_sent_month != month_key(today)


def promotion_change(old: str | None, new: str | None, first: bool) -> str | None:
    """Testo del cambio di strategia nel satellite, o None se nulla e' cambiato.
    Al primo controllo si registra lo stato senza avvisare."""
    if first or old == new:
        return None
    if new and not old:
        return "promossa"
    if old and not new:
        return "retrocessa"
    return "sostituita"


def last_deadline(today: date) -> date:
    """Ultima scadenza dei 13F (piu' il margine) gia' passata a ``today``."""
    best: date | None = None
    for year in (today.year - 1, today.year):
        for m, d in FILING_DEADLINES:
            x = date(year, m, d) + timedelta(days=DEADLINE_MARGIN_DAYS)
            if x <= today and (best is None or x > best):
                best = x
    assert best is not None  # c'e' sempre una scadenza nell'anno precedente
    return best


def masters_due(today: date, last_run: date | None) -> bool:
    """Riscaricare i 13F: solo se sono gia' stati scaricati una volta (il primo scarico e'
    lungo e si lancia a mano) e l'ultimo e' anteriore all'ultima scadenza passata."""
    return last_run is not None and last_run < last_deadline(today)


def format_promotion(kind: str, old: str | None, new: str | None, names: dict[str, str]) -> str:
    def n(k: str | None) -> str:
        return names.get(k or "", k or "")

    if kind == "promossa":
        body = (
            f"La strategia '{n(new)}' ha superato tutte le prove (batte l'indice in entrambe "
            "le meta' a 10 e a 16 anni, anche contando le prove fatte) ed entra nel "
            "satellite di Nucleo + satellite."
        )
    elif kind == "retrocessa":
        body = (
            f"La strategia '{n(old)}' non supera piu' le prove: il satellite torna sull'ETF "
            "mondiale finche' una strategia non le supera di nuovo."
        )
    else:
        body = f"Nel satellite la strategia '{n(new)}' prende il posto di '{n(old)}'."
    return (
        "Modalita' guidate: cambio nel satellite\n\n"
        f"{body}\n\nTrovi il nuovo piano nella pagina Inizia qui."
    )


def format_monthly(plan: dict[str, Any], pagella: dict[str, Any] | None) -> str:
    """Promemoria del mese: cosa comprare o vendere e la pagella contro gli altri."""
    p = plan["piano"]
    lines = [
        f"Cosa fare questo mese ({plan['mese']}): {plan['nome']}",
        "",
        f"Versamento: {_eur(p['versamento_eur'])}. "
        f"Totale dopo gli ordini: {_eur(p['totale_dopo_eur'])}.",
    ]
    orders = p.get("ordini") or []
    if orders:
        lines.append("")
        lines.append("Ordini:")
        for o in orders[:MAX_ORDERS_IN_MESSAGE]:
            code = f" ({o['codice']})" if o.get("codice") else ""
            tax = (
                f", imposta stimata {_eur(o['imposta_stimata_eur'])}"
                if o.get("imposta_stimata_eur")
                else ""
            )
            lines.append(f"- {o['azione']} {_eur(o['importo_eur'])} di {o['nome']}{code}{tax}")
        if len(orders) > MAX_ORDERS_IN_MESSAGE:
            lines.append(f"- altri {len(orders) - MAX_ORDERS_IN_MESSAGE} nella pagina Inizia qui")
    else:
        lines += ["", "Nessun ordine questo mese."]
    for a in (p.get("avvisi") or [])[:3]:
        lines.append(f"Attenzione: {a}")
    if pagella:
        lines += ["", f"Pagella ({pagella['periodo']}, al netto di bollo e imposte):"]
        for r in pagella["righe"]:
            lines.append(f"- {r['nome']}: {_pct(r['rendimento_annuo'])} l'anno")
        if pagella.get("battuti") is not None:
            lines.append(
                f"La tua modalita' ha fatto meglio di {pagella['battuti']} fondi "
                f"professionali su {pagella['su']}."
            )
    lines += ["", "Promemoria automatico: non e' consulenza finanziaria."]
    return "\n".join(lines)


def pagella_from_arena(arena: dict[str, Any], mode_key: str | None) -> dict[str, Any] | None:
    """Righe essenziali dell'Arena: la tua modalita', l'indice mondiale e il miglior
    professionista. None se la modalita' non e' nell'Arena o mancano i dati."""
    rows = {r["key"]: r for r in arena.get("righe", [])}
    if not mode_key or mode_key not in rows or not arena.get("dal"):
        return None
    pick = [rows[mode_key]]
    ref = arena.get("riferimento")
    if ref in rows and ref != mode_key:
        pick.append(rows[ref])
    pros = [r for r in arena["righe"] if r["gruppo"] == "professionista"]
    if pros:
        pick.append(max(pros, key=lambda r: r["rendimento_annuo"]))
    beaten = (arena.get("professionisti_battuti") or {}).get(mode_key) or {}
    return {
        "periodo": f"dal {arena['dal'][:7]} al {arena['al'][:7]}",
        "righe": [{"nome": r["nome"], "rendimento_annuo": r["rendimento_annuo"]} for r in pick],
        "battuti": beaten.get("battuti"),
        "su": beaten.get("su"),
    }
