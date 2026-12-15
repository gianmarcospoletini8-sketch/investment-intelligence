"""Movimenti anomali, stima dei prossimi risultati e calendario Finnhub (ADR 0052)."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

import numpy as np
import pytest

from iip.dal.adapters.finnhub import parse_earnings
from iip.engines.news.moves import estimate_next_earnings, moves

NOW = datetime(2026, 12, 14, 22, 0, tzinfo=UTC)


def test_estimate_next_earnings() -> None:
    past = [date(2026, 1, 29), date(2026, 4, 30), date(2026, 7, 30), date(2026, 10, 29)]
    assert estimate_next_earnings(past, date(2026, 12, 15)) == date(2027, 1, 28)
    assert estimate_next_earnings(past[:2], date(2026, 12, 15)) is None  # troppo poche
    irregular = [date(2025, 1, 1), date(2025, 2, 1), date(2025, 9, 1), date(2025, 12, 1)]
    assert estimate_next_earnings(irregular, date(2026, 1, 15)) is None
    # gia' passata da tempo senza comunicato: nessuna stima
    assert estimate_next_earnings(past, date(2027, 3, 1)) is None


def test_moves_flags_only_the_jump() -> None:
    rng = np.random.default_rng(1)
    days = [date(2025, 1, 1) + timedelta(days=i) for i in range(400)]
    m = rng.normal(0, 0.01, len(days))
    s = 1.2 * m + rng.normal(0, 0.005, len(days))
    s[-1] += 0.05
    stock = list(zip(days, s.tolist(), strict=True))
    market = list(zip(days, m.tolist(), strict=True))
    out = moves(stock, market, days[-5:])
    assert [mv.session for mv in out] == days[-5:]
    assert out[-1].alert and out[-1].abnormal == pytest.approx(0.05, abs=0.006)
    assert out[-1].beta == pytest.approx(1.2, abs=0.1)
    assert not any(mv.alert for mv in out[:-1])


def test_parse_earnings_keeps_watchlist_only() -> None:
    payload = {
        "earningsCalendar": [
            {"date": "2027-01-28", "hour": "amc", "quarter": 1, "year": 2027, "symbol": "AAPL",
             "epsEstimate": 2.5},
            {"date": "2027-01-20", "hour": "", "symbol": "ZZZZ"},
            {"date": "non-una-data", "symbol": "MSFT"},
        ]
    }  # fmt: skip
    rows, bad = parse_earnings(payload, {"AAPL": "AAPL", "MSFT": "MSFT"}, NOW)
    assert [(r.instrument, r.report_date, r.hour, r.eps_estimate) for r in rows] == [
        ("AAPL", date(2027, 1, 28), "amc", 2.5)
    ]
    assert rows[0].fiscal_quarter == 1 and len(bad) == 1
