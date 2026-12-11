"""Universo storico per la taratura: componenti passati dell'S&P 500 ed ETF USA (ADR 0032).

- ``config/storico/sp500_membri.csv``: per ogni ticker i periodi in cui era nell'indice
  (``ticker,start_date,end_date``; fine vuota = ancora dentro). Fonte: progetto
  github.com/fja05680/sp500 (licenza MIT), ricostruito da Wikipedia e dal libro di
  A. Clenow; i ticker sono quelli in uso a ogni data.
- ``config/storico/etf.json``: ETF USA con storia lunga, scaricati da Yahoo (nessun limite
  di simboli) e usati come candidati del modello ETF.

Il campione di titoli si sceglie senza guardare il futuro: tra tutti i ticker che sono stati
nell'indice in qualunque momento dal 2010, l'ordine e' dato da un'impronta SHA-256 del
ticker (pseudo-casuale ma fissa). A ogni fine mese la taratura usa solo i titoli del
campione che erano nell'indice quel giorno: chi e' entrato dopo non c'e', chi e' uscito o
fallito c'e' fino all'uscita.
"""

from __future__ import annotations

import csv
import hashlib
import json
import re
from collections.abc import Iterable
from datetime import date, timedelta
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from iip.core.watchlist import WatchedInstrument, Watchlist

SAMPLE_SEED = "iip-taratura-2026"
DEFAULT_SINCE = date(2010, 1, 1)
DEFAULT_SAMPLE = 300
# Tolleranza sulle date dei prezzi rispetto ai periodi nell'indice (fine settimana, festivi,
# ultimi giorni di quotazione di una societa' comprata).
COVERAGE_TOLERANCE = timedelta(days=31)
BENCHMARK = "SPY"


class Membership(BaseModel):
    ticker: str
    start: date
    end: date | None = None  # ultimo giorno nell'indice; None = ancora dentro

    def contains(self, d: date) -> bool:
        return self.start <= d and (self.end is None or d <= self.end)

    def overlaps(self, since: date) -> bool:
        return self.end is None or self.end >= since


def last_known_date(ms: Iterable[Membership]) -> date:
    """Ultima data citata nell'elenco: fin li' i periodi sono aggiornati."""
    return max(max(m.start, m.end or m.start) for m in ms)


def load_membership(path: Path) -> list[Membership]:
    with path.open(newline="") as fh:
        rows = list(csv.DictReader(fh))
    out = []
    for r in rows:
        end = r.get("end_date") or ""
        out.append(
            Membership(
                ticker=r["ticker"].strip(),
                start=date.fromisoformat(r["start_date"]),
                end=date.fromisoformat(end) if end.strip() else None,
            )
        )
    return out


def intervals_by_ticker(ms: Iterable[Membership]) -> dict[str, list[Membership]]:
    out: dict[str, list[Membership]] = {}
    for m in ms:
        out.setdefault(m.ticker, []).append(m)
    for v in out.values():
        v.sort(key=lambda m: m.start)
    return out


def members_at(ms: Iterable[Membership], d: date) -> set[str]:
    return {m.ticker for m in ms if m.contains(d)}


def _rank(ticker: str, seed: str) -> str:
    return hashlib.sha256(f"{seed}:{ticker}".encode()).hexdigest()


def sample_tickers(
    ms: Iterable[Membership],
    n: int = DEFAULT_SAMPLE,
    since: date = DEFAULT_SINCE,
    seed: str = SAMPLE_SEED,
) -> list[str]:
    """``n`` ticker scelti tra quelli nell'indice in qualche momento da ``since``, in ordine
    di impronta: la scelta non dipende da come sono andati i titoli."""
    ever = sorted({m.ticker for m in ms if m.overlaps(since)})
    return sorted(ever, key=lambda t: _rank(t, seed))[:n]


def instrument_id(ticker: str) -> str:
    """Id della piattaforma per un titolo dell'universo storico (Yahoo usa '-' al posto
    del punto: BRK.B -> BRK-B, come nella watchlist)."""
    return ticker.replace(".", "-")


# --- Nomi delle societa' e codice CIK della SEC -------------------------------------------

_SUFFIXES = {
    "INC",
    "INCORPORATED",
    "CORP",
    "CORPORATION",
    "CO",
    "COMPANY",
    "LTD",
    "LIMITED",
    "PLC",
    "LP",
    "LLC",
    "NV",
    "SA",
    "AG",
    "THE",
    "HOLDINGS",
    "HOLDING",
    "GROUP",
    "CL",
    "CLASS",
    "A",
    "B",
    "NEW",
    "DEL",
    "DE",
}


def name_key(name: str) -> str:
    """Nome normalizzato per il confronto: maiuscole, senza punteggiatura, senza forme
    societarie e senza lo stato di registrazione che la SEC aggiunge (es. '/DE/')."""
    s = name.upper().replace("&", " AND ")
    s = re.sub(r"/[A-Z]{2,3}/?", " ", s)
    s = re.sub(r"[^A-Z0-9 ]", " ", s)
    words = [w for w in s.split() if w not in _SUFFIXES]
    return " ".join(words)


def parse_cik_lookup(text: str) -> dict[str, set[str]]:
    """``cik-lookup-data.txt`` della SEC (``NOME:0000123456:`` per riga) -> nome
    normalizzato -> CIK."""
    out: dict[str, set[str]] = {}
    for line in text.splitlines():
        m = re.match(r"^(.*):(\d{1,10}):\s*$", line)
        if not m:
            continue
        key = name_key(m.group(1))
        if key:
            out.setdefault(key, set()).add(f"CIK{int(m.group(2)):010d}")
    return out


# --- ETF ------------------------------------------------------------------------------------


class HistoricalEtf(BaseModel):
    id: str
    nome: str
    categoria: str
    yahoo: str | None = None  # simbolo Yahoo se diverso dall'id


class EtfList(BaseModel):
    etf: list[HistoricalEtf] = Field(default_factory=list)


def load_etfs(path: Path) -> list[HistoricalEtf]:
    return EtfList.model_validate(json.loads(path.read_text())).etf


# --- Piano risolto (salvato in calc_run, modello 'universo_storico') ------------------------

StockStatus = Literal[
    "da_fare",  # non ancora cercato
    "watchlist",  # gia' nella watchlist: si usano i suoi dati
    "pronto",  # prezzi e bilanci coprono i periodi nell'indice
    "senza_cik",  # nessuna societa' SEC trovata con quel nome
    "senza_prezzi",  # le fonti gratuite non hanno i prezzi del periodo
    "senza_bilanci",  # la SEC non ha bilanci XBRL del periodo
]


class HistoricalStock(BaseModel):
    ticker: str
    id: str
    status: StockStatus = "da_fare"
    listed: bool | None = None  # ancora quotato oggi (elenco SEC corrente)
    cik: str | None = None
    name: str | None = None
    sources: dict[str, str] = Field(default_factory=dict)
    note: str | None = None
    periods: list[Membership] = Field(default_factory=list)

    @property
    def usable(self) -> bool:
        return self.status in ("pronto", "watchlist")


class HistoricalPlan(BaseModel):
    stocks: list[HistoricalStock] = Field(default_factory=list)
    etfs: list[str] = Field(default_factory=list)  # ETF con prezzi scaricati
    since: date = DEFAULT_SINCE
    # ultima data dell'elenco dei componenti: dopo, chi era dentro puo' essere uscito
    # (es. comprato) senza che l'elenco lo sappia ancora
    known_until: date | None = None
    tiingo_month: str | None = None  # mese (AAAA-MM) del conteggio qui sotto
    tiingo_symbols: list[str] = Field(default_factory=list)  # simboli chiesti a Tiingo

    def stock(self, ticker: str) -> HistoricalStock | None:
        return next((s for s in self.stocks if s.ticker == ticker), None)


def required_window(periods: list[Membership], since: date, today: date) -> tuple[date, date]:
    """Periodo che i prezzi devono coprire: dall'ingresso nell'indice (non prima di
    ``since``) all'uscita (o a oggi)."""
    start = max(min(p.start for p in periods), since)
    ends = [p.end or today for p in periods]
    return start, min(max(ends), today)


def covers(stored: tuple[date | None, date | None], window: tuple[date, date]) -> bool:
    first, last = stored
    if first is None or last is None:
        return False
    start, end = window
    return first <= start + COVERAGE_TOLERANCE and last >= end - COVERAGE_TOLERANCE


def stock_instrument(s: HistoricalStock) -> WatchedInstrument:
    return WatchedInstrument(
        id=s.id,
        currency="USD",
        sources=s.sources,
        subject=s.cik,
        benchmark=BENCHMARK,
        country="US",
    )


def etf_instrument(e: HistoricalEtf) -> WatchedInstrument:
    return WatchedInstrument(
        id=e.id,
        currency="USD",
        sources={"yfinance": e.yahoo or e.id},
        country="US",
        riferimento=True,
    )


def extended_watchlist(
    wl: Watchlist,
    plan: HistoricalPlan,
    etfs: list[HistoricalEtf],
    on: date | None = None,
) -> Watchlist:
    """Watchlist piu' i titoli pronti del piano (tutti, o solo quelli nell'indice il giorno
    ``on``) e gli ETF con prezzi. I titoli gia' nella watchlist restano come sono."""
    have = {i.id for i in wl.instruments}
    extra: list[WatchedInstrument] = []
    for s in plan.stocks:
        if s.status != "pronto" or s.id in have:
            continue
        if on is not None and not any(p.contains(on) for p in s.periods):
            continue
        extra.append(stock_instrument(s))
        have.add(s.id)
    for e in etfs:
        if e.id in plan.etfs and e.id not in have:
            extra.append(etf_instrument(e))
            have.add(e.id)
    return wl.model_copy(update={"instruments": [*wl.instruments, *extra]})


def excluded_at(wl: Watchlist, plan: HistoricalPlan, on: date) -> list[str]:
    """Titoli del campione che il giorno ``on`` erano nell'indice ma non sono usabili:
    per dichiarare la copertura (ADR 0005)."""
    have = {i.id for i in wl.instruments}
    return sorted(
        s.id
        for s in plan.stocks
        if not s.usable and s.id not in have and any(p.contains(on) for p in s.periods)
    )
