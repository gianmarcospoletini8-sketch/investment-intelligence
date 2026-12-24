"""Prezzi scaricati al momento da Yahoo Finance via yfinance (ADR 0136).

Servono solo a disegnare i grafici di 1 giorno, 1 settimana e "Max" (tutta la storia):
si scaricano quando l'utente apre il grafico, **non si salvano** e nessun motore di calcolo
li usa. Fonte non ufficiale, con ritardo che dipende dalla borsa (di solito fino a 15-20 minuti).
"""

from __future__ import annotations

import math
from collections.abc import Callable
from datetime import UTC, datetime, time
from enum import StrEnum
from typing import Any

import pandas as pd
from pydantic import BaseModel

from iip.core.units import ISO_4217
from iip.dal.adapters.common import Clock, utcnow
from iip.dal.adapters.yahoo import INFO
from iip.dal.contracts import ProviderError
from iip.dal.ratelimit import RateLimiter


class IntradayRange(StrEnum):
    DAY = "1g"
    WEEK = "1s"
    MAX = "max"


# intervallo del grafico -> (periodo Yahoo in giorni di borsa, ampiezza di ogni punto)
PARAMS = {
    IntradayRange.DAY: ("1d", "5m"),
    IntradayRange.WEEK: ("5d", "30m"),
    IntradayRange.MAX: ("max", "1d"),
}

# (simbolo, periodo, ampiezza) -> (DataFrame, metadati con 'currency')
IntradayFn = Callable[[str, str, str], tuple[pd.DataFrame, dict[str, Any]]]


class IntradaySeries(BaseModel):
    """``times`` in UTC: inizio di ogni intervallo; ``close`` = ultimo prezzo dell'intervallo.
    Con una barra al giorno l'orario e' convenzionale: le 12:00 UTC della data di borsa."""

    source: str
    currency: str
    interval: str
    exchange_timezone: str
    times: list[datetime]
    close: list[float]
    discarded: int
    retrieved_at: datetime


def _yfinance_intraday(
    symbol: str, period: str, interval: str
) -> tuple[pd.DataFrame, dict[str, Any]]:
    try:
        import yfinance as yf  # noqa: PLC0415 - dipendenza opzionale
    except ImportError as exc:  # pragma: no cover
        raise ProviderError("yfinance non installato: pip install -e '.[unofficial]'") from exc
    t = yf.Ticker(symbol)
    try:
        df = t.history(period=period, interval=interval, auto_adjust=False, prepost=False)
        meta = dict(t.history_metadata or {})
    except Exception as exc:  # la libreria solleva eccezioni di tipo vario
        raise ProviderError(f"yfinance: {exc}") from exc
    return df, meta


def parse_intraday(
    df: pd.DataFrame, meta: dict[str, Any], interval: str, clock: Clock = utcnow
) -> IntradaySeries:
    if df.empty or "Close" not in df.columns:
        raise ProviderError("yfinance: nessun prezzo per questo titolo")
    currency = meta.get("currency")
    if currency not in ISO_4217:  # es. 'GBp': come per i prezzi giornalieri, non si converte
        raise ProviderError(f"yfinance: valuta non gestita {currency!r}")
    index = pd.DatetimeIndex(df.index)
    if index.tz is None:
        raise ProviderError("yfinance: orari senza fuso orario")
    points: dict[datetime, float] = {}
    discarded = 0
    for ts, raw in zip(index, df["Close"], strict=True):
        price = float(raw)
        if not math.isfinite(price) or price <= 0:
            discarded += 1
            continue
        if interval == "1d":  # la data nel fuso della borsa, senza slittamenti di mezzanotte
            when = datetime.combine(ts.date(), time(12), tzinfo=UTC)
        else:
            when = ts.to_pydatetime().astimezone(UTC)
        points[when] = price
    if not points:
        raise ProviderError("yfinance: nessun prezzo valido")
    times = sorted(points)
    return IntradaySeries(
        source=INFO.source_id,
        currency=str(currency),
        interval=interval,
        exchange_timezone=str(meta.get("exchangeTimezoneName") or index.tz),
        times=times,
        close=[points[t] for t in times],
        discarded=discarded,
        retrieved_at=clock(),
    )


class YahooIntradayAdapter:
    def __init__(self, fn: IntradayFn = _yfinance_intraday, clock: Clock = utcnow):
        self._fn = fn
        self._clock = clock
        self._limiter = RateLimiter(INFO.max_requests_per_second)

    def bars(self, symbol: str, span: IntradayRange) -> IntradaySeries:
        period, interval = PARAMS[span]
        self._limiter.acquire()
        df, meta = self._fn(symbol, period, interval)
        return parse_intraday(df, meta, interval, self._clock)
