"""Confronto ragionato (ADR 0084): tabella pura e controllo del testo AI."""

from __future__ import annotations

from iip.ai import compare_ai
from iip.ai.card_pack import build_card_pack
from iip.engines import compare
from tests.unit.test_decision_ai import sample_card


def _items(card: dict) -> dict:  # type: ignore[type-arg]
    pack = build_card_pack(card, 3)
    return {e.id: {"label": e.label, "text": e.text, "value": e.value} for e in pack.evidence}


def test_better_and_tie() -> None:
    assert compare._better("fatto.roic", 0.25, 0.10) == "a"
    assert compare._better("fatto.pe", 30.0, 15.0) == "b"
    assert compare._better("fatto.pe", 15.0, 15.2) == "pari"
    assert compare._better("fatto.beta", 1.0, 2.0) is None
    assert compare._better("fatto.roic", None, 0.1) is None


def test_table_and_facts() -> None:
    a = sample_card(id="AAA")
    b = sample_card(id="BBB", roic=0.10, facts={"roic": 0.10, "wacc": 0.09, "pe": 30.0})
    out = compare.table(_items(a), _items(b))
    rows = {r["id"]: r for r in out["righe"]}
    assert rows["fatto.roic"]["meglio"] == "a" and rows["fatto.pe"]["meglio"] == "a"
    assert (
        rows["fatto.volatilita_1a"]["b"] is None and rows["fatto.volatilita_1a"]["meglio"] is None
    )
    assert rows["giudizio"]["meglio"] is None and out["vantaggi"]["a"] >= 2
    facts = compare_ai.facts_for("AAA", "BBB", out)
    pe_a = rows["fatto.pe"]["a"]
    good = {
        "sintesi": f"AAA ha un P/E di {pe_a}.",
        "punti": [{"tema": "prezzo", "a_favore": "A", "perche": f"P/E {pe_a}."}],
        "da_controllare": "La volatilita' di BBB manca.",
    }
    parsed, wrong = compare_ai.parse(good, facts)
    assert wrong == [] and parsed["punti"][0]["a_favore"] == "A"
    bad = good | {"sintesi": "AAA vale il 37,5% in piu'."}
    assert compare_ai.parse(bad, facts)[1] == ["37,5"]
