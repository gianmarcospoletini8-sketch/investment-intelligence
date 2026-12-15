"""Notizie per l'uso di tutti i giorni (passo N.4, ADR 0052).

- **Prossimi risultati** di un titolo: data annunciata (calendario Finnhub) oppure stimata
  dai comunicati sui risultati passati, dichiarando quale delle due.
- **Movimenti anomali**: le sedute recenti in cui il titolo si e' mosso molto piu' di quanto
  spiega il mercato, con le notizie arrivate per quella seduta.
- **Avvisi** per la notte: movimento anomalo nell'ultima seduta, risultati in arrivo entro
  ``EARNINGS_ALERT_DAYS`` giorni (con quanto si muove di solito il titolo quel giorno).
- **Notizie della watchlist**: per ogni titolo, risultati in arrivo, ultimo movimento e le
  notizie rilevanti degli ultimi giorni.

Tutto con i dati noti alla data.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta
from typing import Any

from iip.analysis import news_impact
from iip.analysis.news import news_view
from iip.analysis.series import load_series
from iip.core.watchlist import WatchedInstrument, Watchlist
from iip.db.repository import Repository
from iip.engines.alerts.rules import Alert, AlertKind
from iip.engines.news.moves import MIN_ABS, Z_ALERT, Z_MARK, Move, estimate_next_earnings, moves
from iip.engines.news.topics import official_topics

MOVE_YEARS = 2
EARNINGS_ALERT_DAYS = 7
HOURS = {
    "bmo": "prima dell'apertura",
    "amc": "dopo la chiusura",
    "dmh": "a borsa aperta",
    "": "ora non indicata",
}


def _pct(x: float, digits: int = 1) -> str:
    return f"{x * 100:+.{digits}f}%".replace(".", ",")


def _it_date(d: date) -> str:
    return d.strftime("%d/%m/%Y")


def targets(wl: Watchlist, only: list[str] | None = None) -> list[WatchedInstrument]:
    wanted = {x.upper() for x in only} if only else None
    return [i for i in news_impact.stock_targets(wl) if wanted is None or i.id.upper() in wanted]


# --- prossimi risultati --------------------------------------------------------------------


def next_earnings(
    repo: Repository,
    item: WatchedInstrument,
    as_of: datetime,
    calendar: dict[str, list[Any]] | None = None,
) -> dict[str, Any] | None:
    today = as_of.date()
    cal = calendar if calendar is not None else repo.earnings_dates(as_of)
    rows = [r for r in cal.get(item.id, []) if r.report_date >= today]
    if rows:
        r = rows[0]
        return {
            "data": r.report_date.isoformat(),
            "ora": r.hour,
            "ora_testo": HOURS.get(r.hour, HOURS[""]),
            "giorni": (r.report_date - today).days,
            "stima": False,
            "fonte": r.source_id,
            "trimestre": (
                f"{r.fiscal_quarter}T {r.fiscal_year}"
                if r.fiscal_quarter and r.fiscal_year
                else None
            ),
            "utile_per_azione_atteso": r.eps_estimate,
            "nota": "Data annunciata, dal calendario dei risultati della fonte.",
        }
    since = as_of - timedelta(days=round(365.25 * 2))
    past = [
        n.published_at.date()
        for n in repo.news_items(item.id, as_of, since=since)
        if "risultati" in official_topics(n.categories)
    ]
    est = estimate_next_earnings(past, today)
    if est is None:
        return None
    return {
        "data": est.isoformat(),
        "ora": "",
        "ora_testo": HOURS[""],
        "giorni": (est - today).days,
        "stima": True,
        "fonte": "sec_filings",
        "trimestre": None,
        "utile_per_azione_atteso": None,
        "nota": "Stima: ultima data dei risultati piu' l'intervallo tipico tra due "
        "trimestrali (comunicati SEC). La data vera puo' cambiare di qualche giorno.",
    }


# --- movimenti anomali ---------------------------------------------------------------------


def _moves(
    repo: Repository, wl: Watchlist, item: WatchedInstrument, as_of: datetime, days: int
) -> tuple[list[Move], str]:
    bench = news_impact.default_benchmark(item)
    bitem = wl.instrument(bench)
    stock, _ = load_series(repo, item.id, list(item.sources), as_of, MOVE_YEARS)
    market, _ = load_series(repo, bench, list(bitem.sources) if bitem else [], as_of, MOVE_YEARS)
    start = as_of.date() - timedelta(days=days)
    sessions = [p.trade_date for p in stock.points if p.trade_date >= start]
    return moves(stock.returns(), market.returns(), sessions), bench


def _move_json(m: Move) -> dict[str, Any]:
    return {
        "seduta": m.session.isoformat(),
        "movimento_anomalo": round(m.abnormal, 5),
        "volte_deviazione_tipica": round(m.z, 2),
        "rendimento_titolo": round(m.stock_return, 5),
        "rendimento_indice": round(m.market_return, 5),
        "beta": round(m.beta, 3),
        "anomalo": m.alert,
    }


def _stories_by_session(view: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    out: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for s in view["storie"]:
        if s["seduta_reazione"]:
            out[s["seduta_reazione"]].append(s)
    return out


def _brief(s: dict[str, Any]) -> dict[str, Any]:
    ai = s.get("ai") or {}
    return {
        "titolo": s["titolo"],
        "tipo": s["tipo"],
        "argomento": s["argomento_nome"],
        "tono": ai.get("tono"),
        "rilevanza": ai.get("rilevanza"),
        "url": s["url"],
        "testata": s["testata"],
        "pubblicata": s["pubblicata"],
    }


def _rank_story(s: dict[str, Any]) -> tuple[int, int]:
    """Prima i comunicati ufficiali, poi le notizie piu' rilevanti per l'AI."""
    ai = s.get("ai") or {}
    rel = {"alta": 0, "media": 1}.get(ai.get("rilevanza") or "", 2)
    return (0 if s["tipo"] == "ufficiale" else 1, rel)


def news_moves(
    repo: Repository, wl: Watchlist, instrument: str, as_of: datetime, days: int = 90
) -> dict[str, Any]:
    """Prossimi risultati e sedute con movimento anomalo (|z| >= ``Z_MARK``) del titolo."""
    item = wl.instrument(instrument)
    if item is None:
        raise LookupError(f"{instrument} non e' nella watchlist")
    if not item.subject or item.riferimento:
        raise ValueError(f"{instrument} non e' un titolo con un emittente")
    ms, bench = _moves(repo, wl, item, as_of, days)
    by_session = _stories_by_session(news_view(repo, wl, instrument, as_of, days + 7))
    marked = []
    for m in ms:
        if abs(m.z) < Z_MARK:
            continue
        stories = sorted(by_session.get(m.session.isoformat(), []), key=_rank_story)
        marked.append(_move_json(m) | {"notizie": [_brief(s) for s in stories[:5]]})
    return {
        "instrument": instrument,
        "as_of": as_of.isoformat(),
        "indice": bench,
        "prossimi_risultati": next_earnings(repo, item, as_of),
        "sedute": [_move_json(m) for m in ms],
        "movimenti_forti": marked[::-1],
        "soglie": {"evidenziati": Z_MARK, "avviso": Z_ALERT, "minimo_assoluto": MIN_ABS},
        "nota": (
            f"Movimento anomalo = rendimento del titolo meno quello atteso da {bench} con il "
            "modello di mercato stimato sulle sedute prima. 'Volte la deviazione tipica' dice "
            "quanto e' insolito: sopra 2,5 succede in meno di un giorno su 50 per caso."
        ),
    }


# --- avvisi della notte --------------------------------------------------------------------


def _earnings_weight(
    repo: Repository, wl: Watchlist, item: WatchedInstrument, as_of: datetime
) -> str:
    try:
        rep = news_impact.impact_report(repo, wl, item.id, as_of, 10)
    except (LookupError, ValueError):
        return ""
    res = rep["per_argomento"].get("risultati")
    if not res or not res.get("movimento_medio") or res["eventi"] < 5:
        return ""
    text = f"; di solito quel giorno si muove del {res['movimento_medio'] * 100:.1f}%".replace(
        ".", ","
    )
    if res.get("volte_giorno_normale"):
        times = f"{res['volte_giorno_normale']:.1f}".replace(".", ",")
        text += f" oltre il mercato, {times} volte un giorno normale"
    return text


def news_alerts(repo: Repository, wl: Watchlist, as_of: datetime, now: datetime) -> list[Alert]:
    """Movimento anomalo dell'ultima seduta e risultati in arrivo."""
    out: list[Alert] = []
    cal = repo.earnings_dates(as_of)
    today = as_of.date()
    for item in targets(wl):
        try:
            ms, bench = _moves(repo, wl, item, as_of, 7)
        except ValueError:
            ms, bench = [], ""
        last = ms[-1] if ms else None
        if last is not None and last.alert and (today - last.session).days <= 4:
            view = news_view(repo, wl, item.id, as_of, 14)
            stories = sorted(
                _stories_by_session(view).get(last.session.isoformat(), []), key=_rank_story
            )
            if stories:
                s = stories[0]
                tone = (s.get("ai") or {}).get("tono")
                why = f'notizia: "{s["titolo"][:140]}"' + (f" (tono {tone})" if tone else "")
                if len(stories) > 1:
                    why += f" e altre {len(stories) - 1}"
            else:
                why = "nessuna notizia trovata nelle fonti: da controllare"
            out.append(
                Alert(
                    kind=AlertKind.NEWS_MOVE,
                    instrument=item.id,
                    key=f"mossa:{item.id}:{last.session.isoformat()}",
                    ref=f"mossa:{item.id}:{last.session.isoformat()}",
                    text=(
                        f"{item.id} {_pct(last.abnormal)} oltre {bench} il "
                        f"{_it_date(last.session)} ({f'{abs(last.z):.1f}'.replace('.', ',')} "
                        f"volte il solito); {why}"
                    ),
                    data=_move_json(last),
                )
            )
        nxt = next_earnings(repo, item, as_of, cal)
        if nxt is not None and 0 <= nxt["giorni"] <= EARNINGS_ALERT_DAYS:
            day = date.fromisoformat(nxt["data"])
            when = "stimati per il" if nxt["stima"] else "il"
            hour = "" if nxt["stima"] or not nxt["ora"] else f" ({nxt['ora_testo']})"
            out.append(
                Alert(
                    kind=AlertKind.EARNINGS,
                    instrument=item.id,
                    key=f"risultati:{item.id}:{nxt['data']}",
                    ref=f"risultati:{item.id}:{nxt['data']}",
                    text=(
                        f"{item.id} presenta i risultati {when} {_it_date(day)}{hour}"
                        f"{_earnings_weight(repo, wl, item, as_of)}. Meglio non comprare "
                        "tutto alla vigilia."
                    ),
                    data=nxt,
                )
            )
    return out


# --- notizie della watchlist ---------------------------------------------------------------


def news_feed(repo: Repository, wl: Watchlist, as_of: datetime, days: int = 7) -> dict[str, Any]:
    """Per ogni titolo: risultati in arrivo, ultimo movimento, notizie rilevanti recenti."""
    cal = repo.earnings_dates(as_of)
    rows = []
    since = (as_of - timedelta(days=days)).isoformat()
    for item in targets(wl):
        view = news_view(repo, wl, item.id, as_of, days)
        relevant = [
            s
            for s in view["storie"]
            if s["pubblicata"] >= since
            and (
                s["tipo"] == "ufficiale"
                or (
                    s.get("ai")
                    and s["ai"]["riguarda"] == "si"
                    and s["ai"]["rilevanza"] in ("alta", "media")
                )
            )
        ]
        try:
            ms, _ = _moves(repo, wl, item, as_of, 7)
        except ValueError:
            ms = []
        rows.append(
            {
                "instrument": item.id,
                "prossimi_risultati": next_earnings(repo, item, as_of, cal),
                "ultimo_movimento": _move_json(ms[-1]) if ms else None,
                "tono": view["riepilogo"]["tono_ultimi_giorni"],
                "storie_totali": sum(1 for s in view["storie"] if s["pubblicata"] >= since),
                "notizie": [_brief(s) for s in sorted(relevant, key=_rank_story)[:6]],
            }
        )
    rows.sort(
        key=lambda r: (
            r["prossimi_risultati"]["giorni"] if r["prossimi_risultati"] else 999,
            -abs((r["ultimo_movimento"] or {}).get("volte_deviazione_tipica") or 0),
        )
    )
    return {
        "as_of": as_of.isoformat(),
        "giorni": days,
        "titoli": rows,
        "nota": (
            "Notizie rilevanti = comunicati ufficiali e notizie che l'AI giudica sulla "
            "societa' con rilevanza media o alta. Non sono consigli di acquisto o vendita."
        ),
    }
