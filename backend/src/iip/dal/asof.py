"""Vista "as of": cosa era noto a una certa data.

E' l'unico modo in cui il motore di backtest legge i dati (ADR 0002). Per ogni combinazione
(soggetto, grandezza, periodo, unita', fonte) restituisce l'ultima versione con
``known_at <= t``: le revisioni e le riesposizioni successive a ``t`` sono invisibili.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime

from iip.dal.models import Fact


def _key(f: Fact) -> tuple[object, ...]:
    return (
        f.subject,
        f.metric,
        f.period.type,
        f.period.start,
        f.period.end,
        f.unit.label,
        f.provenance.source_id,
    )


def facts_as_of(facts: Iterable[Fact], t: datetime) -> list[Fact]:
    if t.tzinfo is None:
        raise ValueError("t deve avere un fuso orario")
    latest: dict[tuple[object, ...], Fact] = {}
    for f in facts:
        if f.provenance.known_at > t:
            continue
        k = _key(f)
        cur = latest.get(k)
        if cur is None or f.provenance.known_at > cur.provenance.known_at:
            latest[k] = f
    return sorted(latest.values(), key=lambda f: (f.subject, f.metric, f.period.end))
