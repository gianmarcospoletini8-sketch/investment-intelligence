"""Copia i maestri: i portafogli 13F salvati e la lista di oggi (ADR 0091).

``iip maestri`` scarica i moduli 13F-HR dei gestori di ``config/maestri.json``, traduce i
codici CUSIP in ticker (OpenFIGI) e scarica i prezzi dei titoli che servono; il risultato si
salva in un calcolo ``maestri_13f``. Qui si leggono quei dati per la Taratura (ADR 0033) e
per la pagina Arena.
"""

from __future__ import annotations

import json
from datetime import date, datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from iip.core.watchlist import WatchedInstrument, Watchlist
from iip.db.repository import Repository
from iip.engines.decision.strategies import (
    MASTERS_MAX_AGE_DAYS,
    MASTERS_PER_MANAGER,
    MASTERS_TOP,
    MasterFilings,
)

MODEL = "maestri_13f"
CONFIG_FILE = "maestri.json"
KEEP_POSITIONS = 30  # posizioni salvate per deposito (le piu' pesanti)
NOTE = (
    "Portafogli dichiarati alla SEC (moduli 13F) entro 45 giorni dalla fine di ogni "
    "trimestre: mostrano solo le azioni americane possedute, non le vendite allo scoperto ne' "
    "la liquidita', e arrivano in ritardo. I gestori sono scelti perche' famosi oggi (senno di "
    "poi). Non e' consulenza finanziaria."
)


class SavedPosition(BaseModel):
    model_config = ConfigDict(frozen=True)

    cusip: str
    name: str
    value: float


class SavedFiling(BaseModel):
    model_config = ConfigDict(frozen=True)

    accession: str
    filed: date
    accepted: datetime
    period: date | None
    total_value: float
    positions: list[SavedPosition]


class SavedManager(BaseModel):
    cik: str
    nome: str
    persona: str | None = None
    filings: list[SavedFiling] = Field(default_factory=list)
    error: str | None = None


class MastersData(BaseModel):
    managers: list[SavedManager] = Field(default_factory=list)
    cusip_tickers: dict[str, str | None] = Field(default_factory=dict)
    price_status: dict[str, str] = Field(default_factory=dict)  # ticker -> ok / senza_prezzi


def load_config(config_dir: Path) -> list[dict[str, Any]]:
    path = config_dir / CONFIG_FILE
    if not path.exists():
        return []
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return list(data.get("gestori", []))


def load_data(repo: Repository) -> MastersData | None:
    runs = repo.calc_runs(limit=1, model_name=MODEL)
    if not runs or not runs[0].output:
        return None
    return MastersData.model_validate(runs[0].output["dati"])


def instrument(ticker: str) -> WatchedInstrument:
    return WatchedInstrument(
        id=ticker, currency="USD", sources={"yfinance": ticker}, country="US", riferimento=True
    )


def with_masters(wl: Watchlist, data: MastersData) -> Watchlist:
    """La watchlist piu' i titoli dei maestri con prezzi (solo per leggerne le serie)."""
    have = {i.id for i in wl.instruments}
    extra = [
        instrument(t) for t, st in sorted(data.price_status.items()) if st == "ok" and t not in have
    ]
    return wl.model_copy(update={"instruments": [*wl.instruments, *extra]})


def filings_for_strategy(data: MastersData) -> MasterFilings:
    """Gestore -> [(giorno di pubblicazione, ticker -> peso nel deposito)]; posizioni senza
    ticker escluse (il peso si calcola sul totale del deposito)."""
    out: dict[str, list[tuple[date, dict[str, float]]]] = {}
    for m in data.managers:
        rows = []
        for f in m.filings:
            if f.total_value <= 0:
                continue
            w: dict[str, float] = {}
            for p in f.positions:
                t = data.cusip_tickers.get(p.cusip)
                if t and data.price_status.get(t) == "ok":
                    w[t] = w.get(t, 0.0) + p.value / f.total_value
            rows.append((f.accepted.date(), w))
        out[m.cik] = rows
    return out


def current_picks(data: MastersData, today: date) -> dict[str, Any]:
    """La lista che la strategia terrebbe oggi e, per ogni gestore, l'ultimo deposito."""
    score: dict[str, float] = {}
    holders: dict[str, list[str]] = {}
    managers = []
    for m in data.managers:
        recent = [f for f in m.filings if (today - f.accepted.date()).days <= MASTERS_MAX_AGE_DAYS]
        last = max(recent, key=lambda f: f.accepted) if recent else None
        top: list[dict[str, Any]] = []
        if last is not None and last.total_value > 0:
            for p in last.positions:
                t = data.cusip_tickers.get(p.cusip)
                top.append(
                    {
                        "nome": p.name,
                        "ticker": t,
                        "peso": p.value / last.total_value,
                        "con_prezzi": bool(t and data.price_status.get(t) == "ok"),
                    }
                )
            usable = [x for x in top if x["con_prezzi"]][:MASTERS_PER_MANAGER]
            tot = sum(x["peso"] for x in usable)
            for x in usable:
                score[x["ticker"]] = score.get(x["ticker"], 0.0) + x["peso"] / tot
                holders.setdefault(x["ticker"], []).append(m.nome)
        managers.append(
            {
                "cik": m.cik,
                "nome": m.nome,
                "persona": m.persona,
                "ultimo_deposito": last.filed.isoformat() if last else None,
                "trimestre": last.period.isoformat() if last and last.period else None,
                "posizioni": top[:MASTERS_PER_MANAGER],
                "errore": m.error,
            }
        )
    ranked = sorted(score.items(), key=lambda kv: (-kv[1], kv[0]))[:MASTERS_TOP]
    return {
        "lista": [{"ticker": t, "punteggio": s, "gestori": holders[t]} for t, s in ranked],
        "gestori": managers,
    }


def overview(repo: Repository, as_of: datetime) -> dict[str, Any]:
    data = load_data(repo)
    if data is None:
        return {"dati": False, "nota": "Prima esegui sul PC: iip maestri", "avvertenza": NOTE}
    mapped = sum(1 for v in data.cusip_tickers.values() if v)
    return {
        "dati": True,
        **current_picks(data, as_of.date()),
        "cusip": {"totali": len(data.cusip_tickers), "con_ticker": mapped},
        "prezzi": {
            "ok": sum(1 for v in data.price_status.values() if v == "ok"),
            "senza_prezzi": sorted(t for t, v in data.price_status.items() if v != "ok"),
        },
        "avvertenza": NOTE,
    }
