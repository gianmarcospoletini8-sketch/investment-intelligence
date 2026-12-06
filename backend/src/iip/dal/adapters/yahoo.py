"""Yahoo Finance tramite la libreria yfinance: fonte NON ufficiale, solo verifica incrociata.

API non documentata e senza licenza commerciale: nel registry e' sempre l'ultima fonte e
non deve mai essere l'unica. Con ``auto_adjust=False`` la colonna 'Close' di Yahoo e'
rettificata per gli split ma non per i dividendi (``PriceAdjustment.SPLIT``); dividendi e
split arrivano nelle colonne 'Dividends' e 'Stock Splits'.

La libreria e' una dipendenza opzionale (``pip install -e ".[unofficial]"``).
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any

import pandas as pd

from iip.core.periods import NEW_YORK, next_day_start
from iip.core.provenance import License, Nature, Provenance, SourceTier
from iip.core.units import ISO_4217
from iip.dal.adapters.common import Clock, utcnow
from iip.dal.contracts import Domain, ProviderError, ProviderInfo
from iip.dal.models import (
    CorporateAction,
    CorporateActionKind,
    FetchResult,
    PriceAdjustment,
    PriceBar,
    Quarantined,
)
from iip.dal.ratelimit import RateLimiter

INFO = ProviderInfo(
    source_id="yfinance",
    name="Yahoo Finance via yfinance (non ufficiale)",
    tier=SourceTier.UNOFFICIAL,
    license=License.PERSONAL,
    domains=frozenset({Domain.PRICES_EU, Domain.PRICES_US}),
    max_requests_per_second=0.5,
    homepage="https://github.com/ranaroussi/yfinance",
    notes="API non documentata, puo' cambiare senza preavviso. Solo verifica incrociata.",
)

# (simbolo, inizio, fine esclusiva) -> (DataFrame, metadati con 'currency')
HistoryFn = Callable[[str, date, date], tuple[pd.DataFrame, dict[str, Any]]]


def _yfinance_history(
    symbol: str, start: date, end_exclusive: date
) -> tuple[pd.DataFrame, dict[str, Any]]:
    try:
        import yfinance as yf  # noqa: PLC0415 - dipendenza opzionale
    except ImportError as exc:  # pragma: no cover
        raise ProviderError("yfinance non installato: pip install -e '.[unofficial]'") from exc
    t = yf.Ticker(symbol)
    try:
        df = t.history(start=start, end=end_exclusive, auto_adjust=False, actions=True)
        meta = dict(t.history_metadata or {})
    except Exception as exc:  # la libreria solleva eccezioni di tipo vario
        raise ProviderError(f"yfinance: {exc}") from exc
    return df, meta


def _dec(v: Any) -> Decimal | None:
    if v is None or pd.isna(v):
        return None
    return Decimal(str(v))


def parse_history(
    df: pd.DataFrame,
    meta: dict[str, Any],
    instrument: str,
    clock: Clock = utcnow,
) -> FetchResult:
    retrieved_at = clock()
    currency = meta.get("currency")
    if currency not in ISO_4217:
        # Yahoo indica alcune borse in pence o centesimi (es. 'GBp'): non convertiamo alla
        # cieca, rifiutiamo.
        raise ProviderError(f"yfinance: valuta non gestita {currency!r} per {instrument}")
    missing = {"Open", "High", "Low", "Close", "Volume"} - set(df.columns)
    if missing:
        raise ProviderError(f"yfinance: colonne mancanti {sorted(missing)}")
    result = FetchResult()
    for ts, row in zip(pd.DatetimeIndex(df.index), df.to_dict("records"), strict=True):
        d = ts.date()  # data della seduta nel fuso della borsa
        try:
            prov = Provenance(
                source_id=INFO.source_id,
                source_ref=f"{instrument} {d.isoformat()}",
                nature=Nature.OBSERVED,
                known_at=next_day_start(d, NEW_YORK),
                retrieved_at=retrieved_at,
            )
            close = _dec(row["Close"])
            if close is None:
                raise ValueError("chiusura mancante")
            result.bars.append(
                PriceBar(
                    instrument=instrument,
                    trade_date=d,
                    open=_dec(row["Open"]),
                    high=_dec(row["High"]),
                    low=_dec(row["Low"]),
                    close=close,
                    volume=_dec(row["Volume"]),
                    currency=currency,
                    adjustment=PriceAdjustment.SPLIT,
                    provenance=prov,
                )
            )
            div = _dec(row.get("Dividends"))
            if div:
                result.actions.append(
                    CorporateAction(
                        instrument=instrument,
                        ex_date=d,
                        kind=CorporateActionKind.CASH_DIVIDEND,
                        value=div,
                        currency=currency,
                        provenance=prov,
                    )
                )
            split = _dec(row.get("Stock Splits"))
            if split:
                result.actions.append(
                    CorporateAction(
                        instrument=instrument,
                        ex_date=d,
                        kind=CorporateActionKind.SPLIT,
                        value=split,
                        currency=None,
                        provenance=prov,
                    )
                )
        except (KeyError, ValueError, InvalidOperation) as exc:
            result.quarantined.append(
                Quarantined(
                    source_id=INFO.source_id,
                    entity=instrument,
                    reason=f"riga non valida: {exc}",
                    payload={str(k): str(v) for k, v in row.items()} | {"date": d.isoformat()},
                    detected_at=retrieved_at,
                )
            )
    return result


class YahooAdapter:
    def __init__(self, history_fn: HistoryFn = _yfinance_history, clock: Clock = utcnow):
        self._history = history_fn
        self._clock = clock
        self._limiter = RateLimiter(INFO.max_requests_per_second)

    @property
    def info(self) -> ProviderInfo:
        return INFO

    def daily_bars(
        self, symbol: str, start: date, end: date, instrument: str | None = None
    ) -> FetchResult:
        self._limiter.acquire()
        df, meta = self._history(symbol, start, end + timedelta(days=1))
        return parse_history(df, meta, instrument or symbol.upper(), self._clock)
