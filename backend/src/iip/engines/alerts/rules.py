"""Regole degli avvisi (ADR 0027). Motore puro: riceve schede e rendimenti gia' letti.

- **Zona di ingresso**: il titolo entra (o esce) dalla zona "sotto il Bear o zona di
  ingresso" della scheda decisionale.
- **Il tuo prezzo di ingresso**: il prezzo scende sotto il prezzo di ingresso che hai
  scritto tu (o risale sopra).
- **Giudizio**: il giudizio sintetico cambia.
- **Valore Base**: il valore Base cambia di oltre il 10% (di solito un nuovo bilancio o
  tassi diversi), con la causa principale se la scomposizione e' disponibile.
- **Correlazione**: la correlazione tra due titoli negli ultimi 60 giorni si allontana di
  almeno 0,30 da quella degli ultimi 2 anni e il test di Fisher dice che non e' caso
  (p sotto 0,01).

Due schede calcolate con versioni diverse del modello non generano avvisi: il cambio
sarebbe del metodo, non dei dati.

Ripetizioni: un avviso ha una ``key`` (cosa e' successo, es. "AAPL entra in zona") e un
``ref`` (l'evento preciso, es. la scheda numero 812). Lo stesso ``ref`` non si invia mai
due volte; la stessa ``key`` non si invia di nuovo entro 7 giorni.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Sequence
from datetime import date, datetime, timedelta
from enum import StrEnum
from typing import Any

import numpy as np
from pydantic import BaseModel, ConfigDict, Field

MODEL_VERSION = "1.1"  # 1.1: movimenti anomali e risultati in arrivo (ADR 0052)

ENTRY_ZONES = ("sotto_bear", "zona_ingresso")
BASE_CHANGE = 0.10
CORR_SHORT = 60
CORR_LONG = 504
CORR_MIN_LONG = 250
CORR_DELTA = 0.30
CORR_P = 0.01
REPEAT_DAYS = 7


class AlertKind(StrEnum):
    ZONE_IN = "zona_ingresso"
    ZONE_OUT = "uscita_zona"
    PERSONAL_IN = "tuo_ingresso"
    PERSONAL_OUT = "sopra_tuo_ingresso"
    JUDGMENT = "giudizio"
    BASE = "valore_base"
    CORRELATION = "correlazione"
    VAR = "rischio"
    REVIEW = "revisione"
    # Notizie (ADR 0052)
    NEWS_MOVE = "movimento_anomalo"
    EARNINGS = "risultati_in_arrivo"
    # Zainetto fiscale (ADR 0047)
    TAX_LOSS = "minusvalenza"
    CRASH = "crollo"
    # Tesi rotta (ADR 0053)
    THESIS = "tesi_rotta"
    # Consumo AI (ADR 0056)
    AI_BUDGET = "consumo_ai"
    # Bilancio mensile costo contro uso (ADR 0058)
    AI_MONTH = "consumo_ai_mese"
    # Controllo di qualita' dei testi AI (ADR 0059)
    AI_QUALITY = "qualita_ai"
    # Periodo di riflessione finito (ADR 0060)
    COOLING = "riflessione"
    # Revisione di fine anno (ADR 0065)
    YEAR_END = "fine_anno"
    # Campanelli d'allarme nei depositi SEC (ADR 0067)
    RED_FLAG = "campanello"
    # Scadenza della chiave AI (ADR 0087)
    AI_KEY = "chiave_ai"


KIND_ORDER = {k: i for i, k in enumerate(AlertKind)}


class Alert(BaseModel):
    model_config = ConfigDict(frozen=True)

    kind: AlertKind
    instrument: str  # per una coppia: "A/B"
    key: str
    ref: str
    text: str
    data: dict[str, Any] = Field(default_factory=dict)


class CardView(BaseModel):
    """Le voci della scheda che servono agli avvisi."""

    model_config = ConfigDict(frozen=True)

    snapshot_id: int
    instrument: str
    as_of: str
    model_version: str
    judgment: str
    zone: str | None
    zone_label: str | None
    price: float  # valuta di quotazione
    currency: str
    base: float | None  # valuta della valutazione
    method: str | None


def _p(x: float, decimals: int = 2) -> str:
    """Numero all'italiana: 1.234,50."""
    return f"{x:,.{decimals}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def card_alerts(
    prev: CardView,
    cur: CardView,
    personal_entry: float | None = None,
    base_cause: str | None = None,
) -> list[Alert]:
    """Avvisi dal confronto tra due schede consecutive dello stesso titolo."""
    if prev.model_version != cur.model_version or prev.instrument != cur.instrument:
        return []
    iid, sid = cur.instrument, cur.snapshot_id
    price = f"{_p(cur.price)} {cur.currency}"
    out: list[Alert] = []
    was_in, is_in = prev.zone in ENTRY_ZONES, cur.zone in ENTRY_ZONES
    if is_in and not was_in:
        out.append(
            Alert(
                kind=AlertKind.ZONE_IN,
                instrument=iid,
                key=f"zona:{iid}:dentro",
                ref=f"zona:{iid}:{sid}",
                text=f"{iid} entra in {cur.zone_label or 'zona di ingresso'} ({price})",
            )
        )
    elif was_in and not is_in:
        out.append(
            Alert(
                kind=AlertKind.ZONE_OUT,
                instrument=iid,
                key=f"zona:{iid}:fuori",
                ref=f"zona:{iid}:{sid}",
                text=f"{iid} esce dalla zona di ingresso: ora {cur.zone_label or 'n.d.'} ({price})",
            )
        )
    if personal_entry is not None:
        if prev.price > personal_entry >= cur.price:
            out.append(
                Alert(
                    kind=AlertKind.PERSONAL_IN,
                    instrument=iid,
                    key=f"tuo:{iid}:sotto",
                    ref=f"tuo:{iid}:{sid}",
                    text=f"{iid} scende sotto il tuo prezzo di ingresso "
                    f"{_p(personal_entry)}: ora {price}",
                )
            )
        elif prev.price <= personal_entry < cur.price:
            out.append(
                Alert(
                    kind=AlertKind.PERSONAL_OUT,
                    instrument=iid,
                    key=f"tuo:{iid}:sopra",
                    ref=f"tuo:{iid}:{sid}",
                    text=f"{iid} risale sopra il tuo prezzo di ingresso "
                    f"{_p(personal_entry)}: ora {price}",
                )
            )
    if cur.judgment != prev.judgment:
        out.append(
            Alert(
                kind=AlertKind.JUDGMENT,
                instrument=iid,
                key=f"giudizio:{iid}:{cur.judgment}",
                ref=f"giudizio:{iid}:{sid}",
                text=f'{iid}: giudizio da "{prev.judgment}" a "{cur.judgment}"',
            )
        )
    if prev.base and cur.base and prev.method == cur.method:
        change = cur.base / prev.base - 1
        if abs(change) > BASE_CHANGE:
            why = f"; causa principale: {base_cause}" if base_cause else ""
            out.append(
                Alert(
                    kind=AlertKind.BASE,
                    instrument=iid,
                    key=f"base:{iid}:{'su' if change > 0 else 'giu'}",
                    ref=f"base:{iid}:{sid}",
                    text=f"{iid}: valore Base {change:+.0%} ({_p(prev.base)} -> "
                    f"{_p(cur.base)}){why}",
                    data={"variazione": change},
                )
            )
    return out


class CorrelationChange(BaseModel):
    model_config = ConfigDict(frozen=True)

    short: float
    long: float
    n_short: int
    n_long: int
    z: float
    p_value: float


def correlation_change(
    x: Sequence[float], y: Sequence[float], short: int = CORR_SHORT, long: int = CORR_LONG
) -> CorrelationChange | None:
    """Correlazione degli ultimi ``short`` rendimenti contro gli ultimi ``long``; test di
    Fisher sulla differenza (le due finestre si sovrappongono: il test e' prudente)."""
    a, b = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
    if len(a) != len(b):
        raise ValueError("serie di lunghezza diversa")
    if len(a) < max(CORR_MIN_LONG, short + 10):
        return None
    a_l, b_l = a[-long:], b[-long:]
    a_s, b_s = a[-short:], b[-short:]
    if min(np.std(a_s), np.std(b_s), np.std(a_l), np.std(b_l)) == 0:
        return None
    r_s = float(np.corrcoef(a_s, b_s)[0, 1])
    r_l = float(np.corrcoef(a_l, b_l)[0, 1])
    clip = 0.999999
    z_s, z_l = math.atanh(max(-clip, min(clip, r_s))), math.atanh(max(-clip, min(clip, r_l)))
    se = math.sqrt(1 / (len(a_s) - 3) + 1 / (len(a_l) - 3))
    z = (z_s - z_l) / se
    p = math.erfc(abs(z) / math.sqrt(2))
    return CorrelationChange(short=r_s, long=r_l, n_short=len(a_s), n_long=len(a_l), z=z, p_value=p)


def align(a: dict[date, float], b: dict[date, float]) -> tuple[list[float], list[float], date]:
    days = sorted(set(a) & set(b))
    if not days:
        raise ValueError("nessun giorno in comune")
    return [a[d] for d in days], [b[d] for d in days], days[-1]


def correlation_alerts(returns: dict[str, dict[date, float]]) -> list[Alert]:
    """Coppie di titoli la cui correlazione recente e' cambiata in modo non casuale."""
    ids = sorted(returns)
    out: list[Alert] = []
    for i, a in enumerate(ids):
        for b in ids[i + 1 :]:
            try:
                xa, xb, last = align(returns[a], returns[b])
            except ValueError:
                continue
            ch = correlation_change(xa, xb)
            if ch is None or abs(ch.short - ch.long) < CORR_DELTA or ch.p_value >= CORR_P:
                continue
            up = ch.short > ch.long
            pair = f"{a}/{b}"
            out.append(
                Alert(
                    kind=AlertKind.CORRELATION,
                    instrument=pair,
                    key=f"corr:{pair}:{'su' if up else 'giu'}",
                    ref=f"corr:{pair}:{last.isoformat()}",
                    text=(
                        f"{a} e {b} si muovono {'piu' if up else 'meno'}' insieme: "
                        f"correlazione 60 giorni {_p(ch.short)} contro {_p(ch.long)} a 2 anni "
                        f"(p {_p(ch.p_value, 3)})"
                    ),
                    data=ch.model_dump(),
                )
            )
    return out


def var_alert(var: float, threshold: float, day: date) -> Alert | None:
    """VaR giornaliero del portafoglio simulato oltre la soglia (ADR 0028)."""
    if var <= threshold:
        return None
    return Alert(
        kind=AlertKind.VAR,
        instrument="portafoglio simulato",
        key="var:simulato",
        ref=f"var:simulato:{day.isoformat()}",
        text=(
            f"VaR a un giorno al 97,5% del portafoglio simulato {_p(var * 100, 1)}%, sopra "
            f"la soglia del {_p(threshold * 100, 1)}%"
        ),
        data={"var": var, "soglia": threshold},
    )


def review_alert(entry_id: int, instrument: str, months: int) -> Alert:
    """Una decisione del diario ha raggiunto la revisione a ``months`` mesi."""
    return Alert(
        kind=AlertKind.REVIEW,
        instrument=instrument,
        key=f"rev:{entry_id}:{months}",
        ref=f"rev:{entry_id}:{months}",
        text=f"{instrument}: la decisione n. {entry_id} ha {months} mesi, e' ora di rivederla",
    )


def tax_loss_alert(year: int, amount_eur: float, expires: date, ideas: list[str]) -> Alert:
    """Una minusvalenza dello zainetto scade presto (ADR 0047). Una volta per minusvalenza
    e importo (se si usa in parte, il nuovo residuo avvisa di nuovo)."""
    hint = f" Idee: {'; '.join(ideas)}." if ideas else ""
    return Alert(
        kind=AlertKind.TAX_LOSS,
        instrument="ZAINETTO",
        key=f"minus:{year}",
        ref=f"minus:{year}:{round(amount_eur)}",
        text=(
            f"minusvalenza del {year} di {f'{amount_eur:,.0f}'.replace(',', '.')} euro scade "
            f"il {expires.strftime('%d/%m/%Y')}: usala realizzando guadagni su azioni o ETC "
            f"(non ETF).{hint}"
        ),
        data={"anno": year, "importo_eur": amount_eur, "scade": expires.isoformat()},
    )


def crash_alert(index: str, drop: float, current: float, peak_day: date, plan: str) -> Alert:
    """L'indice e' sceso oltre una soglia del piano per i crolli (ADR 0050). Una volta per
    soglia e massimo di partenza: un nuovo massimo e un nuovo calo avvisano di nuovo."""
    return Alert(
        kind=AlertKind.CRASH,
        instrument=index,
        key=f"crollo:{index}:{round(drop * 100)}",
        ref=f"crollo:{index}:{round(drop * 100)}:{peak_day.isoformat()}",
        text=(
            f"{index} e' a {current * 100:.0f}% dal massimo del "
            f"{peak_day.strftime('%d/%m/%Y')} (soglia -{drop * 100:.0f}%). "
            f"Il piano che hai scritto: {plan}"
        ),
        data={"calo": current, "soglia": drop, "massimo": peak_day.isoformat()},
    )


def thesis_alert(
    entry_id: int, instrument: str, condition: str, value: str, threshold_key: str
) -> Alert:
    """Una condizione scritta nel diario non regge piu' (ADR 0053). Una volta per
    condizione: se la correggi con una soglia diversa, la nuova avvisa di nuovo."""
    key = f"tesi:{entry_id}:{threshold_key}"
    return Alert(
        kind=AlertKind.THESIS,
        instrument=instrument,
        key=key,
        ref=key,
        text=(
            f"{instrument}: la tesi della decisione n. {entry_id} non regge piu'. "
            f"Avevi scritto: {condition}; oggi: {value}. Rileggi la decisione nel diario."
        ),
        data={"decisione": entry_id, "condizione": condition, "valore": value},
    )


def ai_budget_alert(
    month: str, spent: float, budget: float, projected: float, reduced: bool = False
) -> Alert:
    """La spesa del mese per l'API di Claude ha passato l'80% del limite (ADR 0056). Una
    volta al mese. ``reduced``: i lavori automatici usano gia' il modello piu' economico."""
    key = f"consumo_ai:{month}"
    extra = (
        " Commenti in blocco e report settimanale passano al modello piu' economico."
        if reduced
        else ""
    )
    return Alert(
        kind=AlertKind.AI_BUDGET,
        instrument="AI",
        key=key,
        ref=key,
        text=(
            f"Consumo AI: spesi {spent:.2f} $ su {budget:.2f} $ del mese ({spent / budget:.0%}); "
            f"al ritmo attuale a fine mese {projected:.2f} $. Oltre il limite le chiamate si "
            f"fermano: dettagli nella pagina Consumo AI.{extra}"
        ),
        data={"speso": spent, "limite": budget, "proiezione": projected, "ridotto": reduced},
    )


def ai_month_alert(
    month: str, total: float, budget: float, prev_total: float, calls: int,
    top: list[tuple[str, float]], advice: list[str],
) -> Alert:  # fmt: skip
    """Bilancio del mese chiuso per l'API di Claude (ADR 0058). Una volta al mese."""
    key = f"consumo_ai_mese:{month}"
    share = f" ({total / budget:.0%} del limite)" if budget > 0 else ""
    parts = [f"{month}: spesi {total:.2f} $ su {budget:.2f} ${share}, {calls} chiamate; "
             f"mese prima {prev_total:.2f} $."]  # fmt: skip
    if top:
        parts.append("Voci: " + ", ".join(f"{label} {cost:.2f} $" for label, cost in top) + ".")
    parts += advice[:3]
    parts.append("Dettagli nella pagina Consumo AI.")
    return Alert(
        kind=AlertKind.AI_MONTH,
        instrument="AI",
        key=key,
        ref=key,
        text=" ".join(parts),
        data={"mese": month, "speso": total, "limite": budget, "consigli": advice},
    )


def ai_quality_alert(task: str, model: str, version: str, reasons: list[str]) -> Alert:
    """Il modello o il formato in uso per un lavoro AI non passa il controllo di qualita'
    (ADR 0059). Una volta per modello e versione delle istruzioni."""
    key = f"qualita_ai:{task}:{model}:{version}"
    return Alert(
        kind=AlertKind.AI_QUALITY,
        instrument="AI",
        key=key,
        ref=key,
        text=(
            f"{task}: {model} (istruzioni {version}) non passa il controllo di qualita': "
            f"{'; '.join(reasons)}. Dettagli nella pagina Consumo AI."
        ),
        data={"lavoro": task, "modello": model, "versione": version, "motivi": reasons},
    )


def cooling_alert(wait_id: int, instrument: str, reasons: list[str]) -> Alert:
    """L'acquisto fuori piano ha finito le 48 ore di attesa (ADR 0060). Una volta sola."""
    key = f"riflessione:{wait_id}"
    return Alert(
        kind=AlertKind.COOLING,
        instrument=instrument,
        key=key,
        ref=key,
        text=(
            f"{instrument}: finito il periodo di riflessione sull'acquisto fuori piano "
            f"({'; '.join(reasons)}). Confermalo o lascialo perdere nel Diario."
        ),
        data={"attesa": wait_id, "motivi": reasons},
    )


def year_end_alert(year: int, todo: list[str]) -> Alert:
    """Promemoria di dicembre per la revisione di fine anno (ADR 0065). Una volta l'anno."""
    key = f"fine_anno:{year}"
    what = f"da fare: {', '.join(todo)}" if todo else "niente di urgente, solo i promemoria"
    return Alert(
        kind=AlertKind.YEAR_END,
        instrument="ANNO",
        key=key,
        ref=key,
        text=f"Revisione di fine {year}: {what}. Lista completa nella pagina Fine anno.",
        data={"anno": year, "da_fare": todo},
    )


def red_flag_alert(instrument: str, day: date, code: str, severity: str, label: str) -> Alert:
    """Nuovo campanello d'allarme in un deposito SEC (ADR 0067). Una volta per deposito."""
    key = f"campanello:{instrument}:{code}:{day.isoformat()}"
    return Alert(
        kind=AlertKind.RED_FLAG,
        instrument=instrument,
        key=key,
        ref=key,
        text=(
            f"{instrument}: {label} ({code}, {day.strftime('%d/%m/%Y')}, {severity}). "
            "Leggi il deposito dalla pagina del titolo, scheda Campanelli d'allarme."
        ),
        data={"codice": code, "data": day.isoformat(), "gravita": severity},
    )


def select_new(
    alerts: Iterable[Alert],
    sent_refs: set[str],
    recent_keys: dict[str, datetime],
    now: datetime,
    repeat_days: int = REPEAT_DAYS,
) -> list[Alert]:
    """Toglie gli avvisi gia' inviati (stesso ``ref``) o ripetuti entro ``repeat_days``
    (stessa ``key``); due avvisi identici nella stessa notte diventano uno."""
    out: list[Alert] = []
    seen: set[str] = set()
    limit = now - timedelta(days=repeat_days)
    for a in alerts:
        if a.ref in sent_refs or a.key in seen:
            continue
        last = recent_keys.get(a.key)
        if last is not None and last > limit:
            continue
        seen.add(a.key)
        out.append(a)
    return sorted(out, key=lambda a: (KIND_ORDER[a.kind], a.instrument))


TITLES = {
    AlertKind.ZONE_IN: "Zona di ingresso",
    AlertKind.ZONE_OUT: "Zona di ingresso",
    AlertKind.PERSONAL_IN: "Il tuo prezzo di ingresso",
    AlertKind.PERSONAL_OUT: "Il tuo prezzo di ingresso",
    AlertKind.JUDGMENT: "Giudizi cambiati",
    AlertKind.BASE: "Valore Base",
    AlertKind.CORRELATION: "Correlazioni",
    AlertKind.VAR: "Rischio del portafoglio simulato",
    AlertKind.REVIEW: "Decisioni da rivedere",
    AlertKind.NEWS_MOVE: "Movimenti anomali e notizie",
    AlertKind.EARNINGS: "Risultati in arrivo",
    AlertKind.TAX_LOSS: "Zainetto fiscale",
    AlertKind.CRASH: "Il tuo piano per i crolli",
    AlertKind.THESIS: "Tesi rotte",
    AlertKind.AI_BUDGET: "Consumo AI",
    AlertKind.AI_MONTH: "Bilancio mensile di Claude",
    AlertKind.AI_QUALITY: "Qualita' dei testi AI",
    AlertKind.COOLING: "Periodo di riflessione finito",
    AlertKind.YEAR_END: "Revisione di fine anno",
    AlertKind.RED_FLAG: "Campanelli d'allarme nei depositi",
}


def format_message(alerts: Sequence[Alert], day: date) -> str:
    """Un solo messaggio con tutti gli avvisi della notte, raggruppati."""
    lines = [f"Investment Intelligence - avvisi del {day.strftime('%d/%m/%Y')}"]
    current = None
    for a in alerts:
        title = TITLES[a.kind]
        if title != current:
            lines += ["", title]
            current = title
        lines.append(f"- {a.text}")
    lines += ["", "Descrivono cambiamenti dei dati, non sono ordini di acquisto o vendita."]
    return "\n".join(lines)


KEY_STEPS = (30, 14, 7, 3, 1)


def ai_key_step(days_left: int) -> int | None:
    """Gradino dell'avviso: 30, 14, 7, 3, 1 giorni prima, 0 se scaduta; None se lontana."""
    if days_left <= 0:
        return 0
    steps = [s for s in KEY_STEPS if days_left <= s]
    return min(steps) if steps else None


def ai_key_alert(expires: date, days_left: int) -> Alert | None:
    """Promemoria della scadenza della chiave API di Claude (ADR 0087), un avviso per
    gradino."""
    step = ai_key_step(days_left)
    if step is None:
        return None
    key = f"chiave_ai:{expires.isoformat()}:{step}"
    when = (
        f"e' scaduta il {expires:%d/%m/%Y}"
        if days_left <= 0
        else f"scade tra {days_left} giorni ({expires:%d/%m/%Y})"
    )
    return Alert(
        kind=AlertKind.AI_KEY,
        instrument="AI",
        key=key,
        ref=key,
        text=(
            f"Chiave API di Claude: {when}. Creane una nuova nella Claude Console, mettila in "
            "IIP_ANTHROPIC_API_KEY nel file .env con la nuova scadenza in IIP_AI_KEY_EXPIRES, "
            "poi lancia aggiorna.bat."
        ),
        data={"scadenza": expires.isoformat(), "giorni": days_left},
    )
