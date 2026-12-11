"""Tiingo: prezzi di fine giornata USA (piano gratuito, solo uso personale).

Endpoint: https://api.tiingo.com/tiingo/daily/{ticker}/prices, autenticazione con
intestazione 'Authorization: Token ...'. Salviamo i prezzi NON rettificati (open, high,
low, close, volume) e ricaviamo dividendi (divCash) e split (splitFactor) come eventi.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from iip.core.periods import NEW_YORK, next_day_start
from iip.core.provenance import License, Nature, Provenance, SourceTier
from iip.dal.adapters.common import Clock, utcnow
from iip.dal.contracts import Domain, ProviderError, ProviderInfo
from iip.dal.http import SourceClient
from iip.dal.models import (
    CorporateAction,
    CorporateActionKind,
    FetchResult,
    PriceAdjustment,
    PriceBar,
    Quarantined,
)

INFO = ProviderInfo(
    source_id="tiingo",
    name="Tiingo End-of-Day",
    tier=SourceTier.THIRD_PARTY,
    license=License.PERSONAL,
    domains=frozenset({Domain.PRICES_US}),
    max_requests_per_second=1.0,
    homepage="https://www.tiingo.com",
    notes="Piano gratuito con limiti orari e giornalieri; dati non redistribuibili.",
)

URL = "https://api.tiingo.com/tiingo/daily/{ticker}/prices"
META_URL = "https://api.tiingo.com/tiingo/daily/{ticker}"


def _dec(row: dict[str, Any], key: str) -> Decimal | None:
    v = row.get(key)
    return None if v is None else Decimal(str(v))


def parse_prices(
    ticker: str, rows: list[dict[str, Any]], currency: str, clock: Clock = utcnow
) -> FetchResult:
    retrieved_at = clock()
    result = FetchResult()
    for row in rows:
        try:
            d = datetime.fromisoformat(row["date"].replace("Z", "+00:00")).date()
            prov = Provenance(
                source_id=INFO.source_id,
                source_ref=f"{ticker} {d.isoformat()}",
                nature=Nature.OBSERVED,
                known_at=next_day_start(d, NEW_YORK),
                retrieved_at=retrieved_at,
            )
            close = _dec(row, "close")
            if close is None:
                raise ValueError("chiusura mancante")
            result.bars.append(
                PriceBar(
                    instrument=ticker,
                    trade_date=d,
                    open=_dec(row, "open"),
                    high=_dec(row, "high"),
                    low=_dec(row, "low"),
                    close=close,
                    volume=_dec(row, "volume"),
                    currency=currency,
                    adjustment=PriceAdjustment.RAW,
                    provenance=prov,
                )
            )
            div = _dec(row, "divCash")
            if div is not None and div != 0:
                result.actions.append(
                    CorporateAction(
                        instrument=ticker,
                        ex_date=d,
                        kind=CorporateActionKind.CASH_DIVIDEND,
                        value=div,
                        currency=currency,
                        provenance=prov,
                    )
                )
            split = _dec(row, "splitFactor")
            if split is not None and split != 1:
                result.actions.append(
                    CorporateAction(
                        instrument=ticker,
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
                    entity=ticker,
                    reason=f"riga non valida: {exc}",
                    payload=row,
                    detected_at=retrieved_at,
                )
            )
    return result


class TiingoAdapter:
    def __init__(self, token: str, client: SourceClient | None = None, clock: Clock = utcnow):
        if not token:
            raise ValueError("token Tiingo mancante")
        self._client = client or SourceClient(
            INFO.source_id,
            INFO.max_requests_per_second,
            headers={"Authorization": f"Token {token}"},
        )
        self._clock = clock

    @property
    def info(self) -> ProviderInfo:
        return INFO

    def daily_bars(
        self, symbol: str, start: date, end: date, instrument: str | None = None
    ) -> FetchResult:
        resp = self._client.get(
            URL.format(ticker=symbol.lower()),
            params={"startDate": start.isoformat(), "endDate": end.isoformat()},
        )
        try:
            rows = resp.json()
        except ValueError as exc:
            raise ProviderError(f"tiingo: risposta non JSON ({exc})") from exc
        if not isinstance(rows, list):
            raise ProviderError(f"tiingo: formato inatteso ({type(rows).__name__})")
        # Il piano gratuito Tiingo copre i titoli USA, quotati in USD.
        return parse_prices(instrument or symbol.upper(), rows, "USD", self._clock)

    def meta(self, symbol: str) -> dict[str, Any] | None:
        """Nome e date di quotazione del ticker (anche di titoli non piu' quotati); None se
        Tiingo non lo conosce. Conta come richiesta sullo stesso simbolo dei prezzi."""
        resp = self._client.get(META_URL.format(ticker=symbol.lower()), not_found_ok=True)
        if resp.status_code == 404:
            return None
        try:
            data = resp.json()
        except ValueError as exc:
            raise ProviderError(f"tiingo: risposta non JSON ({exc})") from exc
        if not isinstance(data, dict) or not data.get("ticker"):
            return None
        return data
