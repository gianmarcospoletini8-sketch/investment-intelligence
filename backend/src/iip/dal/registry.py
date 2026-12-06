"""Registro delle fonti e instradamento con fallback."""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import TypeVar

from iip.dal.contracts import Domain, Provider, ProviderError

log = logging.getLogger(__name__)

P = TypeVar("P", bound=Provider)
R = TypeVar("R")


@dataclass
class Attempt:
    source_id: str
    ok: bool
    error: str | None = None


@dataclass
class RoutedResult[T]:
    value: T
    source_id: str
    attempts: list[Attempt] = field(default_factory=list)


class NoProviderAvailable(Exception):
    def __init__(self, domain: Domain, attempts: list[Attempt]):
        detail = "; ".join(f"{a.source_id}: {a.error}" for a in attempts) or "nessuna fonte"
        super().__init__(f"nessuna fonte disponibile per {domain}: {detail}")
        self.attempts = attempts


class Registry:
    """Tiene le fonti registrate e l'ordine di preferenza per dominio.

    L'ordine viene dalla configurazione (``routing``), non dal codice.
    """

    def __init__(self, routing: Mapping[Domain, Sequence[str]]):
        self._routing = {d: list(ids) for d, ids in routing.items()}
        self._providers: dict[str, Provider] = {}

    def register(self, provider: Provider) -> None:
        sid = provider.info.source_id
        if sid in self._providers:
            raise ValueError(f"fonte gia' registrata: {sid}")
        self._providers[sid] = provider

    def providers(self) -> list[Provider]:
        return list(self._providers.values())

    def route(self, domain: Domain) -> list[Provider]:
        """Fonti per il dominio, in ordine di preferenza, solo se registrate e dichiarate
        compatibili con il dominio."""
        out = []
        for sid in self._routing.get(domain, []):
            p = self._providers.get(sid)
            if p is not None and domain in p.info.domains:
                out.append(p)
        return out

    def call(self, domain: Domain, fn: Callable[[Provider], R]) -> RoutedResult[R]:
        """Prova le fonti in ordine; passa alla successiva solo su ProviderError."""
        attempts: list[Attempt] = []
        for provider in self.route(domain):
            sid = provider.info.source_id
            try:
                value = fn(provider)
            except ProviderError as exc:
                log.warning("fonte %s non disponibile per %s: %s", sid, domain, exc)
                attempts.append(Attempt(sid, ok=False, error=str(exc)))
                continue
            attempts.append(Attempt(sid, ok=True))
            return RoutedResult(value=value, source_id=sid, attempts=attempts)
        raise NoProviderAvailable(domain, attempts)
