"""OpenFIGI: dal codice CUSIP dei moduli 13F al ticker di borsa (ADR 0091).

Servizio pubblico e gratuito (Bloomberg / Object Management Group): senza chiave 25
richieste al minuto e 10 codici per richiesta. Si chiede la quotazione composita americana
(``exchCode`` US); fra piu' risultati si preferiscono le azioni ordinarie e gli ADR.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from iip.core.provenance import License, SourceTier
from iip.dal.contracts import Domain, ProviderError, ProviderInfo
from iip.dal.http import SourceClient

INFO = ProviderInfo(
    source_id="openfigi",
    name="OpenFIGI (CUSIP -> ticker)",
    tier=SourceTier.OFFICIAL,
    license=License.REDISTRIBUTABLE,
    domains=frozenset({Domain.FUNDAMENTALS_US}),
    max_requests_per_second=0.4,  # 25 al minuto senza chiave
    homepage="https://www.openfigi.com/api",
    notes="Gratuito; senza chiave 25 richieste al minuto, 10 codici per richiesta.",
)

URL = "https://api.openfigi.com/v3/mapping"
BATCH = 10
PREFERRED = ("Common Stock", "ADR", "REIT", "Depositary Receipt")


def pick_ticker(data: Sequence[dict[str, Any]]) -> str | None:
    rows = [d for d in data if d.get("ticker")]
    if not rows:
        return None
    rows.sort(key=lambda d: (d.get("securityType") not in PREFERRED, str(d.get("ticker"))))
    return yahoo_symbol(str(rows[0]["ticker"]))


def yahoo_symbol(ticker: str) -> str:
    """Le classi di azioni: BRK/B (OpenFIGI) -> BRK-B (Yahoo)."""
    return ticker.strip().upper().replace("/", "-").replace(".", "-").replace(" ", "-")


class OpenFigiAdapter:
    def __init__(self, client: SourceClient | None = None, api_key: str | None = None):
        headers = {"X-OPENFIGI-APIKEY": api_key} if api_key else {}
        self._client = client or SourceClient(
            INFO.source_id, INFO.max_requests_per_second, headers=headers
        )

    @property
    def info(self) -> ProviderInfo:
        return INFO

    def tickers(self, cusips: Sequence[str]) -> dict[str, str | None]:
        out: dict[str, str | None] = {}
        for i in range(0, len(cusips), BATCH):
            chunk = list(cusips[i : i + BATCH])
            body = [{"idType": "ID_CUSIP", "idValue": c, "exchCode": "US"} for c in chunk]
            resp = self._client.post_json(URL, body).json()
            if not isinstance(resp, list) or len(resp) != len(chunk):
                raise ProviderError("openfigi: risposta inattesa")
            for c, r in zip(chunk, resp, strict=True):
                out[c] = pick_ticker(r.get("data") or []) if isinstance(r, dict) else None
        return out
