"""Stooq: prezzi giornalieri di titoli europei e USA in CSV (fonte non ufficiale).

Da marzo 2026 circa Stooq richiede una chiave gratuita, ottenibile dalla pagina dei dati
storici (stooq.com/q/d/?s=spy.us&get_apikey). URL di download: https://stooq.com/q/d/l/
con i parametri ``s`` (simbolo, es. 'eni.it'), ``i=d`` (giornaliero), ``d1``/``d2`` (date
AAAAMMGG). Colonne: Date, Open, High, Low, Close, Volume.

VERIFICA DEL 6 DICEMBRE 2026 dal computer personale: a un client che non e' un browser
/q/d/l/ risponde con una pagina HTML di controllo anti-robot (JavaScript, proof of work) e la
pagina della chiave non mostra alcuna chiave. Il controllo non va aggirato: la fonte resta
disattivata (``check-sources`` la segnala come non disponibile) finche' Stooq non offre un
accesso per programmi.

Punti ancora aperti, se l'accesso tornera' possibile:
- il nome del parametro della chiave (configurabile, predefinito 'apikey');
- se le chiusure sono rettificate per split e dividendi: finche' non e' verificato le barre
  sono marcate ``PriceAdjustment.UNKNOWN`` e non vengono confrontate con altre fonti.
- la valuta, che non e' nel CSV: va indicata da chi chiama in base alla borsa.
"""

from __future__ import annotations

import csv
import io
from datetime import date
from decimal import Decimal, InvalidOperation

from iip.core.periods import FRANKFURT, next_day_start
from iip.core.provenance import License, Nature, Provenance, SourceTier
from iip.core.units import ISO_4217
from iip.dal.adapters.common import Clock, utcnow
from iip.dal.contracts import Domain, ProviderError, ProviderInfo
from iip.dal.http import SourceClient
from iip.dal.models import FetchResult, PriceAdjustment, PriceBar, Quarantined

INFO = ProviderInfo(
    source_id="stooq",
    name="Stooq (CSV storici)",
    tier=SourceTier.UNOFFICIAL,
    license=License.PERSONAL,
    domains=frozenset({Domain.PRICES_EU, Domain.PRICES_US}),
    # Limite giornaliero per IP non pubblicato: restiamo molto prudenti.
    max_requests_per_second=0.5,
    homepage="https://stooq.com",
    notes="Chiave gratuita richiesta; limite giornaliero non pubblicato; solo uso personale.",
)

URL = "https://stooq.com/q/d/l/"
EXPECTED_HEADER = ["Date", "Open", "High", "Low", "Close"]

# Suffissi Stooq -> valuta di quotazione. Solo i mercati dell'universo di partenza; per
# gli altri la valuta va passata esplicitamente.
SUFFIX_CURRENCY = {"us": "USD", "de": "EUR", "it": "EUR", "fr": "EUR", "nl": "EUR", "es": "EUR"}


def _dec(v: str | None) -> Decimal | None:
    v = (v or "").strip()
    return Decimal(v) if v else None


def parse_csv(
    text: str,
    instrument: str,
    currency: str,
    clock: Clock = utcnow,
    adjustment: PriceAdjustment = PriceAdjustment.UNKNOWN,
) -> FetchResult:
    retrieved_at = clock()
    head = text.lstrip()[:200].lower()
    if head.startswith("<") or "access denied" in head:
        raise ProviderError(
            "stooq: risposta HTML invece di CSV (controllo anti-robot, chiave mancante o limite)"
        )
    if head.startswith("no data") or not head:
        return FetchResult()
    reader = csv.DictReader(io.StringIO(text))
    if (reader.fieldnames or [])[:5] != EXPECTED_HEADER:
        raise ProviderError(f"stooq: intestazione inattesa {reader.fieldnames}")
    result = FetchResult()
    for row in reader:
        try:
            d = date.fromisoformat(row["Date"])
            close = _dec(row["Close"])
            if close is None:
                raise ValueError("chiusura mancante")
            result.bars.append(
                PriceBar(
                    instrument=instrument,
                    trade_date=d,
                    open=_dec(row.get("Open")),
                    high=_dec(row.get("High")),
                    low=_dec(row.get("Low")),
                    close=close,
                    volume=_dec(row.get("Volume")),
                    currency=currency,
                    adjustment=adjustment,
                    provenance=Provenance(
                        source_id=INFO.source_id,
                        source_ref=f"{instrument} {d.isoformat()}",
                        nature=Nature.OBSERVED,
                        # Prudenza: utilizzabile dal giorno dopo nel fuso europeo.
                        known_at=next_day_start(d, FRANKFURT),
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
                    payload=dict(row),
                    detected_at=retrieved_at,
                )
            )
    return result


def currency_for(symbol: str) -> str:
    suffix = symbol.rsplit(".", 1)[-1].lower() if "." in symbol else ""
    if suffix not in SUFFIX_CURRENCY:
        raise ValueError(f"valuta non deducibile per {symbol!r}: indicarla esplicitamente")
    return SUFFIX_CURRENCY[suffix]


class StooqAdapter:
    def __init__(
        self,
        api_key: str,
        key_param: str = "apikey",
        adjustment: PriceAdjustment = PriceAdjustment.UNKNOWN,
        client: SourceClient | None = None,
        clock: Clock = utcnow,
    ):
        if not api_key:
            raise ValueError("chiave Stooq mancante")
        self._key = api_key
        self._key_param = key_param
        self._adjustment = adjustment  # da impostare dopo la verifica (iip check-sources)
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
        currency: str | None = None,
    ) -> FetchResult:
        ccy = currency or currency_for(symbol)
        if ccy not in ISO_4217:
            raise ValueError(f"valuta non riconosciuta: {ccy!r}")
        resp = self._client.get(
            URL,
            params={
                "s": symbol.lower(),
                "i": "d",
                "d1": start.strftime("%Y%m%d"),
                "d2": end.strftime("%Y%m%d"),
                self._key_param: self._key,
            },
        )
        return parse_csv(
            resp.text, instrument or symbol.upper(), ccy, self._clock, self._adjustment
        )
