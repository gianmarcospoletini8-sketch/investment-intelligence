"""Errori ricorrenti dal diario (ADR 0054)."""

from __future__ import annotations

from datetime import date, timedelta

from iip.engines.paper.behaviour import DecisionFacts, find_patterns

TODAY = date(2026, 12, 1)


def _f(i: int, inst: str, day: date, action: str, **kw: float | None) -> DecisionFacts:
    return DecisionFacts(id=i, instrument=inst, day=day, action=action, **kw)


def _by_key(facts: list[DecisionFacts]) -> dict[str, object]:
    return {p.key: p for p in find_patterns(facts, TODAY)}


def test_chase_needs_repetition() -> None:
    d = date(2025, 1, 10)
    facts = [
        _f(1, "A", d, "compro", prior_excess=0.15, after_excess=-0.04),
        _f(2, "B", d, "compro", prior_excess=0.12, after_excess=-0.02),
        _f(3, "C", d, "compro", prior_excess=0.01),
        _f(4, "D", d, "non_compro", prior_excess=0.30),  # non e' un acquisto
    ]
    p = _by_key(facts)["rincorsa"]
    assert p.found and p.cases == 2 and p.out_of == 3 and p.examples == [1, 2]
    assert "-3.0%" in p.text
    one = _by_key(facts[1:])["rincorsa"]
    assert not one.found  # un caso solo


def test_early_sells() -> None:
    d = date(2025, 1, 10)
    facts = [
        _f(1, "A", d, "vendo", sale_gain=0.20, after_excess=0.08),
        _f(2, "B", d, "vendo", sale_gain=0.05, after_excess=0.06),
        _f(3, "C", d, "vendo", sale_gain=0.30, after_excess=-0.10),
        _f(4, "D", d, "vendo", sale_gain=-0.10, after_excess=0.20),  # in perdita: non conta
        _f(5, "E", d, "vendo", sale_gain=0.10, after_excess=None),  # 6 mesi non trascorsi
    ]
    p = _by_key(facts)["vendi_presto"]
    assert p.found and p.cases == 2 and p.out_of == 3


def test_held_losers_only_open_and_old() -> None:
    old, new = TODAY - timedelta(days=300), TODAY - timedelta(days=30)
    facts = [
        _f(1, "A", old, "compro", since_return=-0.30),
        _f(2, "B", old, "compro", since_return=-0.25),
        _f(3, "C", new, "compro", since_return=-0.40),  # troppo recente
        _f(4, "D", old, "compro", since_return=-0.50),
        _f(5, "D", new, "vendo"),  # venduto: non conta
    ]
    p = _by_key(facts)["tieni_perdenti"]
    assert p.found and p.cases == 2 and p.out_of == 3


def test_overtrading() -> None:
    recent = [
        _f(i, f"T{i % 4}", TODAY - timedelta(days=i), "compro" if i % 2 else "vendo")
        for i in range(1, 13)
    ]
    assert _by_key(recent)["troppe_operazioni"].found
    base = date(2025, 1, 1)
    trips: list[DecisionFacts] = []
    for k in range(3):
        start = base + timedelta(days=120 * k)
        trips += [
            _f(10 + 2 * k, f"X{k}", start, "compro"),
            _f(11 + 2 * k, f"X{k}", start + timedelta(days=30), "vendo"),
        ]
    p = _by_key(trips)["troppe_operazioni"]
    assert p.found and "durata mediana di 30 giorni" in p.text
    calm = _by_key(trips[:4])["troppe_operazioni"]
    assert not calm.found  # solo 2 giri


def test_empty() -> None:
    assert not any(p.found for p in find_patterns([], TODAY))
