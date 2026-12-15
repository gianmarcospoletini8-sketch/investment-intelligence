"""Peso degli eventi sul prezzo, per titolo e per tipo di comunicato (ADR 0036).

Gli eventi studiati sono i comunicati ufficiali (8-K con i loro item, 6-K): hanno uno
storico lungo, un orario preciso e una classificazione che non dipende dall'AI. Le notizie
delle testate sono quasi quotidiane per i titoli piu' seguiti: senza sapere quali contano
(classificazione AI, passo N.3) farebbero di quasi ogni giorno un "giorno di notizie", per
questo nel calcolo principale sono solo contate.

Dalla versione 1.1 (ADR 0038) c'e' anche il **tono**: le sedute con notizie delle testate
che l'AI ha giudicato rilevanti per la societa' e chiaramente positive o negative formano
due gruppi a parte, con il test sulla direzione (le positive fanno salire il titolo?).
L'archivio con il tono cresce solo da quando la classificazione e' attiva: per mesi gli
eventi saranno pochi.

Tutti i dati sono quelli noti alla data ``as_of``: prezzi, dividendi, split e comunicati.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

from iip.analysis.series import load_series
from iip.core.watchlist import WatchedInstrument, Watchlist
from iip.dal.news import NewsKind
from iip.db.repository import Repository
from iip.engines.news.dedup import group_stories
from iip.engines.news.impact import (
    ALPHA,
    EST_DAYS,
    GAP_DAYS,
    MIN_EVENTS_FOR_TEST,
    WINDOWS,
    Event,
    EventResult,
    GroupSummary,
    StudyResult,
    event_study,
    summarize,
)
from iip.engines.news.selection import Label, tone_days
from iip.engines.news.sessions import exchange_for, reaction_session
from iip.engines.news.topics import PRIORITY, TOPICS, main_topic

MODEL = "impatto_notizie"
VERSION = "1.1"  # 1.1: gruppi per tono delle notizie (ADR 0038)
DISCLAIMER = (
    "Misura statistica del passato su dati pubblici: non prevede il prossimo movimento e "
    "non e' consulenza finanziaria."
)
METHOD = (
    f"Modello di mercato stimato su {EST_DAYS} sedute che finiscono {GAP_DAYS} sedute prima di "
    "ogni evento (senza le sedute di altri eventi); movimento anomalo = rendimento del titolo "
    "meno quello atteso dall'indice. 'Volte un giorno normale' confronta il movimento anomalo "
    "del giorno dell'evento con quello delle sedute senza eventi (test di Mann-Whitney)."
)
ALL = "tutti"
TONE_GROUPS = {
    "tono_positivo": "Notizie positive (giudizio AI)",
    "tono_negativo": "Notizie negative (giudizio AI)",
}


def default_benchmark(item: WatchedInstrument) -> str:
    return item.benchmark or ("SPY" if item.currency == "USD" else "EXSA")


def stock_targets(wl: Watchlist) -> list[WatchedInstrument]:
    return [i for i in wl.instruments if i.subject and not i.riferimento]


def _pct(x: float | None, digits: int = 1) -> str:
    return "n.d." if x is None else f"{x * 100:+.{digits}f}%".replace(".", ",")


def _abs_pct(x: float, digits: int = 1) -> str:
    return f"{x * 100:.{digits}f}%".replace(".", ",")


def _round(x: float | None, n: int = 4) -> float | None:
    return None if x is None else round(x, n)


def summary_json(s: GroupSummary) -> dict[str, Any]:
    return {
        "eventi": s.events,
        "movimento_medio": _round(s.mean_abs_ar0),
        "movimento_mediano": _round(s.median_abs_ar0),
        "volte_giorno_normale": _round(s.times_normal, 2),
        "p_valore_peso": _round(s.magnitude_p),
        "peso_significativo": s.magnitude_significant,
        "quota_eventi_forti": round(s.significant_share, 3),
        "car_medio": {k: _round(v) for k, v in s.mean_car.items()},
        "direzione_t": _round(s.direction_t, 2),
        "direzione_p": _round(s.direction_p),
        "continuazione": _round(s.continuation),
        "continuazione_p": _round(s.continuation_p),
        "volume_rispetto_al_solito": _round(s.mean_volume_ratio, 2),
    }


def reading(name: str, s: GroupSummary) -> str:
    """Una frase in italiano, costruita dai numeri (nessun testo inventato)."""
    if s.events < MIN_EVENTS_FOR_TEST:
        return (
            f"{name}: {s.events} eventi, troppo pochi per un test (ne servono almeno "
            f"{MIN_EVENTS_FOR_TEST}); movimento medio {_abs_pct(s.mean_abs_ar0)} oltre il mercato."
        )
    text = (
        f"{name}: nel giorno dell'evento il titolo si muove in media del {_abs_pct(s.mean_abs_ar0)}"
    )
    text += " oltre quanto spiega il mercato"
    if s.times_normal is not None:
        text += f", {s.times_normal:.1f} volte un giorno normale".replace(".", ",")
    text += (
        " (differenza significativa)."
        if s.magnitude_significant
        else (" (differenza non significativa: potrebbe essere caso).")
    )
    if s.continuation is not None and s.continuation_p is not None:
        if s.continuation_p < ALPHA:
            verso = "prosegue nella stessa direzione" if s.continuation > 0 else "torna indietro"
            text += (
                f" Nelle 4 settimane dopo il prezzo {verso} "
                f"(in media {_abs_pct(abs(s.continuation))})."
            )
        else:
            text += " Dopo i primi due giorni nessuna deriva significativa."
    return text


def tone_reading(name: str, s: GroupSummary) -> str:
    """Per i gruppi di tono conta il verso: CAR medio dei primi due giorni, con segno."""
    car = s.mean_car.get("due_giorni")
    if s.events < MIN_EVENTS_FOR_TEST or car is None:
        return (
            f"{name}: {s.events} sedute, troppo poche per un test (ne servono almeno "
            f"{MIN_EVENTS_FOR_TEST})."
        )
    verso = "sale" if car > 0 else "scende"
    text = (
        f"{name}: {s.events} sedute; nei primi due giorni il titolo {verso} in media del "
        f"{_abs_pct(abs(car))} oltre quanto spiega il mercato"
    )
    if s.direction_p is not None and s.direction_p < ALPHA:
        return text + " (direzione significativa)."
    return text + " (direzione non significativa: potrebbe essere caso)."


def _event_json(r: EventResult) -> dict[str, Any]:
    return {
        "seduta": r.event.session.isoformat(),
        "argomento": r.event.topic,
        "argomento_nome": TOPICS[r.event.topic],
        "titolo": r.event.label,
        "riferimento": r.event.ref,
        "movimento_anomalo": round(r.ar[0], 4),
        "z": round(r.z0, 2),
        "forte": abs(r.z0) > 1.96,
        "car": {k: _round(v) for k, v in r.car.items()},
        "volume_rispetto_al_solito": _round(r.volume_ratio, 2),
        "beta": round(r.beta, 2),
    }


def _tone_events(
    repo: Repository, item: WatchedInstrument, as_of: datetime, news: list[Any], sessions: list[Any]
) -> list[Event]:
    """Sedute con notizie delle testate di tono netto, secondo la classificazione AI."""
    rows = repo.news_labels(item.id, as_of)
    labels = {
        k: Label(r.about or "", r.topic or "", r.tone or "", r.relevance or "")
        for k, r in rows.items()
        if r.status == "ok"
    }
    if not labels:
        return []
    stories = group_stories([n for n in news if n.kind is NewsKind.NEWS])
    days = tone_days(stories, labels, sessions, exchange_for(item.currency))
    return [Event(d.session, f"tono_{d.tone}", d.headline, d.ref) for d in days]


def _events_for(
    repo: Repository, item: WatchedInstrument, as_of: datetime, since: datetime, sessions: list[Any]
) -> tuple[list[Event], dict[str, int], list[Event]]:
    news = repo.news_items(item.id, as_of, since=since)
    official = [n for n in news if n.kind is NewsKind.OFFICIAL]
    ex = exchange_for(item.currency)
    events: dict[tuple[Any, str], Event] = {}
    pending = 0
    for st in group_stories(official):
        topic = main_topic(st.lead)
        reaction = reaction_session(st.published_at, sessions, ex)
        if reaction.session is None:
            pending += 1
            continue
        key = (reaction.session, topic)
        if key not in events:
            events[key] = Event(
                reaction.session, topic, st.lead.headline, st.lead.provenance.source_ref or ""
            )
    headline_days = {
        n.published_at.astimezone(ex.tz).date() for n in news if n.kind is NewsKind.NEWS
    }
    counts = {
        "comunicati": len(official),
        "notizie_testate": len(news) - len(official),
        "giorni_con_notizie_testate": len(headline_days),
        "in_attesa_di_seduta": pending,
    }
    tone = _tone_events(repo, item, as_of, news, sessions)
    counts["sedute_con_tono_ai"] = len(tone)
    return sorted(events.values(), key=lambda e: e.session), counts, tone


def _rank(topic: str) -> int:
    return PRIORITY.index(topic) if topic in PRIORITY else len(PRIORITY)


def _groups(study: StudyResult) -> dict[str, list[EventResult]]:
    """Per argomento, e 'tutti' con un solo evento per seduta (il piu' importante)."""
    groups: dict[str, list[EventResult]] = defaultdict(list)
    best: dict[Any, EventResult] = {}
    for r in study.results:
        groups[r.event.topic].append(r)
        cur = best.get(r.event.session)
        if cur is None or _rank(r.event.topic) < _rank(cur.event.topic):
            best[r.event.session] = r
    groups[ALL] = sorted(best.values(), key=lambda r: r.event.session)
    return groups


def _study(
    repo: Repository, wl: Watchlist, item: WatchedInstrument, as_of: datetime, years: int
) -> tuple[StudyResult, dict[str, Any], StudyResult | None]:
    bench = default_benchmark(item)
    if bench == item.id:
        raise ValueError("il titolo e' il suo stesso indice di riferimento")
    bitem = wl.instrument(bench)
    stock, notes = load_series(repo, item.id, list(item.sources), as_of, years)
    market, bnotes = load_series(repo, bench, list(bitem.sources) if bitem else [], as_of, years)
    sessions = [p.trade_date for p in stock.points]
    since = as_of - timedelta(days=round(365.25 * years))
    events, counts, tone_events = _events_for(repo, item, as_of, since, sessions)
    bars = repo.bars_as_of(item.id, stock.start, stock.end, as_of).get(stock.source_id, [])
    volumes = {b.trade_date: float(b.volume) for b in bars if b.volume}
    breaks = [p.trade_date for p in stock.points if p.split]
    study = event_study(stock.returns(), market.returns(), events, volumes, breaks)
    tone = (
        event_study(stock.returns(), market.returns(), tone_events, volumes, breaks)
        if tone_events
        else None
    )
    meta = {
        "indice": bench,
        "fonte_prezzi": stock.source_id,
        "dal": stock.start.isoformat(),
        "al": stock.end.isoformat(),
        "conteggi": counts,
        "note": notes + [f"{bench}: {n}" for n in bnotes],
    }
    return study, meta, tone


def _tone_groups(tone: StudyResult | None) -> dict[str, list[EventResult]]:
    groups: dict[str, list[EventResult]] = defaultdict(list)
    for r in tone.results if tone else []:
        groups[r.event.topic].append(r)
    return groups


def _tone_section(
    groups: dict[str, list[EventResult]], normal_abs_z: list[float]
) -> tuple[dict[str, Any], list[str]]:
    section: dict[str, Any] = {}
    lines = []
    for key, name in TONE_GROUPS.items():
        rs = groups.get(key)
        if not rs:
            continue
        s = summarize(rs, normal_abs_z)
        section[key] = {"nome": name, **summary_json(s)}
        lines.append(tone_reading(name, s))
    return section, lines


def impact_report(
    repo: Repository, wl: Watchlist, instrument: str, as_of: datetime, years: int = 10
) -> dict[str, Any]:
    item = wl.instrument(instrument)
    if item is None:
        raise LookupError(f"{instrument} non e' nella watchlist")
    if not item.subject or item.riferimento:
        raise ValueError(f"{instrument} non e' un titolo con un emittente: niente comunicati")
    study, meta, tone = _study(repo, wl, item, as_of, years)
    groups = _groups(study)
    per_topic = {}
    lettura = []
    for topic in [ALL, *PRIORITY]:
        rs = groups.get(topic)
        if not rs:
            continue
        s = summarize(rs, study.normal_abs_z)
        name = "Tutti i comunicati" if topic == ALL else TOPICS[topic]
        per_topic[topic] = {"nome": name, **summary_json(s)}
        lettura.append(reading(name, s))
    share = study.event_share_of_variance
    days_share = study.event_days / study.total_days if study.total_days else None
    if share is not None and days_share:
        lettura.insert(
            1 if lettura else 0,
            f"Le sedute con comunicati sono il {_abs_pct(days_share)} del totale ma "
            f"contengono il {_abs_pct(share)} dei movimenti non spiegati dal mercato.",
        )
    per_tone, tone_lines = _tone_section(
        _tone_groups(tone), list(tone.normal_abs_z) if tone else []
    )
    lettura += tone_lines
    return {
        "instrument": instrument,
        "as_of": as_of.isoformat(),
        "modello": f"{MODEL} {VERSION}",
        **meta,
        "sedute": study.total_days,
        "sedute_con_comunicati": study.event_days,
        "quota_sedute_con_comunicati": _round(days_share),
        "quota_varianza_anomala": _round(share),
        "lettura": lettura,
        "per_argomento": per_topic,
        "per_tono": per_tone,
        "eventi_recenti": [_event_json(r) for r in study.results[-30:][::-1]],
        "eventi_esclusi": [
            {"seduta": s.event.session.isoformat(), "argomento": s.event.topic, "motivo": s.reason}
            for s in study.skipped
        ],
        "finestre": {k: f"[{a},+{b}]" for k, (a, b) in WINDOWS.items()},
        "metodo": METHOD,
        "avvertenza": DISCLAIMER,
    }


def impact_overview(
    repo: Repository,
    wl: Watchlist,
    as_of: datetime,
    now: Callable[[], datetime],
    years: int = 10,
    save: bool = True,
) -> dict[str, Any]:
    """Tutti i titoli insieme: peso di ogni tipo di comunicato e riga per titolo."""
    started = now()
    pooled: dict[str, list[EventResult]] = defaultdict(list)
    pooled_normal: list[float] = []
    pooled_tone: dict[str, list[EventResult]] = defaultdict(list)
    pooled_tone_normal: list[float] = []
    rows = []
    errors = {}
    for item in stock_targets(wl):
        try:
            study, meta, tone = _study(repo, wl, item, as_of, years)
        except ValueError as exc:
            errors[item.id] = str(exc)
            continue
        if tone is not None:
            for key, rs in _tone_groups(tone).items():
                pooled_tone[key].extend(rs)
            pooled_tone_normal.extend(tone.normal_abs_z)
        groups = _groups(study)
        for topic, rs in groups.items():
            pooled[topic].extend(rs)
        pooled_normal.extend(study.normal_abs_z)
        allr = groups.get(ALL, [])
        res = groups.get("risultati", [])
        row: dict[str, Any] = {
            "instrument": item.id,
            "indice": meta["indice"],
            "eventi": len(allr),
            "quota_varianza_anomala": _round(study.event_share_of_variance),
            "quota_sedute_con_comunicati": _round(
                study.event_days / study.total_days if study.total_days else None
            ),
        }
        if allr:
            s = summarize(allr, study.normal_abs_z)
            row |= {
                "movimento_medio": _round(s.mean_abs_ar0),
                "volte_giorno_normale": _round(s.times_normal, 2),
            }
        if res:
            s = summarize(res, study.normal_abs_z)
            row["risultati"] = {
                "eventi": s.events,
                "movimento_medio": _round(s.mean_abs_ar0),
                "volte_giorno_normale": _round(s.times_normal, 2),
                "peso_significativo": s.magnitude_significant,
            }
        rows.append(row)
    per_topic = {}
    lettura = []
    for topic in [ALL, *PRIORITY]:
        prs = pooled.get(topic)
        if not prs:
            continue
        s = summarize(prs, pooled_normal)
        name = "Tutti i comunicati" if topic == ALL else TOPICS[topic]
        per_topic[topic] = {"nome": name, **summary_json(s)}
        lettura.append(reading(name, s))
    per_tone, tone_lines = _tone_section(pooled_tone, pooled_tone_normal)
    lettura += tone_lines
    rows.sort(key=lambda r: -(r.get("quota_varianza_anomala") or 0))
    out: dict[str, Any] = {
        "as_of": as_of.isoformat(),
        "anni": years,
        "modello": f"{MODEL} {VERSION}",
        "lettura": lettura,
        "per_argomento": per_topic,
        "per_tono": per_tone,
        "titoli": rows,
        "non_calcolati": errors,
        "metodo": METHOD,
        "avvertenza": DISCLAIMER,
    }
    if save:
        out["calc_run_id"] = repo.save_calc_run(
            MODEL,
            VERSION,
            {"anni": years, "as_of": as_of.isoformat()},
            {
                "titoli": [r["instrument"] for r in rows],
                "eventi": {k: len(v) for k, v in pooled.items()},
                "eventi_tono": {k: len(v) for k, v in pooled_tone.items()},
            },
            out,
            started,
            now(),
        )
    return out
