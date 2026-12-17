"""Revisione della quarantena (ADR 0086): gruppi e prezzi ripristinabili."""

from __future__ import annotations

from datetime import UTC, datetime

from iip.engines import quarantine as q

T = datetime(2026, 12, 17, tzinfo=UTC)
BAR = {"instrument": "A", "trade_date": "2026-12-01", "close": "10", "currency": "USD",
       "provenance": {}}  # fmt: skip


def test_kind_and_restorable() -> None:
    assert q.kind_of("chiusure discordanti: yfinance=10.5, tiingo=11 (scarto 4.76%)") == (
        "chiusure discordanti: yfinance=#, tiingo=# (scarto #)"
    )
    assert q.restorable(BAR) is BAR
    assert q.restorable({"primary": BAR, "secondary": BAR}) is BAR
    assert q.restorable({"value": 3}) is None


def test_groups() -> None:
    rows = [
        {"id": i, "source_id": "yfinance", "entity": f"A@{i}", "reason": f"salto del {i}0%",
         "payload": BAR, "detected_at": T}
        for i in range(1, 4)
    ] + [{"id": 9, "source_id": "fred", "entity": "X", "reason": "valore mancante",
          "payload": {"v": None}, "detected_at": T}]  # fmt: skip
    gs = q.groups(rows)
    assert [g["righe"] for g in gs] == [3, 1]
    assert gs[0]["motivo"] == "salto del #" and gs[0]["ripristinabili"] == 3
    assert gs[0]["entita"] == 3 and len(gs[0]["esempi"]) == 3 and gs[1]["ripristinabili"] == 0
    assert gs[0]["chiave"] == q.group_key("yfinance", "salto del 70%")
