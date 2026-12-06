"""SEC EDGAR: bilanci XBRL delle societa' USA (API companyfacts).

Formato: https://www.sec.gov/search-filings/edgar-application-programming-interfaces
Ogni valore compare in ogni deposito che lo riporta (un 10-K ripete l'anno precedente):
ogni comparsa diventa una versione distinta con il proprio ``known_at`` (data di deposito),
cosi' le riesposizioni sono tracciate e il backtest vede solo cio' che era depositato.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

from iip.core.periods import NEW_YORK, Period, classify_duration, next_day_start
from iip.core.provenance import License, Nature, Provenance, SourceTier
from iip.core.units import parse_xbrl_unit
from iip.dal.adapters.common import Clock, utcnow
from iip.dal.contracts import Domain, ProviderError, ProviderInfo
from iip.dal.http import SourceClient
from iip.dal.models import Fact, FetchResult, Quarantined

INFO = ProviderInfo(
    source_id="sec_edgar",
    name="SEC EDGAR XBRL API",
    tier=SourceTier.OFFICIAL,
    license=License.REDISTRIBUTABLE,
    domains=frozenset({Domain.FUNDAMENTALS_US}),
    # La fair access policy SEC fissa un tetto di richieste al secondo; restiamo ben sotto.
    max_requests_per_second=5.0,
    homepage="https://www.sec.gov/search-filings/edgar-application-programming-interfaces",
    notes="Richiede uno User-Agent con nome e contatto. Dati pubblici.",
)

BASE = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json"


def normalize_cik(entity_id: str) -> int:
    digits = entity_id.upper().removeprefix("CIK")
    if not digits.isdigit():
        raise ValueError(f"CIK non valido: {entity_id!r}")
    return int(digits)


def parse_company_facts(payload: dict[str, Any], clock: Clock = utcnow) -> FetchResult:
    retrieved_at = clock()
    cik = int(payload["cik"])
    subject = f"CIK{cik:010d}"
    result = FetchResult()
    for taxonomy, concepts in payload.get("facts", {}).items():
        for concept, body in concepts.items():
            metric = f"{taxonomy}:{concept}"
            for raw_unit, items in body.get("units", {}).items():
                for item in items:
                    try:
                        unit = parse_xbrl_unit(raw_unit)
                        start = date.fromisoformat(item["start"]) if "start" in item else None
                        end = date.fromisoformat(item["end"])
                        period = Period(type=classify_duration(start, end), start=start, end=end)
                        filed = date.fromisoformat(item["filed"])
                        known_at = next_day_start(filed, NEW_YORK)
                        if known_at > retrieved_at:
                            raise ValueError("data di deposito nel futuro")
                        result.facts.append(
                            Fact(
                                subject=subject,
                                metric=metric,
                                value=Decimal(str(item["val"])),
                                unit=unit,
                                period=period,
                                provenance=Provenance(
                                    source_id=INFO.source_id,
                                    source_ref=f"{item.get('form', '?')} {item['accn']}",
                                    nature=Nature.OFFICIAL,
                                    known_at=known_at,
                                    retrieved_at=retrieved_at,
                                ),
                            )
                        )
                    except (KeyError, ValueError, InvalidOperation) as exc:
                        result.quarantined.append(
                            Quarantined(
                                source_id=INFO.source_id,
                                entity=f"{subject}:{metric}",
                                reason=f"voce non valida: {exc}",
                                payload={"unit": raw_unit, "item": item},
                                detected_at=retrieved_at,
                            )
                        )
    return result


class SecEdgarAdapter:
    def __init__(self, user_agent: str, client: SourceClient | None = None, clock: Clock = utcnow):
        if "@" not in user_agent:
            raise ValueError("lo User-Agent SEC deve contenere un contatto email")
        self._client = client or SourceClient(
            INFO.source_id, INFO.max_requests_per_second, headers={"User-Agent": user_agent}
        )
        self._clock = clock

    @property
    def info(self) -> ProviderInfo:
        return INFO

    def company_facts(self, entity_id: str) -> FetchResult:
        url = BASE.format(cik=normalize_cik(entity_id))
        resp = self._client.get(url)
        try:
            payload = resp.json()
        except ValueError as exc:
            raise ProviderError(f"sec_edgar: risposta non JSON ({exc})") from exc
        if "facts" not in payload or "cik" not in payload:
            raise ProviderError("sec_edgar: formato inatteso, mancano 'cik' o 'facts'")
        return parse_company_facts(payload, self._clock)
