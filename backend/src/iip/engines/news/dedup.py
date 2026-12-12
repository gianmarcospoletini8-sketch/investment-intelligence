"""Raggruppa la stessa notizia riportata da piu' fonti o testate (ADR 0035).

Due notizie dello stesso titolo sono la stessa storia se hanno lo stesso indirizzo, oppure
se sono uscite entro ``WINDOW`` dalla prima del gruppo e i loro titoli condividono almeno
``MIN_JACCARD`` delle parole significative. Il gruppo prende l'ora della prima uscita (la
notizia era pubblica da allora) e come titolo quello della fonte ufficiale, se c'e', o
altrimenti il primo uscito. I comunicati ufficiali non si fondono tra loro: ogni deposito e'
un evento distinto.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from iip.dal.news import NewsItem, NewsKind

WINDOW = timedelta(hours=36)
MIN_JACCARD = 0.6
MIN_WORDS = 3
STOPWORDS = frozenset(
    "a an and the of to in on for with by at from as is are be its it this that after "
    "says said over amid vs inc corp co ltd plc nv sa ag il lo la le i gli di da del della "
    "dei delle e per con su un una".split()
)


def words(headline: str) -> frozenset[str]:
    """Parole significative di un titolo: minuscole, senza accenti e punteggiatura."""
    text = unicodedata.normalize("NFKD", headline).encode("ascii", "ignore").decode()
    # Toglie la testata in coda ("... - Reuters", "... | Barron's").
    text = re.split(r"\s+[-|–]\s+(?=[^-|–]{1,40}$)", text)[0]
    toks = re.findall(r"[a-z0-9]+(?:\.[0-9]+)?", text.lower())
    return frozenset(t for t in toks if t not in STOPWORDS and len(t) > 1)


def jaccard(a: frozenset[str], b: frozenset[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


@dataclass
class Story:
    """Una storia: una o piu' notizie sullo stesso fatto."""

    items: list[NewsItem] = field(default_factory=list)
    _words: frozenset[str] = frozenset()

    @property
    def first(self) -> NewsItem:
        return min(self.items, key=lambda n: n.published_at)

    @property
    def published_at(self) -> datetime:
        return self.first.published_at

    @property
    def lead(self) -> NewsItem:
        official = [n for n in self.items if n.kind is NewsKind.OFFICIAL]
        return min(official or self.items, key=lambda n: n.published_at)

    @property
    def sources(self) -> list[str]:
        return sorted({n.provenance.source_id for n in self.items})

    @property
    def publishers(self) -> list[str]:
        return sorted({n.publisher for n in self.items if n.publisher})


def group_stories(items: list[NewsItem]) -> list[Story]:
    """Storie di un titolo, dalla piu' recente. L'ordine di ingresso non conta."""
    stories: list[Story] = []
    by_url: dict[str, Story] = {}
    for n in sorted(items, key=lambda n: (n.published_at, n.provenance.source_id)):
        w = words(n.headline)
        target = by_url.get(n.url) if n.url else None
        if target is None and n.kind is NewsKind.NEWS and len(w) >= MIN_WORDS:
            for st in reversed(stories):
                if n.published_at - st.published_at > WINDOW:
                    break
                if st.lead.kind is NewsKind.NEWS and jaccard(w, st._words) >= MIN_JACCARD:
                    target = st
                    break
        if target is None:
            target = Story(_words=w)
            stories.append(target)
        target.items.append(n)
        stories.sort(key=lambda s: s.published_at)
        if n.url:
            by_url[n.url] = target
    return sorted(stories, key=lambda s: s.published_at, reverse=True)
