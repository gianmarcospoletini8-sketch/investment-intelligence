"""Concorrenti automatici (ADR 0073)."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from iip.dal.adapters import sec_profile
from iip.dal.contracts import ProviderError
from iip.engines import peers as pe

NOW = datetime(2026, 12, 12, tzinfo=UTC)


def test_parse_profile() -> None:
    p = sec_profile.parse_profile(
        {"name": "Apple Inc.", "sic": "3571", "sicDescription": "Electronic Computers"},
        "CIK0000320193",
        NOW,
    )
    assert (p.sic, p.name, p.sic_description) == ("3571", "Apple Inc.", "Electronic Computers")
    assert sec_profile.parse_profile({}, "S", NOW).sic == ""
    with pytest.raises(ProviderError):
        sec_profile.parse_profile({"sic": "abc"}, "S", NOW)


def test_rank() -> None:
    me = pe.Candidate("ME", "Me", "7372", 100.0, 0.7)
    pool = [
        me,
        pe.Candidate("SAME_BIG", "", "7372", 1500.0, 0.7),
        pe.Candidate("SAME_CLOSE", "", "7372", 120.0, 0.6),
        pe.Candidate("THREE", "", "7371", 100.0, 0.7),
        pe.Candidate("TWO", "", "7389", 100.0, 0.7),
        pe.Candidate("FAR", "", "2834", 100.0, 0.7),
        pe.Candidate("HUGE", "", "7372", 5000.0, 0.7),  # oltre 20 volte: escluso
        pe.Candidate("NOREV", "", "7372", None, None),
    ]
    got = pe.rank(me, pool)
    assert [p.id for p in got] == ["SAME_CLOSE", "SAME_BIG", "NOREV", "THREE", "TWO"]
    assert got[0].level == 4 and got[0].size_ratio == pytest.approx(1.2)
    assert "stesso settore SIC" in got[0].reason and "non noti" in got[2].reason
    assert pe.common_digits("7372", "") == 0
    assert len(pe.rank(me, pool, max_peers=2)) == 2
