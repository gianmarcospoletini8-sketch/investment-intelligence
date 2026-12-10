"""Elenco di cio' che gli aggiornamenti notturni seguono (file JSON modificabile)."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from iip.core.units import ISO_4217


class WatchedInstrument(BaseModel):
    id: str  # identificativo della piattaforma, uguale per tutte le fonti
    currency: str
    # simbolo per ciascuna fonte di prezzi, in ordine di preferenza (la prima e' primaria)
    sources: dict[str, str]
    stooq_currency: str | None = None
    # Per la valutazione: emittente (CIK o LEI) e indice/ETF di riferimento per il beta.
    subject: str | None = None
    benchmark: str | None = None
    # Concorrenti per la valutazione con i multipli (id di altri titoli della watchlist).
    peers: list[str] = Field(default_factory=list)
    # Fase 3: settore per i confronti dello screener (scelto dall'utente, es. "Tecnologia")
    # e regione dei fattori Fama-French ("US" o "Europe"; vuoto = dedotta dalla valuta).
    sector: str | None = None
    factor_region: Literal["US", "Europe"] | None = None
    # Fase 3.4: codice ISIN per collegare gli eventi di quotazione (ESMA FIRDS) e per le
    # imposte sulle transazioni (paese dell'emittente = prime due lettere).
    isin: str | None = None
    # Emittenti europei che depositano anche alla SEC il bilancio annuale (modulo 20-F):
    # CIK i cui dati SEC vengono salvati sotto 'subject' (stessa societa'), come seconda
    # fonte ufficiale del bilancio e per le azioni in circolazione della copertina (ADR 0018).
    sec_cik: str | None = None
    # Fase 4.3: paese di esposizione (codice ISO a 2 lettere o testo libero per un ETF, es.
    # "Europa"); vuoto = prime due lettere dell'ISIN, oppure US per un emittente SEC in USD.
    country: str | None = None
    # Solo riferimento (es. un ETF su un indice mondiale): se ne scaricano i prezzi per i
    # confronti, ma non entra tra i titoli analizzati, valutati o simulati.
    riferimento: bool = False

    def exposure_country(self) -> str | None:
        if self.country:
            return self.country
        if self.isin:
            return self.isin[:2]
        if self.subject and self.subject.startswith("CIK") and self.currency == "USD":
            return "US"
        return None

    @field_validator("isin")
    @classmethod
    def _isin(cls, v: str | None) -> str | None:
        if v is not None and not re.fullmatch(r"[A-Z]{2}[A-Z0-9]{9}[0-9]", v):
            raise ValueError(f"ISIN non valido: {v!r}")
        return v

    @field_validator("sec_cik")
    @classmethod
    def _cik(cls, v: str | None) -> str | None:
        if v is not None and not re.fullmatch(r"CIK\d{10}", v):
            raise ValueError(f"CIK non valido (formato CIK0000000000): {v!r}")
        return v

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
    # Scadenze della curva BCE AAA da scaricare (tasso privo di rischio in euro).
    ecb_yield_maturities: list[str] = Field(default_factory=lambda: ["10Y"])

    def sec_links(self) -> dict[str, str]:
        """CIK SEC (formato CIK0000000000) -> subject sotto cui salvarne i fatti."""
        return {i.sec_cik: i.subject for i in self.instruments if i.sec_cik and i.subject}

    def instrument(self, instrument_id: str) -> WatchedInstrument | None:
        return next((i for i in self.instruments if i.id == instrument_id), None)


def load_watchlist(path: Path) -> Watchlist:
    return Watchlist.model_validate(json.loads(path.read_text()))
