"""API FastAPI, versione 1. In Fase 0 espone solo lo stato e il catalogo delle fonti."""

from __future__ import annotations

from fastapi import FastAPI

from iip.dal.adapters import (
    ecb_fx,
    ecb_yc,
    esef,
    esma_firds,
    fred,
    sec_edgar,
    sec_listings,
    stooq,
    tiingo,
    yahoo,
)
from iip.dal.contracts import ProviderInfo

app = FastAPI(
    title="Investment Intelligence Platform",
    version="0.1.0",
    description=(
        "Strumento di ricerca e supporto alle decisioni. Non costituisce consulenza "
        "finanziaria e non garantisce rendimenti."
    ),
)

CATALOG: list[ProviderInfo] = [
    sec_edgar.INFO,
    sec_listings.INFO,
    esef.INFO,
    esma_firds.INFO,
    fred.INFO,
    ecb_fx.INFO,
    ecb_yc.INFO,
    tiingo.INFO,
    stooq.INFO,
    yahoo.INFO,
]


@app.get("/api/v1/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/v1/sources")
def sources() -> list[ProviderInfo]:
    """Fonti note alla piattaforma con livello, licenza e limiti dichiarati."""
    return CATALOG
