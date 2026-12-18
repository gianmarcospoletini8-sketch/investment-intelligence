"""Posizioni corte (ADR 0134)."""

from __future__ import annotations

from datetime import UTC, date, datetime

from iip.dal.adapters import yahoo_short as ys
from iip.engines import short_interest as si

NOW = datetime(2026, 12, 18, 9, tzinfo=UTC)
INFO = {
    "sharesShort": 120_000_000,
    "sharesShortPriorMonth": 100_000_000,
    "dateShortInterest": int(datetime(2026, 11, 28, tzinfo=UTC).timestamp()),
    "shortRatio": 2.1,
    "shortPercentOfFloat": 0.0081,
    "sharesPercentSharesOut": 0.0080,
}


def test_parse_and_new_only() -> None:
    res = ys.parse_short("AAPL", INFO, lambda: NOW)
    assert {f.metric for f in res.facts} == set(ys.METRICS)
    assert all(f.subject == "SHORT:AAPL" and f.period.end == date(2026, 11, 28) for f in res.facts)
    assert ys.new_only(res, {date(2026, 11, 28)}).facts == []


def test_missing_and_bad_dates() -> None:
    assert ys.parse_short("SAP", {}, lambda: NOW).missing == 1
    bad = ys.parse_short("X", {"sharesShort": 5, "dateShortInterest": None}, lambda: NOW)
    assert not bad.facts and bad.quarantined
    weird = ys.parse_short("X", {**INFO, "shortPercentOfFloat": 9.0}, lambda: NOW)
    assert "short:pct_float" not in {f.metric for f in weird.facts}


def test_summary_levels() -> None:
    h = [
        {"data": "2026-11-14", "shares": 100.0, "pct_float": 0.05, "days": 2.0},
        {"data": "2026-11-28", "shares": 125.0, "pct_float": 0.12, "days": 3.0},
    ]
    s = si.summarize(h)
    assert s["livello"] == "alto" and abs(s["variazione"] - 0.25) < 1e-9
    assert si.level(0.02, 1.0) == "basso" and si.level(0.05, 6.0) == "alto"
    assert si.summarize([])["livello"] == "non disponibile"
    assert si.stale(date(2026, 10, 1), date(2026, 12, 18))
