"""Grafici di 1 giorno, 1 settimana e "Max": scarico su richiesta con memoria breve (ADR 0136)."""

from __future__ import annotations

import threading
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any, Protocol

from iip.core.watchlist import Watchlist
from iip.dal.adapters.yahoo_intraday import IntradayRange, IntradaySeries

# Riaprire la pagina entro questo tempo non interroga di nuovo la fonte.
CACHE_FOR = timedelta(minutes=5)
CACHE_MAX = 200


class IntradayProvider(Protocol):
    def bars(self, symbol: str, span: IntradayRange) -> IntradaySeries: ...


class IntradayService:
    def __init__(self, provider: IntradayProvider, now: Callable[[], datetime]):
        self._provider = provider
        self._now = now
        self._cache: dict[tuple[str, IntradayRange], tuple[datetime, IntradaySeries]] = {}
        self._lock = threading.Lock()

    def chart(self, wl: Watchlist, instrument: str, span: IntradayRange) -> dict[str, Any]:
        item = wl.instrument(instrument)
        if item is None:
            raise KeyError(instrument)
        # Tiingo e Yahoo scrivono i titoli USA allo stesso modo (BRK-B): i titoli
        # dell'universo storico hanno solo il simbolo Tiingo.
        symbol = item.sources.get("yfinance") or item.sources.get("tiingo", "").upper()
        if not symbol:
            raise ValueError(f"{instrument} non ha un simbolo Yahoo: servono i prezzi giornalieri")
        key = (symbol, span)
        with self._lock:
            hit = self._cache.get(key)
        if hit is None or self._now() - hit[0] >= CACHE_FOR:
            hit = (self._now(), self._provider.bars(symbol, span))
            with self._lock:
                if len(self._cache) >= CACHE_MAX:
                    self._cache.clear()
                self._cache[key] = hit
        return {"instrument": instrument, "range": span.value} | hit[1].model_dump(mode="json")
