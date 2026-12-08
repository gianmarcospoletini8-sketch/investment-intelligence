"""EODHD: prezzi di fine giornata delle borse europee (piano gratuito, solo uso personale).

Endpoint: https://eodhd.com/api/eod/{SIMBOLO}.{BORSA}?api_token=...&fmt=json&from=&to=
(es. SAP.XETRA, ASML.AS, TTE.PA; Borsa Italiana non e' coperta). Ogni riga ha date,
open, high, low, close, adjusted_close, volume. 'close' e' il prezzo come scambiato,
NON rettificato: lo salviamo come prezzo grezzo. 'adjusted_close' (split e dividendi)
non si usa. Il volume e' rettificato per gli split (dichiarato dalla fonte).

Limiti del piano gratuito: 20 richieste al giorno e solo l'ultimo anno di storico. Si usa
come seconda fonte per confermare i prezzi di Yahoo: le richieste partono al massimo da un
anno prima, e lo storico confermato cresce un giorno alla volta.
"""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any

from iip.core.periods import NEW_YORK, next_day_start
from iip.core.provenance import License, Nature, Provenance, SourceTier
from iip.dal.adapters.common import Clock, utcnow
from iip.dal.contracts import Domain, ProviderError, ProviderInfo
from iip.dal.http import SourceClient
from iip.dal.models import FetchResult, PriceAdjustment, PriceBar, Quarantined

INFO = ProviderInfo(
    source_id="eodhd",
    name="EODHD End-of-Day",
    tier=SourceTier.THIRD_PARTY,
    license=License.PERSONAL,
    domains=frozenset({Domain.PRICES_EU}),
    max_requests_per_second=1.0,
    homepage="https://eodhd.com",
    notes="Piano gratuito: 20 richieste al giorno, ultimo anno di storico; non redistribuibile.",
)

URL = "https://eodhd.com/api/eod/{symbol}"
# Storico disponibile con il piano gratuito.
FREE_HISTORY_DAYS = 365


def _dec(row: dict[str, Any], key: str) -> Decimal | None:
    v = row.get(key)
    return None if v is None else Decimal(str(v))


def parse_prices(
    instrument: str, symbol: str, rows: list[dict[str, Any]], currency: str, clock: Clock = utcnow
) -> FetchResult:
    retrieved_at = clock()
    result = FetchResult()
    for row in rows:
        try:
            d = date.fromisoformat(str(row["date"])[:10])
            close = _dec(row, "close")
            if close is None:
                raise ValueError("chiusura mancante")
            result.bars.append(
                PriceBar(
                    instrument=instrument,
                    trade_date=d,
                    open=_dec(row, "open"),
                    high=_dec(row, "high"),
                    low=_dec(row, "low"),
                    close=close,
                    volume=_dec(row, "volume"),
                    currency=currency,
                    adjustment=PriceAdjustment.RAW,
                    provenance=Provenance(
                        source_id=INFO.source_id,
                        source_ref=f"{symbol} {d.isoformat()}",
                        nature=Nature.OBSERVED,
                        known_at=next_day_start(d, NEW_YORK),
                        retrieved_at=retrieved_at,
                    ),
                )
            )
        except (KeyError, ValueError, InvalidOperation) as exc:
            result.quarantined.append(
                Quarantined(
                    source_id=INFO.source_id,
                    entity=instrument,
                    reason=f"riga non valida: {exc}",
                    payload=row,
                    detected_at=retrieved_at,
                )
            )
    return result


class EodhdAdapter:
    def __init__(self, api_key: str, client: SourceClient | None = None, clock: Clock = utcnow):
        if not api_key:
            raise ValueError("chiave EODHD mancante")
        self._key = api_key
        self._client = client or SourceClient(INFO.source_id, INFO.max_requests_per_second)
        self._clock = clock

    @property
    def info(self) -> ProviderInfo:
        return INFO

    def daily_bars(
        self,
        symbol: str,
        start: date,
        end: date,
        instrument: str | None = None,
        currency: str = "EUR",
    ) -> FetchResult:
        # Piano gratuito: solo l'ultimo anno. Chiedere di piu' non serve.
        start = max(start, end - timedelta(days=FREE_HISTORY_DAYS))
        if start > end:
            return FetchResult()
        resp = self._client.get(
            URL.format(symbol=symbol),
            params={
                "api_token": self._key,
                "fmt": "json",
                "from": start.isoformat(),
                "to": end.isoformat(),
            },
        )
        try:
            rows = resp.json()
        except ValueError as exc:
            raise ProviderError(f"eodhd: risposta non JSON ({exc})") from exc
        if not isinstance(rows, list):
            raise ProviderError(f"eodhd: formato inatteso ({type(rows).__name__})")
        return parse_prices(instrument or symbol, symbol, rows, currency, self._clock)
