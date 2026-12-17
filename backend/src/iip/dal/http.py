"""Client HTTP comune agli adapter: timeout, User-Agent, limiti, errori uniformi."""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any

import httpx

from iip.dal.contracts import ProviderError
from iip.dal.ratelimit import RateLimiter

RETRY_STATUS = {429, 500, 502, 503, 504}


class SourceClient:
    def __init__(
        self,
        source_id: str,
        max_per_second: float,
        headers: dict[str, str] | None = None,
        client: httpx.Client | None = None,
        retries: int = 2,
        sleep: Callable[[float], None] = time.sleep,
    ):
        self.source_id = source_id
        self._limiter = RateLimiter(max_per_second)
        self._client = client or httpx.Client(timeout=30.0, follow_redirects=True)
        self._headers = headers or {}
        self._retries = retries
        self._sleep = sleep

    def get(
        self, url: str, params: dict[str, Any] | None = None, *, not_found_ok: bool = False
    ) -> httpx.Response:
        """Con ``not_found_ok`` una risposta 404 viene restituita invece di sollevare errore:
        per alcune fonti significa solo "nessun dato nel periodo" (es. BCE nel fine settimana)."""
        last: Exception | None = None
        for attempt in range(self._retries + 1):
            if attempt:
                self._sleep(2.0**attempt)  # attesa crescente prima di riprovare
            self._limiter.acquire()
            try:
                resp = self._client.get(url, params=params, headers=self._headers)
            except httpx.HTTPError as exc:
                last = exc
                continue
            if resp.status_code in RETRY_STATUS:
                last = ProviderError(f"{self.source_id}: HTTP {resp.status_code}")
                continue
            if resp.status_code == 404 and not_found_ok:
                return resp
            if resp.status_code >= 400:
                raise ProviderError(f"{self.source_id}: HTTP {resp.status_code} per {url}")
            return resp
        raise ProviderError(f"{self.source_id}: richiesta fallita ({last})")

    def post_json(self, url: str, body: Any) -> httpx.Response:
        """POST con corpo JSON, stessi limiti e tentativi di ``get``."""
        last: Exception | None = None
        for attempt in range(self._retries + 1):
            if attempt:
                self._sleep(2.0**attempt)
            self._limiter.acquire()
            try:
                resp = self._client.post(url, json=body, headers=self._headers)
            except httpx.HTTPError as exc:
                last = exc
                continue
            if resp.status_code in RETRY_STATUS:
                last = ProviderError(f"{self.source_id}: HTTP {resp.status_code}")
                continue
            if resp.status_code >= 400:
                raise ProviderError(f"{self.source_id}: HTTP {resp.status_code} per {url}")
            return resp
        raise ProviderError(f"{self.source_id}: richiesta fallita ({last})")
