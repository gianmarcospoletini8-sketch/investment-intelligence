"""Cosa mi sono perso (ADR 0083): riassunto puro e dati per l'AI."""

from __future__ import annotations

from datetime import UTC, date, datetime

from iip.ai import absence_ai
from iip.engines import absence

SINCE = datetime(2026, 12, 10, 20, 0, tzinfo=UTC)
NOW = datetime(2026, 12, 17, 20, 0, tzinfo=UTC)


def test_change() -> None:
    lv = {date(2026, 12, 9): 100.0, date(2026, 12, 10): 110.0, date(2026, 12, 16): 99.0}
    assert absence.change(lv, date(2026, 12, 10)) == 99.0 / 110.0 - 1
    assert absence.change(lv, date(2026, 12, 12)) == 99.0 / 110.0 - 1
    assert absence.change(lv, date(2026, 12, 16)) is None  # niente dopo la visita
    assert absence.change(lv, date(2026, 12, 1)) is None  # niente prima della visita
    assert absence.change({}, date(2026, 12, 1)) is None


def test_summarize() -> None:
    moves = {"AAA": -0.08, "BBB": 0.01, "CCC": 0.06, "DDD": None}
    before = {"AAA": ("Da seguire", "sconto_modesto"), "BBB": ("Cara", "prezzo_pieno")}
    after = {
        "AAA": ("Interessante con cautela", "zona_ingresso"),
        "BBB": ("Cara", "prezzo_pieno"),
        "CCC": ("Cara", "prezzo_pieno"),
    }
    alerts = [{"tipo": "zona", "titolo": "AAA", "testo": "x"}] * 2 + [{"tipo": "tesi_rotta"}]
    out = absence.summarize(SINCE, NOW, moves, {"BBB"}, before, after, alerts, {"SPY": -0.02})
    assert out["stato"] == "ok" and out["giorni"] == 7
    assert out["posizioni"] == [{"titolo": "BBB", "movimento": 0.01, "giudizio": "Cara"}]
    assert [c["titolo"] for c in out["giudizi_cambiati"]] == ["AAA"]
    assert out["nuove_schede"] == ["CCC"]
    assert [m["titolo"] for m in out["movimenti_maggiori"]] == ["AAA", "CCC"]
    assert out["titoli_oltre_5"] == 2 and out["avvisi_per_tipo"] == {"zona": 2, "tesi_rotta": 1}
    assert not out["niente_di_nuovo"]
    quiet = absence.summarize(SINCE, NOW, {"BBB": 0.01}, set(), {}, {}, [], {})
    assert quiet["niente_di_nuovo"]
    short = absence.summarize(NOW.replace(day=16), NOW, {}, set(), {}, {}, [], {})
    assert short["stato"] == "breve"


def test_facts_and_numbers() -> None:
    out = absence.summarize(
        SINCE, NOW, {"AAA": -0.0812, "BBB": 0.01}, {"BBB"},
        {"AAA": ("Da seguire", None)}, {"AAA": ("Cara", None)}, [], {"SPY": -0.02},
    )  # fmt: skip
    facts = absence_ai.facts_for(out)
    assert facts["mercato"] == {"SPY": "-2,0%"} and facts["posizioni"] == {"BBB": "+1,0%"}
    assert facts["movimenti_maggiori"] == {"AAA": "-8,1%"}
    assert facts["giudizi_cambiati"] == ["AAA: da 'Da seguire' a 'Cara'"]
    assert absence_ai.check_numbers("In 7 giorni AAA ha perso l'8,1%.", facts) == []
    assert absence_ai.check_numbers("AAA ha perso il 9%.", facts) == ["9"]


def test_change_last_session() -> None:
    lv = {date(2026, 12, 15): 100.0, date(2026, 12, 16): 102.0}
    assert absence.change(lv, date(2026, 12, 16)) is None
    assert absence.change(lv, date(2026, 12, 16), last_session=True) == 102.0 / 100.0 - 1
    assert absence.change(lv, date(2026, 12, 15), last_session=True) == 102.0 / 100.0 - 1
    assert absence.change({date(2026, 12, 16): 1.0}, date(2026, 12, 16), True) is None
