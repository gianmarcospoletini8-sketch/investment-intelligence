"""Campanelli d'allarme nei depositi SEC (ADR 0067)."""

from __future__ import annotations

from datetime import UTC, date, datetime

from iip.dal.adapters import sec_filings
from iip.engines.alerts.rules import AlertKind, red_flag_alert
from iip.engines.news import red_flags as rf
from iip.engines.news.topics import official_topics

NOW = datetime(2026, 12, 12, 22, 0, tzinfo=UTC)


def test_late_filing_parsed_as_official() -> None:
    block = {
        "accessionNumber": ["1", "2"],
        "filingDate": ["2026-03-02", "2026-03-20"],
        "acceptanceDateTime": ["2026-03-02T17:00:00.000Z", ""],
        "form": ["NT 10-K", "10-K"],
        "items": ["", ""],
    }
    res = sec_filings.parse_filings_block(block, 1, "XYZ", NOW)
    assert len(res.items) == 1  # il 10-K stesso non e' una notizia
    n = res.items[0]
    assert n.headline == "Avviso di ritardo (NT 10-K): bilancio annuale in ritardo"
    assert n.categories == ["NT 10-K"]
    assert official_topics(n.categories) == ["contabilita"]


def f(day: date, *cats: str) -> rf.Filing:
    return rf.Filing(day=day, categories=cats, url=f"u{day}", ref=f"r{day}")


def test_codes() -> None:
    assert rf.codes_of(("8-K:4.02", "8-K:9.01")) == ["4.02"]
    assert rf.codes_of(("NT 10-Q",)) == ["NT 10-Q"]
    assert rf.codes_of(("8-K/A:4.01",)) == ["4.01"]
    assert rf.codes_of(("6-K", "8-K:2.02", "Finnhub:company")) == []


def test_flags_dedup_and_order() -> None:
    found = rf.flags(
        [
            f(date(2024, 1, 10), "8-K:4.01"),
            f(date(2024, 1, 25), "8-K/A:4.01"),  # rettifica dello stesso cambio: una volta
            f(date(2025, 6, 1), "8-K:4.01"),  # nuovo cambio di revisore
            f(date(2025, 3, 3), "NT 10-K"),
            f(date(2025, 4, 1), "8-K:2.02"),
        ]
    )
    assert [(x.day, x.code) for x in found] == [
        (date(2025, 6, 1), "4.01"),
        (date(2025, 3, 3), "NT 10-K"),
        (date(2024, 1, 10), "4.01"),
    ]
    assert found[1].severity is rf.Severity.GRAVE and found[1].url == "u2025-03-03"


def test_level() -> None:
    today = date(2026, 12, 1)
    assert rf.level([], today) == "verde"
    grave_old = rf.flags([f(date(2019, 1, 1), "8-K:4.02")])
    assert rf.level(grave_old, today) == "giallo"
    warn_recent = rf.flags([f(date(2026, 1, 1), "8-K:2.06")])
    assert rf.level(warn_recent, today) == "giallo"
    warn_old = rf.flags([f(date(2018, 1, 1), "8-K:2.06")])
    assert rf.level(warn_old, today) == "verde"
    grave_recent = rf.flags([f(date(2025, 1, 1), "8-K:3.01")])
    assert rf.level(grave_recent, today) == "rosso"


def test_alert() -> None:
    a = red_flag_alert("XYZ", date(2026, 3, 2), "NT 10-K", "grave", "bilancio in ritardo")
    assert a.kind is AlertKind.RED_FLAG and a.ref == "campanello:XYZ:NT 10-K:2026-03-02"
    assert "02/03/2026" in a.text
