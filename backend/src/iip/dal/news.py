"""Notizie e comunicati per titolo (ADR 0035), cosi' come li riporta la fonte.

Un ``NewsItem`` e' un fatto testuale: titolo, ora di pubblicazione, fonte e collegamento.
Niente giudizi: argomento, tono e peso sul prezzo si calcolano dopo (motori ``news`` e,
per il tono dei titoli nuovi, l'AI), mai salvati come dato di fonte.

``categories`` tiene le categorie della fonte cosi' come sono (es. gli item di un 8-K
'2.02', la categoria Finnhub 'company', il tipo Yahoo 'STORY'): la traduzione in argomenti
della piattaforma sta in ``iip.engines.news.topics`` e si puo' migliorare senza riscaricare.
"""

from __future__ import annotations

from datetime import date, datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from iip.core.provenance import Provenance
from iip.dal.models import Quarantined

MAX_HEADLINE = 500
MAX_SUMMARY = 2000


class NewsKind(StrEnum):
    OFFICIAL = "ufficiale"  # deposito dell'emittente presso l'autorita' (8-K, 6-K)
    NEWS = "notizia"  # articolo di una testata o comunicato ripreso da un aggregatore


class NewsItem(BaseModel):
    """Una notizia su un titolo. ``provenance.known_at`` = ora di pubblicazione: da quel
    momento la notizia era pubblica (vista "as of" senza look-ahead)."""

    model_config = ConfigDict(frozen=True)

    instrument: str  # id della piattaforma (watchlist)
    kind: NewsKind
    published_at: datetime
    headline: str
    summary: str = ""
    url: str = ""
    publisher: str = ""
    categories: list[str] = Field(default_factory=list)
    provenance: Provenance

    @field_validator("headline")
    @classmethod
    def _headline(cls, v: str) -> str:
        v = " ".join(v.split())
        if not v:
            raise ValueError("titolo vuoto")
        return v[:MAX_HEADLINE]

    @field_validator("summary")
    @classmethod
    def _summary(cls, v: str) -> str:
        return " ".join(v.split())[:MAX_SUMMARY]

    @model_validator(mode="after")
    def _check(self) -> NewsItem:
        if self.published_at.tzinfo is None or self.published_at.utcoffset() is None:
            raise ValueError("published_at deve avere un fuso orario")
        if not self.provenance.source_ref:
            raise ValueError("source_ref obbligatorio: identifica la notizia nella fonte")
        if self.published_at > self.provenance.retrieved_at:
            raise ValueError("notizia pubblicata dopo il download")
        return self


class NewsResult(BaseModel):
    items: list[NewsItem] = Field(default_factory=list)
    quarantined: list[Quarantined] = Field(default_factory=list)
    # Finestre o pagine non complete (es. limite di risultati della fonte): dichiarate.
    notes: list[str] = Field(default_factory=list)

    def extend(self, other: NewsResult) -> None:
        self.items.extend(other.items)
        self.quarantined.extend(other.quarantined)
        self.notes.extend(other.notes)


class EarningsDate(BaseModel):
    """Data annunciata dei prossimi risultati di una societa' (ADR 0052), come nella fonte.

    ``hour``: 'bmo' prima dell'apertura, 'amc' dopo la chiusura, 'dmh' durante la seduta,
    '' se la fonte non lo dice."""

    model_config = ConfigDict(frozen=True)

    instrument: str
    report_date: date
    hour: str = ""
    fiscal_year: int | None = None
    fiscal_quarter: int | None = None
    eps_estimate: float | None = None
    provenance: Provenance

    @field_validator("hour")
    @classmethod
    def _hour(cls, v: str) -> str:
        v = (v or "").strip().lower()
        return v if v in ("bmo", "amc", "dmh") else ""
