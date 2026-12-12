"""Vista delle notizie di un titolo (ADR 0035): storie senza doppioni, argomento ufficiale
quando c'e', seduta di borsa in cui il prezzo puo' reagire. Solo dati noti alla data."""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta
from typing import Any

from iip.core.watchlist import Watchlist
from iip.db.repository import Repository
from iip.engines.news.dedup import Story, group_stories
from iip.engines.news.sessions import exchange_for, reaction_session
from iip.engines.news.topics import TOPICS, main_topic, official_topics

DISCLAIMER = (
    "Notizie cosi' come pubblicate dalle fonti indicate. Strumento di ricerca, non "
    "consulenza finanziaria."
)
LIMITS = [
    "Comunicati ufficiali SEC (8-K, 6-K): storico lungo, solo emittenti che depositano alla SEC.",
    "Finnhub gratuito: solo titoli USA, circa un anno di storico.",
    "Yahoo: solo le notizie recenti; per i titoli europei l'archivio cresce da quando la "
    "piattaforma le salva.",
    "Le notizie delle testate restano 'da classificare' finche' non arriva la classificazione AI.",
]


def _story_json(st: Story, sessions: list[Any], currency: str) -> dict[str, Any]:
    lead = st.lead
    reaction = reaction_session(st.published_at, sessions, exchange_for(currency))
    topic = main_topic(lead)
    others = [n for n in st.items if n is not lead]
    return {
        "pubblicata": st.published_at.isoformat(),
        "ora_stimata": st.first.provenance.known_at_is_estimated,
        "seduta_reazione": reaction.session.isoformat() if reaction.session else None,
        "momento": reaction.timing.value,
        "tipo": lead.kind.value,
        "titolo": lead.headline,
        "sintesi": lead.summary,
        "url": lead.url,
        "testata": lead.publisher,
        "fonte": lead.provenance.source_id,
        "argomento": topic,
        "argomento_nome": TOPICS[topic],
        "argomenti": official_topics(lead.categories),
        "categorie": lead.categories,
        "fonti": st.sources,
        "testate": st.publishers,
        "altre_versioni": [
            {
                "fonte": n.provenance.source_id,
                "testata": n.publisher,
                "titolo": n.headline,
                "url": n.url,
                "pubblicata": n.published_at.isoformat(),
            }
            for n in sorted(others, key=lambda n: n.published_at)
        ],
    }


def news_view(
    repo: Repository, wl: Watchlist, instrument: str, as_of: datetime, days: int = 90
) -> dict[str, Any]:
    item = wl.instrument(instrument)
    if item is None:
        raise LookupError(f"{instrument} non e' nella watchlist")
    since = as_of - timedelta(days=days)
    items = repo.news_items(instrument, as_of, since=since)
    stories = group_stories(items)
    bars = repo.bars_as_of(instrument, since.date() - timedelta(days=7), as_of.date(), as_of)
    source = next((s for s in item.sources if bars.get(s)), None)
    sessions = sorted({b.trade_date for b in bars.get(source, [])}) if source else []
    out = [_story_json(st, sessions, item.currency) for st in stories]
    by_topic = Counter(s["argomento"] for s in out)
    return {
        "instrument": instrument,
        "as_of": as_of.isoformat(),
        "dal": since.date().isoformat(),
        "borsa": exchange_for(item.currency).label,
        "riepilogo": {
            "storie": len(out),
            "notizie": len(items),
            "ufficiali": sum(1 for s in out if s["tipo"] == "ufficiale"),
            "per_argomento": {
                k: {"nome": TOPICS[k], "storie": v} for k, v in by_topic.most_common()
            },
            "per_fonte": dict(Counter(n.provenance.source_id for n in items)),
        },
        "storie": out,
        "limiti": LIMITS,
        "avvertenza": DISCLAIMER,
    }


def news_status(repo: Repository, wl: Watchlist) -> dict[str, Any]:
    """Archivio delle notizie per titolo e fonte: quante, la prima e l'ultima."""
    counts = repo.news_counts()
    rows = []
    for i in wl.instruments:
        if not i.subject or i.riferimento:
            continue
        per = counts.get(i.id, {})
        rows.append(
            {
                "instrument": i.id,
                "fonti": {
                    src: {
                        "notizie": v["notizie"],
                        "prima": v["prima"].isoformat(),
                        "ultima": v["ultima"].isoformat(),
                    }
                    for src, v in sorted(per.items())
                },
                "totale": sum(v["notizie"] for v in per.values()),
            }
        )
    return {"titoli": rows, "limiti": LIMITS}
