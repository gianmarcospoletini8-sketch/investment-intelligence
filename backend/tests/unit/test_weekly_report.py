"""Report settimanale (ADR 0037): settimana, rendimenti, schede cambiate, messaggio,
pacchetto per Claude e validazione. Nessuna chiamata a Claude."""

from __future__ import annotations

from datetime import date, datetime, time
from typing import Any
from zoneinfo import ZoneInfo

from iip.ai import decision_ai as dai
from iip.ai.llm import SONNET, Reply, Usage
from iip.ai.weekly_report import ReportSettimanale, build_report_pack, report_request
from iip.engines.report.weekly import (
    ai_wait_over,
    buy_zone,
    card_changes,
    curve_change,
    fingerprint,
    format_message,
    may_send,
    period_return,
    top_moves,
    week_end_for,
    week_start,
)

ROME = ZoneInfo("Europe/Rome")


def _at(d: date, h: int, m: int = 0) -> datetime:
    return datetime.combine(d, time(h, m), tzinfo=ROME)


def test_week_end_never_anticipates_friday_close() -> None:
    fri = date(2026, 12, 11)
    assert week_end_for(_at(fri, 21, 59)) == date(2026, 12, 4)
    assert week_end_for(_at(fri, 23, 0)) == fri
    assert week_end_for(_at(date(2026, 12, 12), 9)) == fri  # sabato
    assert week_end_for(_at(date(2026, 12, 16), 9)) == fri  # mercoledi'
    assert week_start(fri) == date(2026, 12, 4)


def test_send_window() -> None:
    fri = date(2026, 12, 11)
    assert not may_send(_at(fri, 23, 30), fri)
    assert not may_send(_at(date(2026, 12, 12), 7, 59), fri)
    assert may_send(_at(date(2026, 12, 12), 8), fri)
    assert not ai_wait_over(_at(date(2026, 12, 12), 11), fri)
    assert ai_wait_over(_at(date(2026, 12, 13), 1), fri)


def test_period_return_uses_last_close_and_refuses_stale() -> None:
    lv = [(date(2026, 12, 3), 100.0), (date(2026, 12, 4), 102.0), (date(2026, 12, 11), 107.1)]
    r = period_return(lv, date(2026, 12, 4), date(2026, 12, 11))
    assert r is not None and abs(r["rendimento"] - 0.05) < 1e-12 and r["dal"] == "2026-12-04"
    # nessuna chiusura nella settimana: niente numero
    assert period_return(lv[:2], date(2026, 12, 4), date(2026, 12, 11)) is None
    # ultima chiusura troppo vecchia
    old = [(date(2026, 11, 1), 1.0), (date(2026, 11, 20), 2.0)]
    assert period_return(old, date(2026, 11, 2), date(2026, 12, 11)) is None


def test_top_moves_split_up_and_down() -> None:
    moves = {k: {"rendimento": v} for k, v in {"A": 0.05, "B": -0.02, "C": 0.01, "D": 0.0}.items()}
    up, down = top_moves(moves, 2)
    assert [m["titolo"] for m in up] == ["A", "C"] and [m["titolo"] for m in down] == ["B"]


def _c(**kw: Any) -> dict[str, Any]:
    base = {
        "as_of": "2026-12-04",
        "judgment": "Da seguire",
        "zone": "sconto_modesto",
        "zone_label": "Sconto modesto",
        "base": 100.0,
        "price": 90.0,
        "entry": 70.0,
        "currency": "USD",
    }
    return base | kw


def test_card_changes_and_buy_zone() -> None:
    before = {"A": _c(), "B": _c(), "C": _c()}
    after = {
        "A": _c(as_of="2026-12-11", zone="zona_ingresso", zone_label="Zona di ingresso"),
        "B": _c(as_of="2026-12-11", base=103.0),  # sotto il 5%: niente
        "C": _c(),  # nessuna scheda nuova
        "N": _c(as_of="2026-12-11"),
    }
    ch = card_changes(before, after)
    assert [c["titolo"] for c in ch] == ["A", "N"]
    assert ch[0]["zona_cambiata"] and not ch[0]["giudizio_cambiato"] and ch[1]["nuova"]
    after["B"] = _c(as_of="2026-12-11", base=110.0)
    assert any(c["titolo"] == "B" for c in card_changes(before, after))
    assert [z["titolo"] for z in buy_zone(after)] == ["A"]
    after["A"]["judgment"] = "Non valutabile"
    assert buy_zone(after) == []


def test_curve_change() -> None:
    curve = [
        {"day": "2026-12-03", "nav": 10000, "benchmark": 10000},
        {"day": "2026-12-04", "nav": 10000, "benchmark": 10000},
        {"day": "2026-12-11", "nav": 10200, "benchmark": 10100},
    ]
    out = curve_change(curve, date(2026, 12, 4))
    assert abs(out["portafoglio"] - 0.02) < 1e-12 and abs(out["benchmark"] - 0.01) < 1e-12  # type: ignore[operator]
    assert curve_change(curve[:2], date(2026, 12, 4))["portafoglio"] is None


def facts() -> dict[str, Any]:
    return {
        "dal": "2026-12-05",
        "al": "2026-12-11",
        "migliori": [{"titolo": "AAPL", "rendimento": 0.032}],
        "peggiori": [{"titolo": "XOM", "rendimento": -0.041}],
        "riferimenti": {"SPY": {"rendimento": 0.011}},
        "schede_cambiate": [
            {
                "titolo": "AAPL",
                "nuova": False,
                "prima_zona": "Prezzo pieno",
                "zona": "Sconto modesto",
                "prima_giudizio": "Cara",
                "giudizio": "Da seguire",
                "zona_cambiata": True,
                "giudizio_cambiato": True,
                "variazione_base": 0.06,
            }
        ],
        "in_zona_acquisto": [
            {
                "titolo": "MSFT",
                "zona": "Zona di ingresso",
                "giudizio": "Qualita' a prezzo interessante",
                "prezzo": 380.5,
                "ingresso": 390.0,
                "valuta": "USD",
            }
        ],
        "avvisi": {"totale": 2, "per_tipo": {"zona_ingresso": 2}, "testi": ["MSFT in zona"]},
        "simulato": {
            "valore_eur": 10250.0,
            "totale": 0.025,
            "benchmark_totale": 0.018,
            "settimana": {"portafoglio": 0.004, "benchmark": -0.002},
        },
        "da_rivedere": [{"id": 4, "titolo": "AAPL", "mesi": 3}],
        "spesa_ai": {"spesa": 3.2, "limite": 16.0},
    }


def test_message_with_and_without_ai() -> None:
    f = facts()
    plain = format_message(f, None, "chiave di Claude non configurata")
    assert "Report settimanale 05/12-11/12" in plain
    assert "AAPL +3,2%" in plain and "XOM -4,1%" in plain and "SPY: +1,1%" in plain
    assert "zona Prezzo pieno -> Sconto modesto" in plain and "valore Base +6,0%" in plain
    assert "MSFT (zona di ingresso)" in plain and "AAPL (3 mesi)" in plain
    assert "settimana +0,4% contro benchmark -0,2%" in plain
    assert "Commento AI non disponibile: chiave" in plain
    ai = {
        "sintesi": [{"testo": "Settimana positiva per AAPL.", "evidenze": [], "natura": "calcolo"}],
        "da_guardare": [{"testo": "La revisione di AAPL.", "evidenze": [], "natura": "calcolo"}],
        "conclusione": {"testo": "Niente da fare d'urgenza.", "evidenze": [], "natura": "calcolo"},
    }
    with_ai = format_message(f, ai)
    assert with_ai.index("Commento di Claude") < with_ai.index("I numeri della settimana")
    assert "- La revisione di AAPL." in with_ai and len(with_ai) < 4000
    quiet = format_message({"dal": "2026-12-05", "al": "2026-12-11"}, None)
    assert "Settimana tranquilla" in quiet


def test_fingerprint_ignores_creation_time_and_spend() -> None:
    a = facts() | {"creato": "x"}
    b = facts() | {"creato": "y", "spesa_ai": {"spesa": 9.0, "limite": 16.0}}
    assert fingerprint(a) == fingerprint(b)
    assert fingerprint(a) != fingerprint(facts() | {"migliori": []})


def test_pack_and_validation() -> None:
    pack = build_report_pack(facts())
    by = {e.id: e.text for e in pack.evidence}
    assert by["mov.AAPL"] == "+3,2%" and by["mov.XOM"] == "-4,1%"
    assert by["simulato.settimana"] == "+0,4%" and by["benchmark.settimana"] == "-0,2%"
    assert "prezzo di ingresso 390,00 USD" in by["zona.MSFT"]
    assert by["spesa_ai"] == "3,20 USD su 16,00 USD"
    req = report_request(SONNET, "medium", pack, None)
    assert req.schema is ReportSettimanale and "Fatti della settimana" in req.messages[0]["content"]
    out = {
        "sintesi": [
            {"testo": "AAPL e' salita del 3,2%.", "evidenze": ["mov.AAPL"], "natura": "calcolo"},
            {"testo": "XOM e' scesa del 7%.", "evidenze": ["mov.XOM"], "natura": "calcolo"},
        ],
        "da_guardare": [],
        "conclusione": {"testo": "Settimana breve.", "evidenze": [], "natura": "interpretazione"},
    }
    reply = Reply(output=out, stop_reason="end_turn", model=SONNET, usage=Usage(output_tokens=100))
    res = dai.evaluate_reply(req, pack, reply, batch=True)
    assert res.status == "partial"  # il 7% non c'e': la frase viene tolta
    assert res.output is not None and len(res.output["sintesi"]) == 1


def test_previous_summary_is_context_only() -> None:
    pack = build_report_pack(facts())
    prev = {"sintesi": [{"testo": "Settimana calma.", "evidenze": [], "natura": "calcolo"}]}
    msg = report_request(SONNET, "medium", pack, prev).messages[0]["content"]
    assert "Settimana calma." in msg and "non vanno citati" in msg
