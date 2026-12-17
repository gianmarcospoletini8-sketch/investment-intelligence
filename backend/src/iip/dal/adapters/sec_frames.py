"""SEC EDGAR "frames": un valore per societa' per un trimestre di calendario (ADR 0090).

``/api/xbrl/frames/{tassonomia}/{voce}/{unita'}/CY{anno}Q{n}.json`` restituisce in una sola
richiesta il valore di una voce per tutte le societa' che l'hanno depositata per quel
trimestre (la SEC assegna ogni trimestre fiscale al trimestre di calendario piu' vicino).
I valori sono gli ultimi depositati (anche correzioni successive).
"""

from __future__ import annotations

from datetime import date
from typing import Any

from pydantic import BaseModel, ConfigDict

from iip.core.provenance import License, SourceTier
from iip.dal.contracts import Domain, ProviderError, ProviderInfo
from iip.dal.http import SourceClient

INFO = ProviderInfo(
    source_id="sec_frames",
    name="SEC EDGAR, frames XBRL per trimestre di calendario",
    tier=SourceTier.OFFICIAL,
    license=License.REDISTRIBUTABLE,
    domains=frozenset({Domain.FUNDAMENTALS_US}),
    max_requests_per_second=5.0,
    homepage="https://www.sec.gov/search-filings/edgar-application-programming-interfaces",
    notes="Richiede uno User-Agent con nome e contatto. Dati pubblici.",
)

FRAME_URL = "https://data.sec.gov/api/xbrl/frames/{taxonomy}/{tag}/{unit}/{period}.json"


class FrameValue(BaseModel):
    model_config = ConfigDict(frozen=True)

    cik: str  # CIK0000320193
    value: float
    end: date
    accession: str


def period_code(year: int, quarter: int) -> str:
    return f"CY{year}Q{quarter}"


def parse_frame(payload: dict[str, Any]) -> dict[str, FrameValue]:
    rows = payload.get("data")
    if not isinstance(rows, list):
        raise ProviderError("sec_frames: formato inatteso, manca 'data'")
    out: dict[str, FrameValue] = {}
    for r in rows:
        try:
            cik = f"CIK{int(r['cik']):010d}"
            out[cik] = FrameValue(
                cik=cik,
                value=float(r["val"]),
                end=date.fromisoformat(str(r["end"])),
                accession=str(r.get("accn", "")),
            )
        except (KeyError, TypeError, ValueError):
            continue
    return out


class SecFramesAdapter:
    def __init__(self, user_agent: str, client: SourceClient | None = None):
        if "@" not in user_agent:
            raise ValueError("lo User-Agent SEC deve contenere un contatto email")
        self._client = client or SourceClient(
            INFO.source_id, INFO.max_requests_per_second, headers={"User-Agent": user_agent}
        )

    def frame(self, tag: str, unit: str, year: int, quarter: int) -> dict[str, FrameValue]:
        """Valori del trimestre; vuoto se la SEC non ha ancora il frame (404)."""
        url = FRAME_URL.format(
            taxonomy="us-gaap", tag=tag, unit=unit, period=period_code(year, quarter)
        )
        resp = self._client.get(url, not_found_ok=True)
        if resp.status_code == 404:
            return {}
        try:
            payload = resp.json()
        except ValueError as exc:
            raise ProviderError(f"sec_frames: risposta non JSON ({exc})") from exc
        if not isinstance(payload, dict):
            raise ProviderError("sec_frames: formato inatteso")
        return parse_frame(payload)
