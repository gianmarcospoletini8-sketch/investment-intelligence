"""SEC EDGAR: anagrafica delle societa' (nome e codice di settore SIC) dal file
``submissions`` del CIK (ADR 0073)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict

from iip.core.provenance import License, SourceTier
from iip.dal.adapters.common import Clock, utcnow
from iip.dal.adapters.sec_edgar import normalize_cik
from iip.dal.adapters.sec_segments import SUBMISSIONS_URL
from iip.dal.contracts import Domain, ProviderError, ProviderInfo
from iip.dal.http import SourceClient

INFO = ProviderInfo(
    source_id="sec_profile",
    name="SEC EDGAR, anagrafica e codice SIC",
    tier=SourceTier.OFFICIAL,
    license=License.REDISTRIBUTABLE,
    domains=frozenset({Domain.REFERENCE_US}),
    max_requests_per_second=5.0,
    homepage="https://www.sec.gov/search-filings/edgar-application-programming-interfaces",
    notes="Richiede uno User-Agent con nome e contatto. Dati pubblici.",
)


class CompanyProfile(BaseModel):
    model_config = ConfigDict(frozen=True)

    subject: str
    name: str
    sic: str
    sic_description: str
    retrieved_at: datetime
    source_id: str = INFO.source_id


def parse_profile(payload: dict[str, Any], subject: str, retrieved_at: datetime) -> CompanyProfile:
    sic = str(payload.get("sic") or "").strip()
    if sic and not sic.isdigit():
        raise ProviderError(f"sec_profile: codice SIC non valido {sic!r}")
    return CompanyProfile(
        subject=subject,
        name=str(payload.get("name") or ""),
        sic=sic[:4],
        sic_description=str(payload.get("sicDescription") or ""),
        retrieved_at=retrieved_at,
    )


class SecProfileAdapter:
    def __init__(self, user_agent: str, client: SourceClient | None = None, clock: Clock = utcnow):
        if "@" not in user_agent:
            raise ValueError("lo User-Agent SEC deve contenere un contatto email")
        self._client = client or SourceClient(
            INFO.source_id, INFO.max_requests_per_second, headers={"User-Agent": user_agent}
        )
        self._clock = clock

    def profile(self, cik: str, subject: str) -> CompanyProfile:
        try:
            payload = self._client.get(SUBMISSIONS_URL.format(cik=normalize_cik(cik))).json()
        except ValueError as exc:
            raise ProviderError(f"sec_profile: risposta non JSON ({exc})") from exc
        if not isinstance(payload, dict):
            raise ProviderError("sec_profile: formato inatteso")
        return parse_profile(payload, subject, self._clock())
