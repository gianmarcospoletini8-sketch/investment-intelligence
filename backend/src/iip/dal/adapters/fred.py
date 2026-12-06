"""FRED / ALFRED (Federal Reserve Bank of St. Louis): serie macro USA con versioni storiche.

Formato: https://fred.stlouisfed.org/docs/api/fred/series_observations.html
Con realtime_start/realtime_end sull'intero arco si ottengono tutte le versioni (vintage):
ogni osservazione ha un ``realtime_start``, la data da cui quel valore era pubblicato,
che diventa il ``known_at``. Le osservazioni mancanti sono indicate con '.'.
"""

from __future__ import annotations

import logging
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

from iip.core.periods import NEW_YORK, next_day_start, period_from_start
from iip.core.provenance import License, Nature, Provenance, SourceTier
from iip.core.units import Unit, parse_fred_unit
from iip.dal.adapters.common import Clock, utcnow
from iip.dal.contracts import Domain, ProviderError, ProviderInfo
from iip.dal.http import SourceClient
from iip.dal.models import Fact, FetchResult, Quarantined

log = logging.getLogger(__name__)

INFO = ProviderInfo(
    source_id="fred",
    name="FRED / ALFRED, Federal Reserve Bank of St. Louis",
    tier=SourceTier.OFFICIAL,
    # Le condizioni d'uso FRED variano per serie (alcune hanno copyright di terzi):
    # prudenzialmente uso interno finche' non si verifica serie per serie.
    license=License.INTERNAL,
    domains=frozenset({Domain.MACRO_US}),
    max_requests_per_second=2.0,
    homepage="https://fred.stlouisfed.org/docs/api/fred/",
    notes="Chiave API gratuita. Alcune serie hanno restrizioni di copyright.",
)

API = "https://api.stlouisfed.org/fred"
ALL_TIME = {"realtime_start": "1776-07-04", "realtime_end": "9999-12-31"}


def parse_observations(
    series_id: str,
    meta: dict[str, Any],
    obs_payload: dict[str, Any],
    clock: Clock = utcnow,
    *,
    vintages: bool = True,
) -> FetchResult:
    """Con ``vintages=False`` (solo valori attuali) il ``realtime_start`` e' la data di oggi:
    per le serie giornaliere, che non vengono riviste (es. rendimenti dei Treasury), si usa
    invece l'inizio del giorno dopo l'osservazione, segnato come stima."""
    retrieved_at = clock()
    unit: Unit = parse_fred_unit(meta["units"])
    frequency = meta["frequency_short"]
    result = FetchResult()
    for ob in obs_payload.get("observations", []):
        if ob.get("value") == ".":
            result.missing += 1
            continue
        try:
            start = date.fromisoformat(ob["date"])
            estimated = not vintages and frequency == "D"
            published = start if estimated else date.fromisoformat(ob["realtime_start"])
            known_at = next_day_start(published, NEW_YORK)
            if known_at > retrieved_at:
                raise ValueError("realtime_start nel futuro")
            result.facts.append(
                Fact(
                    subject=f"FRED:{series_id}",
                    metric=series_id,
                    value=Decimal(ob["value"]),
                    unit=unit,
                    period=period_from_start(start, frequency),
                    provenance=Provenance(
                        source_id=INFO.source_id,
                        source_ref=(
                            f"{series_id} vintage {ob['realtime_start']}"
                            if vintages
                            else f"{series_id} valore attuale (senza versioni)"
                        ),
                        nature=Nature.OFFICIAL,
                        known_at=known_at,
                        known_at_is_estimated=estimated,
                        retrieved_at=retrieved_at,
                    ),
                )
            )
        except (KeyError, ValueError, InvalidOperation) as exc:
            result.quarantined.append(
                Quarantined(
                    source_id=INFO.source_id,
                    entity=f"FRED:{series_id}",
                    reason=f"osservazione non valida: {exc}",
                    payload=ob,
                    detected_at=retrieved_at,
                )
            )
    return result


class FredAdapter:
    def __init__(self, api_key: str, client: SourceClient | None = None, clock: Clock = utcnow):
        if not api_key:
            raise ValueError("chiave API FRED mancante")
        self._key = api_key
        self._client = client or SourceClient(INFO.source_id, INFO.max_requests_per_second)
        self._clock = clock

    @property
    def info(self) -> ProviderInfo:
        return INFO

    def _get(self, path: str, **params: str) -> dict[str, Any]:
        resp = self._client.get(
            f"{API}/{path}", params={**params, "api_key": self._key, "file_type": "json"}
        )
        try:
            data: dict[str, Any] = resp.json()
        except ValueError as exc:
            raise ProviderError(f"fred: risposta non JSON ({exc})") from exc
        return data

    def series(self, series_id: str, *, vintages: bool = True) -> FetchResult:
        meta_payload = self._get("series", series_id=series_id)
        seriess = meta_payload.get("seriess") or []
        if not seriess:
            raise ProviderError(f"fred: serie {series_id} non trovata")
        if vintages:
            try:
                obs = self._get("series/observations", series_id=series_id, **ALL_TIME)
                return parse_observations(series_id, seriess[0], obs, self._clock)
            except ProviderError as exc:
                # ALFRED rifiuta le richieste con troppe versioni (tipico delle serie
                # giornaliere come DGS10): si ripiega sui soli valori attuali.
                if "HTTP 400" not in str(exc):
                    raise
                log.info("fred: %s senza versioni storiche (%s)", series_id, "HTTP 400")
        obs = self._get("series/observations", series_id=series_id)
        return parse_observations(series_id, seriess[0], obs, self._clock, vintages=False)
