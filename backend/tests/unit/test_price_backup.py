"""Fonte di riserva automatica per i prezzi (ADR 0088)."""

from __future__ import annotations

from datetime import date

from iip.jobs.price_backup import backup_source, is_stale, with_backup
from iip.jobs.watchlist import WatchedInstrument

ALL = {"yfinance", "tiingo", "eodhd"}


def _w(cur: str, **src: str) -> WatchedInstrument:
    return WatchedInstrument(id="X", currency=cur, sources=src)


def test_backup_source() -> None:
    assert backup_source(_w("USD", yfinance="QQQ"), ALL) == ("tiingo", "QQQ")
    assert backup_source(_w("USD", yfinance="QQQ"), {"yfinance"}) is None
    assert backup_source(_w("USD", yfinance="AAPL", tiingo="AAPL"), ALL) is None
    assert backup_source(_w("EUR", yfinance="SXR8.DE"), ALL) == ("eodhd", "SXR8.XETRA")
    assert backup_source(_w("EUR", yfinance="VWRL.AS"), ALL) == ("eodhd", "VWRL.AS")
    assert backup_source(_w("USD", yfinance="CBU0.L"), ALL) == ("eodhd", "CBU0.LSE")
    assert backup_source(_w("EUR", yfinance="ENI.MI"), ALL) is None  # non nel piano gratuito
    assert backup_source(_w("USD", yfinance="^GSPC"), ALL) is None
    assert backup_source(_w("EUR", yfinance="SAP.DE", eodhd="SAP.XETRA"), ALL) is None
    assert with_backup(_w("USD", yfinance="QQQ"), "tiingo", "QQQ").sources == {"tiingo": "QQQ"}


def test_stale() -> None:
    assert is_stale(None, date(2026, 12, 17))
    assert not is_stale(date(2026, 12, 14), date(2026, 12, 17))
    assert is_stale(date(2026, 12, 13), date(2026, 12, 17))
