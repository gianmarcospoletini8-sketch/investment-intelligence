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
    # Categoria fiscale italiana (ADR 0039): azione, etf_armonizzato, etf_non_armonizzato,
    # etc_etn, obbligazione, titolo_di_stato. Vuota = dedotta (emittente -> azione; ETF in
    # euro -> armonizzato UCITS; ETF in altre valute -> non armonizzato).
    fiscale: (
        Literal[
            "azione",
            "etf_armonizzato",
            "etf_non_armonizzato",
            "etc_etn",
            "obbligazione",
            "titolo_di_stato",
        ]
        | None
    ) = None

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


# Titoli aggiunti dall'utente dalla pagina "Titoli, ETF e indici generali" (ADR 0034): file
# accanto alla watchlist, fuori da git, cosi' l'aggiornamento del codice non lo tocca.
ADDITIONS_FILE = "watchlist_aggiunti.json"
_ADDITIONS_NOTE = (
    "Titoli ed ETF aggiunti alla watchlist dalla pagina iniziale (elenco generale). File "
    "scritto dalla piattaforma: si aggiorna con l'icona nella pagina, non serve modificarlo."
)


class Additions(BaseModel):
    instruments: list[WatchedInstrument] = Field(default_factory=list)


def additions_path(watchlist_path: Path) -> Path:
    return watchlist_path.parent / ADDITIONS_FILE


def load_additions(watchlist_path: Path) -> list[WatchedInstrument]:
    path = additions_path(watchlist_path)
    if not path.exists():
        return []
    return Additions.model_validate(json.loads(path.read_text())).instruments


def save_additions(watchlist_path: Path, items: list[WatchedInstrument]) -> None:
    """Scrive il file degli aggiunti in modo atomico (file temporaneo e poi rinomina)."""
    path = additions_path(watchlist_path)
    data = {
        "_nota": _ADDITIONS_NOTE,
        "instruments": [i.model_dump(mode="json", exclude_defaults=True) for i in items],
    }
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    tmp.replace(path)


def with_additions(wl: Watchlist, extra: list[WatchedInstrument]) -> Watchlist:
    """Watchlist piu' gli aggiunti dall'utente: chi c'e' gia' resta com'e'; il CIK di un
    titolo SEC aggiunto entra tra quelli di cui si scaricano i bilanci ogni notte."""
    have = {i.id for i in wl.instruments}
    ciks = list(wl.sec_ciks)
    known = {c.lstrip("0") for c in ciks}
    added: list[WatchedInstrument] = []
    for i in extra:
        if i.id in have:
            continue
        added.append(i)
        have.add(i.id)
        if i.subject and re.fullmatch(r"CIK\d{10}", i.subject):
            num = i.subject[3:].lstrip("0")
            if num not in known:
                ciks.append(num)
                known.add(num)
    if not added:
        return wl
    return wl.model_copy(update={"instruments": [*wl.instruments, *added], "sec_ciks": ciks})


def load_watchlist(path: Path) -> Watchlist:
    wl = Watchlist.model_validate(json.loads(path.read_text()))
    return with_additions(wl, load_additions(path))
