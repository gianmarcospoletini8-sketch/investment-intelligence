"""Elenco di cio' che gli aggiornamenti notturni seguono (file JSON modificabile)."""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import BaseModel, Field, field_validator

from iip.core.units import ISO_4217


class WatchedInstrument(BaseModel):
    id: str  # identificativo della piattaforma, uguale per tutte le fonti
    currency: str
    # simbolo per ciascuna fonte di prezzi, in ordine di preferenza (la prima e' primaria)
    sources: dict[str, str]
    stooq_currency: str | None = None

    @field_validator("currency")
    @classmethod
    def _ccy(cls, v: str) -> str:
        if v not in ISO_4217:
            raise ValueError(f"valuta non riconosciuta: {v!r}")
        return v


class Watchlist(BaseModel):
    instruments: list[WatchedInstrument] = Field(default_factory=list)
    fred_series: list[str] = Field(default_factory=list)
    fx_quotes: list[str] = Field(default_factory=list)
    sec_ciks: list[str] = Field(default_factory=list)
    esef_leis: list[str] = Field(default_factory=list)


def load_watchlist(path: Path) -> Watchlist:
    return Watchlist.model_validate(json.loads(path.read_text()))
