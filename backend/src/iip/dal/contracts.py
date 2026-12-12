"""Contratti per dominio. Un adapter implementa uno o piu' contratti.

I moduli di analisi dipendono solo da questi contratti, mai da un adapter concreto:
aggiungere un provider a pagamento significa scrivere un nuovo adapter (ADR 0003).
"""

from __future__ import annotations

from datetime import date
from enum import StrEnum
from typing import Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict

from iip.core.provenance import License, SourceTier
from iip.dal.models import FetchResult


class Domain(StrEnum):
    FUNDAMENTALS_US = "fundamentals_us"
    FUNDAMENTALS_EU = "fundamentals_eu"
    PRICES_US = "prices_us"
    PRICES_EU = "prices_eu"
    MACRO_US = "macro_us"
    MACRO_EU = "macro_eu"
    FX = "fx"
    REFERENCE_EU = "reference_eu"  # anagrafica strumenti e quotazioni UE
    REFERENCE_US = "reference_us"
    NEWS = "news"  # notizie e comunicati per titolo (ADR 0035)


class ProviderInfo(BaseModel):
    """Scheda della fonte: dichiara cosa fornisce, a quali condizioni e con quali limiti."""

    model_config = ConfigDict(frozen=True)

    source_id: str
    name: str
    tier: SourceTier
    license: License
    domains: frozenset[Domain]
    max_requests_per_second: float
    homepage: str
    notes: str = ""


class ProviderError(Exception):
    """Errore di una fonte (rete, formato, limiti). Il registry passa alla fonte successiva."""


@runtime_checkable
class Provider(Protocol):
    @property
    def info(self) -> ProviderInfo: ...


@runtime_checkable
class FundamentalsProvider(Provider, Protocol):
    def company_facts(self, entity_id: str) -> FetchResult: ...


@runtime_checkable
class MacroProvider(Provider, Protocol):
    def series(self, series_id: str, *, vintages: bool = True) -> FetchResult: ...


@runtime_checkable
class FxProvider(Provider, Protocol):
    def rates(self, quote: str, start: date, end: date) -> FetchResult: ...


@runtime_checkable
class PriceProvider(Provider, Protocol):
    def daily_bars(
        self, symbol: str, start: date, end: date, instrument: str | None = None
    ) -> FetchResult:
        """``symbol`` e' il simbolo nella convenzione della fonte (es. 'eni.it' per Stooq,
        'ENI.MI' per Yahoo); ``instrument`` e' l'identificativo della piattaforma con cui
        salvare le barre, cosi' fonti diverse dello stesso titolo sono confrontabili."""
        ...
