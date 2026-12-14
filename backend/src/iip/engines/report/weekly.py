"""Report settimanale (Fase 5.6, ADR 0037): calcoli puri.

La settimana del report va dal sabato al venerdi' (ora di Roma). Il venerdi' l'aggiornamento
notturno delle 23:00 chiude la settimana; se il PC era spento, la prima esecuzione dopo
prepara il report della settimana appena chiusa, senza mai anticipare un venerdi' non
ancora concluso (niente dati che a quell'ora non esistevano).

Funzioni pure: dizionari e liste in ingresso, dizionari in uscita. La lettura dal database
sta in ``iip.analysis.weekly_report``.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence
from datetime import date, datetime, time, timedelta
from typing import Any

MODEL_VERSION = "1.0"
FRIDAY = 4
SATURDAY = 5
# Il venerdi' il report si prepara solo dopo la chiusura di Wall Street (22:00 a Roma).
FRIDAY_CLOSE = time(22, 0)
# Il messaggio parte il sabato mattina, anche se Claude ha risposto prima.
SEND_FROM = time(8, 0)
# Se Claude non ha ancora risposto a mezzogiorno di sabato, parte il report senza AI.
AI_WAIT_UNTIL = time(12, 0)
BASE_MOVE = 0.05  # variazione del valore Base che entra nel report
TOP_MOVES = 3
MAX_ALERT_LINES = 8
TELEGRAM_LIMIT = 3900
BUY_ZONES = ("sotto_bear", "zona_ingresso")


def week_end_for(local: datetime) -> date:
    """Il venerdi' che chiude la settimana del report, in ora di Roma.

    Il venerdi' stesso vale solo dopo la chiusura delle borse USA; prima, e negli altri
    giorni, vale il venerdi' precedente."""
    d = local.date()
    if d.weekday() == FRIDAY and local.time() >= FRIDAY_CLOSE:
        return d
    back = (d.weekday() - FRIDAY) % 7 or 7
    return d - timedelta(days=back)


def week_start(week_end: date) -> date:
    """Ultimo giorno della settimana precedente (il venerdi' prima): i rendimenti si
    misurano dalla chiusura di quel giorno."""
    return week_end - timedelta(days=7)


def send_time(week_end: date) -> tuple[date, time]:
    return week_end + timedelta(days=1), SEND_FROM


def may_send(local: datetime, week_end: date) -> bool:
    day, t = send_time(week_end)
    return (local.date(), local.time()) >= (day, t)


def ai_wait_over(local: datetime, week_end: date) -> bool:
    day = week_end + timedelta(days=1)
    return (local.date(), local.time()) >= (day, AI_WAIT_UNTIL)


def _level_at(levels: Sequence[tuple[date, float]], day: date) -> tuple[date, float] | None:
    best = None
    for d, x in levels:
        if d <= day:
            best = (d, x)
        else:
            break
    return best


def period_return(
    levels: Sequence[tuple[date, float]], start: date, end: date, max_lag_days: int = 5
) -> dict[str, Any] | None:
    """Rendimento tra l'ultima chiusura entro ``start`` e l'ultima entro ``end``.

    None se manca una delle due chiusure o se l'ultima e' troppo vecchia (titolo fermo o
    prezzi non aggiornati): meglio nessun numero che un numero vecchio."""
    a = _level_at(levels, start)
    b = _level_at(levels, end)
    if a is None or b is None or b[0] <= a[0] or (end - b[0]).days > max_lag_days:
        return None
    return {"dal": a[0].isoformat(), "al": b[0].isoformat(), "rendimento": b[1] / a[1] - 1}


def top_moves(
    moves: dict[str, dict[str, Any]], n: int = TOP_MOVES
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """I ``n`` titoli saliti di piu' e scesi di piu' (solo rialzi tra i migliori e solo
    ribassi tra i peggiori)."""
    rows = [{"titolo": k, **v} for k, v in moves.items()]
    up = sorted((r for r in rows if r["rendimento"] > 0), key=lambda r: -r["rendimento"])[:n]
    down = sorted((r for r in rows if r["rendimento"] < 0), key=lambda r: r["rendimento"])[:n]
    return up, down


def card_changes(
    before: dict[str, dict[str, Any]], after: dict[str, dict[str, Any]]
) -> list[dict[str, Any]]:
    """Schede cambiate nella settimana: zona, giudizio o valore Base (oltre il 5%).

    Ogni scheda e' un dizionario con ``judgment``, ``zone``, ``zone_label``, ``base`` e
    ``currency``. Un titolo nuovo in watchlist compare come "nuova scheda"."""
    out = []
    for iid in sorted(after):
        cur = after[iid]
        prev = before.get(iid)
        if prev is None:
            out.append({"titolo": iid, "nuova": True, **_side("", cur)})
            continue
        if prev.get("as_of") == cur.get("as_of"):
            continue  # nessuna scheda nuova nella settimana
        base_move = None
        if prev.get("base") and cur.get("base") and prev.get("currency") == cur.get("currency"):
            base_move = cur["base"] / prev["base"] - 1
        zone = prev.get("zone") != cur.get("zone")
        judg = prev.get("judgment") != cur.get("judgment")
        big = base_move is not None and abs(base_move) >= BASE_MOVE
        if zone or judg or big:
            out.append(
                {
                    "titolo": iid,
                    "nuova": False,
                    **_side("prima_", prev),
                    **_side("", cur),
                    "zona_cambiata": zone,
                    "giudizio_cambiato": judg,
                    "variazione_base": base_move,
                }
            )
    return out


def _side(prefix: str, c: dict[str, Any]) -> dict[str, Any]:
    return {
        f"{prefix}giudizio": c.get("judgment"),
        f"{prefix}zona": c.get("zone_label"),
        f"{prefix}base": c.get("base"),
        f"{prefix}valuta": c.get("currency"),
    }


def buy_zone(after: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """Titoli oggi sotto il Bear o in zona di ingresso, con giudizio valutabile."""
    out = []
    for iid in sorted(after):
        c = after[iid]
        if c.get("zone") in BUY_ZONES and c.get("judgment") != "Non valutabile":
            out.append(
                {
                    "titolo": iid,
                    "zona": c.get("zone_label"),
                    "giudizio": c.get("judgment"),
                    "prezzo": c.get("price"),
                    "ingresso": c.get("entry"),
                    "valuta": c.get("currency"),
                }
            )
    return out


def curve_change(curve: Sequence[dict[str, Any]], start: date) -> dict[str, float | None]:
    """Variazione del portafoglio simulato e del benchmark nella settimana, dalla curva
    giornaliera ``[{day, nav, benchmark}]``."""
    pts = sorted(((date.fromisoformat(str(p["day"])), p) for p in curve), key=lambda x: x[0])
    before = [p for d, p in pts if d <= start]
    if not before or not pts:
        return {"portafoglio": None, "benchmark": None}
    a, b = before[-1], pts[-1][1]
    if a is b:
        return {"portafoglio": None, "benchmark": None}
    port = b["nav"] / a["nav"] - 1 if a.get("nav") else None
    bench = (
        b["benchmark"] / a["benchmark"] - 1
        if a.get("benchmark") and b.get("benchmark") is not None
        else None
    )
    return {"portafoglio": port, "benchmark": bench}


def fingerprint(facts: dict[str, Any]) -> str:
    payload = {k: v for k, v in facts.items() if k not in ("creato", "spesa_ai")}
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(raw.encode()).hexdigest()


# --- testo del messaggio -------------------------------------------------------------------


def _pct(x: float | None) -> str:
    if x is None:
        return "n.d."
    s = f"{x * 100:+.1f}%"
    return s.replace(".", ",")


def _money(x: float | None, ccy: str | None) -> str:
    if x is None:
        return "n.d."
    s = f"{x:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")
    return f"{s} {ccy or ''}".strip()


def _day(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d.day:02d}/{d.month:02d}"


def facts_lines(f: dict[str, Any]) -> list[str]:
    """Le righe dei fatti, calcolate da Python: valgono con o senza il testo di Claude."""
    lines: list[str] = []
    up, down = f.get("migliori", []), f.get("peggiori", [])
    if up or down:
        lines.append("Movimenti della settimana (rendimento totale):")
        if up:
            lines.append("  su: " + ", ".join(f"{m['titolo']} {_pct(m['rendimento'])}" for m in up))
        if down:
            lines.append(
                "  giu': " + ", ".join(f"{m['titolo']} {_pct(m['rendimento'])}" for m in down)
            )
    for name, m in (f.get("riferimenti") or {}).items():
        lines.append(f"  {name}: {_pct(m['rendimento'])}")
    changes = f.get("schede_cambiate", [])
    if changes:
        lines.append("Schede cambiate:")
        for c in changes:
            if c.get("nuova"):
                lines.append(f"  {c['titolo']}: nuova scheda, {c['giudizio']} ({c['zona']})")
                continue
            parts = []
            if c.get("zona_cambiata"):
                parts.append(f"zona {c['prima_zona']} -> {c['zona']}")
            if c.get("giudizio_cambiato"):
                parts.append(f"giudizio {c['prima_giudizio']} -> {c['giudizio']}")
            if c.get("variazione_base") is not None and abs(c["variazione_base"]) >= BASE_MOVE:
                parts.append(f"valore Base {_pct(c['variazione_base'])}")
            lines.append(f"  {c['titolo']}: " + "; ".join(parts))
    zone = f.get("in_zona_acquisto", [])
    if zone:
        lines.append(
            "In zona di acquisto: "
            + ", ".join(f"{z['titolo']} ({z['zona'].lower()})" for z in zone)
        )
    alerts = f.get("avvisi") or {}
    if alerts.get("totale"):
        lines.append(f"Avvisi della settimana: {alerts['totale']}")
    paper = f.get("simulato")
    if paper:
        week = paper.get("settimana") or {}
        lines.append(
            "Portafoglio simulato: settimana "
            f"{_pct(week.get('portafoglio'))} contro benchmark {_pct(week.get('benchmark'))}; "
            f"dall'inizio {_pct(paper.get('totale'))} contro {_pct(paper.get('benchmark_totale'))}"
        )
    due = f.get("da_rivedere", [])
    if due:
        lines.append(
            "Decisioni da rivedere: " + ", ".join(f"{d['titolo']} ({d['mesi']} mesi)" for d in due)
        )
    spend = f.get("spesa_ai")
    if spend:
        spent, cap = _money(spend["spesa"], "USD"), _money(spend["limite"], "USD")
        lines.append(f"Spesa AI del mese: {spent} su {cap}")
    if not lines:
        lines.append("Settimana tranquilla: nessun cambiamento da segnalare.")
    return lines


def ai_lines(ai: dict[str, Any] | None) -> list[str]:
    """Il testo di Claude, gia' passato dal validatore dei numeri."""
    if not ai:
        return []
    out = [a["testo"] for a in ai.get("sintesi", [])]
    if ai.get("da_guardare"):
        out.append("Da guardare:")
        out += [f"  - {a['testo']}" for a in ai["da_guardare"]]
    concl = ai.get("conclusione")
    if concl and concl.get("testo"):
        out.append(concl["testo"])
    return out


def format_message(facts: dict[str, Any], ai: dict[str, Any] | None, ai_note: str = "") -> str:
    """Il messaggio Telegram: intestazione, commento di Claude (se c'e'), fatti di Python."""
    head = (
        f"Report settimanale {_day(facts['dal'])}-{_day(facts['al'])}"
        f" (dati fino al {_day(facts['al'])})"
    )
    parts = [head, ""]
    text_ai = ai_lines(ai)
    if text_ai:
        parts += ["Commento di Claude:", *text_ai, ""]
    elif ai_note:
        parts += [f"(Commento AI non disponibile: {ai_note})", ""]
    parts += ["I numeri della settimana:", *facts_lines(facts)]
    parts += ["", "Report completo nella pagina Report. Non e' consulenza finanziaria."]
    msg = "\n".join(parts)
    if len(msg) > TELEGRAM_LIMIT:
        msg = msg[: TELEGRAM_LIMIT - 40] + "\n... (continua nella pagina Report)"
    return msg
