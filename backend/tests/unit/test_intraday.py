"""Grafici di 1 giorno e 1 settimana (ADR 0136): lettura, memoria breve ed errori."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import pandas as pd
import pytest

from iip.analysis.intraday import IntradayService
from iip.core.watchlist import Watchlist
from iip.dal.adapters.yahoo_intraday import IntradayRange, YahooIntradayAdapter, parse_intraday
from iip.dal.contracts import ProviderError

NOW = datetime(2026, 12, 23, 15, 0, tzinfo=UTC)
META = {"currency": "USD", "exchangeTimezoneName": "America/New_York"}
WL = Watchlist.model_validate(
    {
        "instruments": [
            {"id": "AAA", "currency": "USD", "sources": {"tiingo": "aaa", "yfinance": "AAA"}},
            {"id": "BRK-B", "currency": "USD", "sources": {"tiingo": "brk-b"}},
            {"id": "EEE", "currency": "EUR", "sources": {"eodhd": "EEE.XETRA"}},
        ]
    }
)


def frame(*prices: float) -> pd.DataFrame:
    idx = pd.date_range("2026-12-23 09:30", periods=len(prices), freq="5min", tz="America/New_York")
    return pd.DataFrame({"Close": list(prices)}, index=idx)


def test_parse_utc_and_discards_missing() -> None:
    s = parse_intraday(frame(10.0, float("nan"), 0.0, 10.5), META, "5m", lambda: NOW)
    assert s.close == [10.0, 10.5] and s.discarded == 2
    assert s.times[0] == datetime(2026, 12, 23, 14, 30, tzinfo=UTC)  # 9:30 di New York
    assert s.retrieved_at == NOW and s.currency == "USD" and s.source == "yfinance"


def test_full_history_keeps_exchange_dates() -> None:
    # Mezzanotte di Berlino e' ancora il giorno prima in UTC: la data di borsa non slitta.
    idx = pd.DatetimeIndex(["1999-07-01", "1999-07-02"], tz="Europe/Berlin")
    s = parse_intraday(
        pd.DataFrame({"Close": [1.0, 2.0]}, index=idx), {"currency": "EUR"}, "1d", lambda: NOW
    )
    assert [t.date().isoformat() for t in s.times] == ["1999-07-01", "1999-07-02"]


@pytest.mark.parametrize(
    ("df", "meta", "match"),
    [
        (pd.DataFrame(), META, "nessun prezzo"),
        (frame(float("nan")), META, "nessun prezzo valido"),
        (frame(1.0), {"currency": "GBp"}, "valuta"),
        (frame(1.0).tz_localize(None), META, "fuso"),
    ],
)
def test_parse_errors(df: pd.DataFrame, meta: dict[str, Any], match: str) -> None:
    with pytest.raises(ProviderError, match=match):
        parse_intraday(df, meta, "5m", lambda: NOW)


def test_service_caches_and_picks_symbol() -> None:
    calls: list[tuple[str, str, str]] = []
    clock = [NOW]

    def fetch(symbol: str, period: str, interval: str) -> tuple[pd.DataFrame, dict[str, Any]]:
        calls.append((symbol, period, interval))
        return frame(10.0, 11.0), META

    adapter = YahooIntradayAdapter(fetch, lambda: clock[0])
    adapter._limiter.acquire = lambda: None  # type: ignore[method-assign]
    svc = IntradayService(adapter, lambda: clock[0])
    out = svc.chart(WL, "AAA", IntradayRange.DAY)
    assert out["range"] == "1g" and out["close"] == [10.0, 11.0]
    svc.chart(WL, "AAA", IntradayRange.DAY)
    assert calls == [("AAA", "1d", "5m")]  # la seconda volta non interroga la fonte
    svc.chart(WL, "AAA", IntradayRange.WEEK)
    clock[0] += timedelta(minutes=5)
    svc.chart(WL, "AAA", IntradayRange.DAY)
    assert calls[1:] == [("AAA", "5d", "30m"), ("AAA", "1d", "5m")]
    svc.chart(WL, "BRK-B", IntradayRange.DAY)
    assert calls[-1][0] == "BRK-B"
    with pytest.raises(ValueError, match="simbolo Yahoo"):
        svc.chart(WL, "EEE", IntradayRange.DAY)
    with pytest.raises(KeyError):
        svc.chart(WL, "ZZZ", IntradayRange.DAY)
