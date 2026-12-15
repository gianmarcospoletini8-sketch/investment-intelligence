"""Quali notizie far leggere all'AI e come usarne il tono (ADR 0038). Solo Python.

- **Scelta**: solo notizie delle testate pubblicate negli ultimi giorni (mai l'archivio:
  l'AI conosce come sono andate le cose dopo, sarebbe uno sguardo al futuro), una per
  storia (la principale), non ancora classificate ne' in attesa, al massimo ``cap`` per
  titolo: prima quelle riprese da piu' testate, poi quelle che citano il simbolo, poi le
  piu' recenti.
- **Eventi di tono**: per lo studio degli eventi, le sedute con notizie che riguardano la
  societa', con rilevanza alta o media e un tono netto (positivo o negativo). I commenti
  sull'andamento del titolo sono esclusi: descrivono il movimento del prezzo, non lo
  causano.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from iip.dal.news import NewsItem, NewsKind
from iip.engines.news.dedup import Story
from iip.engines.news.sessions import Exchange, reaction_session

Key = tuple[str, str]  # (fonte, identificativo nella fonte)

TONES = ("positivo", "negativo", "neutro", "misto")
RELEVANCE = ("alta", "media", "bassa")
ABOUT = ("si", "in_parte", "no")
TONE_EVENT_RELEVANCE = ("alta", "media")
TONE_EVENT_EXCLUDED_TOPICS = ("prezzo",)


def key_of(item: NewsItem) -> Key:
    return (item.provenance.source_id, item.provenance.source_ref or "")


def mentions(headline: str, symbol: str) -> bool:
    """Il titolo cita il simbolo come parola intera (es. 'AAPL', '$AAPL')."""
    if not symbol:
        return False
    return re.search(rf"(?<![A-Za-z0-9]){re.escape(symbol)}(?![A-Za-z0-9])", headline) is not None


def pick_for_labeling(
    stories: list[Story],
    done: set[Key],
    now: datetime,
    lookback_days: int,
    cap: int,
    symbol: str = "",
) -> list[NewsItem]:
    """Notizie principali da classificare, al massimo ``cap``, dalla piu' importante."""
    since = now - timedelta(days=lookback_days)
    chosen: list[tuple[Story, NewsItem]] = []
    for st in stories:
        lead = st.lead
        if lead.kind is not NewsKind.NEWS or lead.published_at < since:
            continue
        if lead.published_at > now or key_of(lead) in done:
            continue
        chosen.append((st, lead))
    chosen.sort(
        key=lambda p: (
            -len(p[0].items),
            not mentions(p[1].headline, symbol),
            -p[1].published_at.timestamp(),
        )
    )
    return [lead for _, lead in chosen[:cap]]


@dataclass(frozen=True)
class Label:
    """La parte della classificazione che serve ai calcoli."""

    about: str
    topic: str
    tone: str
    relevance: str


@dataclass(frozen=True)
class ToneDay:
    session: date
    tone: str  # positivo o negativo
    headline: str
    ref: str


def tone_days(
    stories: list[Story], labels: dict[Key, Label], sessions: list[date], ex: Exchange
) -> list[ToneDay]:
    """Una riga per seduta con tono netto: se nella stessa seduta ci sono notizie
    positive e negative rilevanti, la seduta e' mista e si esclude."""
    by_session: dict[date, list[tuple[str, NewsItem]]] = {}
    for st in stories:
        lead = st.lead
        lab = labels.get(key_of(lead))
        if lab is None or lead.kind is not NewsKind.NEWS:
            continue
        if lab.about != "si" or lab.relevance not in TONE_EVENT_RELEVANCE:
            continue
        if lab.topic in TONE_EVENT_EXCLUDED_TOPICS or lab.tone not in ("positivo", "negativo"):
            continue
        reaction = reaction_session(st.published_at, sessions, ex)
        if reaction.session is None:
            continue
        by_session.setdefault(reaction.session, []).append((lab.tone, lead))
    out = []
    for session in sorted(by_session):
        rows = by_session[session]
        tones = {t for t, _ in rows}
        if len(tones) != 1:
            continue
        tone, lead = rows[0]
        out.append(ToneDay(session, tone, lead.headline, key_of(lead)[1]))
    return out
