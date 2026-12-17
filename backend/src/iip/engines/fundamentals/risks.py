"""Rischi nuovi tra due 10-K (ADR 0072): confronto dei paragrafi della sezione 1A.

Un paragrafo e' nuovo se nessun paragrafo del 10-K precedente gli somiglia (somiglianza di
Jaccard sulle sequenze di 5 parole sotto 0,5); rimosso nel senso opposto. Python trova i
paragrafi, l'AI riassume solo quelli nuovi.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

MODEL_VERSION = "1.0"
SHINGLE = 5
SAME = 0.5
WORD = re.compile(r"[a-z0-9]+")
Shingles = frozenset[tuple[str, ...]]


def shingles(text: str, k: int = SHINGLE) -> Shingles:
    words = WORD.findall(text.lower())
    if len(words) < k:
        return frozenset({tuple(words)})
    return frozenset(tuple(words[i : i + k]) for i in range(len(words) - k + 1))


def jaccard(a: Shingles, b: Shingles) -> float:
    if not a and not b:
        return 1.0
    return len(a & b) / len(a | b)


@dataclass(frozen=True)
class RiskDiff:
    new: tuple[int, ...]  # posizioni nei paragrafi del 10-K recente
    removed: tuple[int, ...]  # posizioni nei paragrafi del 10-K precedente
    words_now: int
    words_before: int


def _unmatched(src: list[Shingles], other: list[Shingles]) -> tuple[int, ...]:
    return tuple(
        i for i, s in enumerate(src) if not any(s & o and jaccard(s, o) >= SAME for o in other)
    )


def diff(before: list[str], now: list[str]) -> RiskDiff:
    a = [shingles(p) for p in before]
    b = [shingles(p) for p in now]
    return RiskDiff(
        new=_unmatched(b, a),
        removed=_unmatched(a, b),
        words_now=sum(len(p.split()) for p in now),
        words_before=sum(len(p.split()) for p in before),
    )
