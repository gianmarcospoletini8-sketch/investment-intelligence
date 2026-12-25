"""Elenco dei 100 ETF europei scelti (ADR 0151): dati dei fondi in ``config/etf_ucits.json``.

Non stanno nella watchlist: i prezzi si aggiornano ogni notte con un lavoro a parte, ogni ETF
ha la sua pagina e la stella dell'elenco generale lo porta nella watchlist. Se un ETF
dell'elenco e' gia' nella watchlist (stesso id) vale la definizione della watchlist.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from iip.core.watchlist import WatchedInstrument, Watchlist

FILE = "etf_ucits.json"


class UcitsEtf(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    nome: str
    isin: str
    indice: str
    categoria: str
    paese: str  # paese o area di esposizione
    ter: float = Field(gt=0, lt=0.01)  # costo annuo, frazione (0.002 = 0,20%)
    dimensione_mln_eur: float = Field(gt=0)
    replica: Literal["fisica", "sintetica"]
    dividendi: Literal["accumulazione", "distribuzione", "nessuno"]
    valuta_fondo: str
    coperto_eur: bool = False  # copertura del cambio in euro
    dal: date
    borsa_italiana: str | None = None
    xetra: str | None = None
    yahoo: str  # simbolo dei prezzi
    valuta: str = "EUR"  # valuta della quotazione usata
    fiscale: Literal["etf_armonizzato", "etc_etn"] = "etf_armonizzato"
    dati_al: date  # giorno della scheda letta
    fonte: str

    def instrument(self) -> WatchedInstrument:
        return WatchedInstrument(
            id=self.id,
            currency=self.valuta,
            sources={"yfinance": self.yahoo},
            isin=self.isin,
            country=self.paese,
            fiscale=self.fiscale,
            riferimento=True,
        )


class UcitsCatalog(BaseModel):
    criteri: list[str] = Field(default_factory=list)
    etf: list[UcitsEtf] = Field(default_factory=list)


def load_ucits_catalog(config_dir: Path) -> UcitsCatalog:
    path = config_dir / FILE
    if not path.exists():
        return UcitsCatalog()
    return UcitsCatalog.model_validate(json.loads(path.read_text(encoding="utf-8")))


def with_ucits(wl: Watchlist, etfs: list[UcitsEtf]) -> Watchlist:
    """Watchlist piu' gli ETF dell'elenco che non ci sono gia'."""
    have = {i.id for i in wl.instruments}
    extra = [e.instrument() for e in etfs if e.id not in have]
    return wl.model_copy(update={"instruments": [*wl.instruments, *extra]}) if extra else wl
