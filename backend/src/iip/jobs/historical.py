"""Scaricamento a rate dell'universo storico per la taratura (ADR 0032).

``iip universo-storico`` sceglie i titoli (campione fisso di ex e attuali componenti
dell'S&P 500, ``iip.dal.historical_universe``), trova per ognuno il codice CIK della SEC,
scarica prezzi e bilanci e controlla che coprano i periodi in cui il titolo era nell'indice.
Poi scarica gli ETF dell'elenco. Si puo' interrompere e rilanciare: riprende da dove era.

Limite del piano gratuito Tiingo: 500 simboli diversi al mese. Il comando tiene il conto dei
simboli chiesti nel mese e si ferma prima del limite, lasciando posto ai titoli della
watchlist che il lavoro notturno aggiorna ogni sera. I titoli ancora quotati si scaricano
anche da Yahoo (seconda fonte, senza limite di simboli); quelli non piu' quotati solo da
Tiingo, perche' Yahoo non li ha. Gli ETF solo da Yahoo.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Protocol

from iip.analysis.calibration import (
    HISTORICAL_ETF_FILE,
    HISTORICAL_MODEL,
)
from iip.analysis.calibration import load_historical_plan as load_plan
from iip.dal.contracts import Provider, ProviderError
from iip.dal.historical_universe import (
    DEFAULT_SAMPLE,
    DEFAULT_SINCE,
    HistoricalEtf,
    HistoricalPlan,
    HistoricalStock,
    covers,
    etf_instrument,
    instrument_id,
    intervals_by_ticker,
    last_known_date,
    load_etfs,
    load_membership,
    name_key,
    parse_cik_lookup,
    required_window,
    sample_tickers,
    stock_instrument,
)
from iip.dal.models import FetchResult
from iip.db.repository import Repository
from iip.jobs.tasks import fetch_start, ingest_prices
from iip.jobs.watchlist import Watchlist

log = logging.getLogger(__name__)

MODEL = HISTORICAL_MODEL
VERSION = "1.0"
MEMBERSHIP_FILE = "sp500_membri.csv"
ETF_FILE = HISTORICAL_ETF_FILE
# Simboli Tiingo al mese che il comando si concede in tutto (il piano gratuito ne ha 500):
# ne restano liberi 20 di margine, oltre a quelli della watchlist.
TIINGO_MONTHLY_LIMIT = 480
# I bilanci devono arrivare almeno a un anno prima dell'ingresso nell'indice e
# continuare fino all'uscita (un bilancio annuale copre l'anno che finisce).
FACTS_LEAD = timedelta(days=400)
CHECKPOINT_EVERY = 25


class TiingoLike(Protocol):
    def meta(self, symbol: str) -> dict[str, Any] | None: ...


class SecFactsLike(Protocol):
    def company_facts(self, entity_id: str) -> FetchResult: ...


class SecListingsLike(Protocol):
    def ticker_ciks(self) -> dict[str, str]: ...

    def cik_lookup_text(self) -> str: ...


def save_plan(repo: Repository, plan: HistoricalPlan, started: datetime, now: datetime) -> int:
    counts: dict[str, int] = {}
    for s in plan.stocks:
        counts[s.status] = counts.get(s.status, 0) + 1
    return repo.save_calc_run(
        MODEL,
        VERSION,
        {"campione": len(plan.stocks), "dal": plan.since.isoformat()},
        {"tickers": [s.ticker for s in plan.stocks], "etf": plan.etfs},
        {"piano": plan.model_dump(mode="json"), "stati": counts},
        started,
        now,
    )


def watchlist_tiingo_symbols(wl: Watchlist) -> int:
    return sum(1 for i in wl.instruments if "tiingo" in i.sources)


def facts_cover(stored: tuple[date | None, date | None], window: tuple[date, date]) -> bool:
    first, last = stored
    if first is None or last is None:
        return False
    start, end = window
    return first <= start and last >= end - FACTS_LEAD


class HistoricalDownloader:
    def __init__(
        self,
        repo: Repository,
        wl: Watchlist,
        price_adapters: dict[str, Provider],
        sec: SecFactsLike,
        listings: SecListingsLike,
        now: Callable[[], datetime],
        tiingo_limit: int = TIINGO_MONTHLY_LIMIT,
        log_line: Callable[[str], None] = log.info,
    ):
        self.repo = repo
        self.wl = wl
        self.prices = price_adapters
        self.sec = sec
        self.listings = listings
        self.now = now
        self.tiingo_limit = tiingo_limit
        self.say = log_line
        self._lookup: dict[str, set[str]] | None = None
        self._ticker_ciks: dict[str, str] | None = None

    # --- conteggio Tiingo -------------------------------------------------------------
    def _budget_left(self, plan: HistoricalPlan) -> int:
        if "tiingo" not in self.prices:
            return 0
        used = len(plan.tiingo_symbols) + watchlist_tiingo_symbols(self.wl)
        return self.tiingo_limit - used

    def _use_tiingo(self, plan: HistoricalPlan, symbol: str) -> bool:
        """True se si puo' chiedere ``symbol`` a Tiingo questo mese (e lo conta)."""
        if symbol in plan.tiingo_symbols:
            return True
        if self._budget_left(plan) <= 0:
            return False
        plan.tiingo_symbols.append(symbol)
        return True

    # --- CIK ----------------------------------------------------------------------------
    def _current_cik(self, sid: str) -> str | None:
        if self._ticker_ciks is None:
            self._ticker_ciks = self.listings.ticker_ciks()
        return self._ticker_ciks.get(sid.upper())

    def _ciks_by_name(self, name: str) -> list[str]:
        if self._lookup is None:
            self.say("scarico l'elenco completo delle societa' SEC (nome -> CIK)...")
            self._lookup = parse_cik_lookup(self.listings.cik_lookup_text())
        return sorted(self._lookup.get(name_key(name), set()))

    def _facts_for(self, cik: str, window: tuple[date, date]) -> bool:
        stored = self.repo.subject_period_range(cik)
        if stored[0] is None:
            try:
                res = self.sec.company_facts(cik)
            except ProviderError as exc:
                self.say(f"  {cik}: bilanci non scaricati ({exc})")
                return False
            self.repo.add_facts(res.facts)
            self.repo.quarantine(res.quarantined)
            stored = self.repo.subject_period_range(cik)
        return facts_cover(stored, window)

    # --- un titolo ----------------------------------------------------------------------
    def _resolve(self, s: HistoricalStock, plan: HistoricalPlan, today: date) -> None:
        # i prezzi devono arrivare fino a oggi, o fino all'ultima data dell'elenco se e' piu'
        # vecchia: un titolo comprato dopo quella data non e' "senza prezzi"
        until = min(today, plan.known_until) if plan.known_until else today
        window = required_window(s.periods, plan.since, until)
        if s.listed is None or (s.cik is None and s.listed):
            cik = self._current_cik(s.id)
            s.listed = cik is not None
            if cik is not None:
                s.cik = cik
                s.sources = {"tiingo": s.id, "yfinance": s.id}
        if not s.listed and not s.sources:
            symbol = s.id
            if not self._use_tiingo(plan, symbol):
                s.note = "limite mensile di Tiingo raggiunto: riprova il mese prossimo"
                return
            try:
                meta = self.prices["tiingo"].meta(symbol)  # type: ignore[attr-defined]
            except ProviderError as exc:
                s.note = f"Tiingo: {exc}"
                return
            if meta is None:
                s.status, s.note = "senza_prezzi", "Tiingo non conosce il ticker"
                return
            s.name = str(meta.get("name") or "")
            s.sources = {"tiingo": symbol}
        # prezzi
        sources = dict(s.sources)
        if "tiingo" in sources and not self._use_tiingo(plan, sources["tiingo"]):
            if not s.listed:
                s.note = "limite mensile di Tiingo raggiunto: riprova il mese prossimo"
                return
            sources.pop("tiingo")  # quotato: basta Yahoo, Tiingo al prossimo giro
        item = stock_instrument(s.model_copy(update={"sources": sources}))
        years = today.year - plan.since.year + 1
        start = fetch_start(self.repo.bar_date_range(s.id), today, years)
        start = max(start, plan.since - timedelta(days=400))  # un anno prima per i calcoli
        if start <= today:
            ingest_prices(self.repo, item, self.prices, start, today, self.now)
        stored = self.repo.bar_date_range(s.id)
        if not covers(stored, window):
            s.status = "senza_prezzi"
            found = f"{stored[0]} - {stored[1]}" if stored[0] else "nessuno"
            s.note = (
                f"i prezzi trovati ({found}) non coprono il periodo nell'indice "
                f"({window[0]} - {window[1]})"
            )
            return
        # bilanci
        if s.listed and s.cik:
            candidates = [s.cik]
        elif s.cik:
            candidates = [s.cik]
        else:
            candidates = self._ciks_by_name(s.name or "")
        if not candidates:
            s.status, s.note = "senza_cik", f"nessuna societa' SEC con il nome {s.name!r}"
            return
        for cik in candidates:
            if self._facts_for(cik, window):
                s.cik = cik
                s.status, s.note = "pronto", None
                return
        s.status = "senza_bilanci"
        s.note = f"nessun bilancio XBRL che copra {window[0]} - {window[1]} ({candidates})"

    def run(
        self,
        membership: Path,
        etf_path: Path,
        sample: int = DEFAULT_SAMPLE,
        since: date = DEFAULT_SINCE,
        retry: bool = False,
        checkpoint: Callable[[], None] | None = None,
    ) -> dict[str, Any]:
        started = self.now()
        today = started.date()
        ms = load_membership(membership)
        by = intervals_by_ticker(ms)
        plan = load_plan(self.repo) or HistoricalPlan(since=since)
        plan.since = since
        plan.known_until = last_known_date(ms)
        month = today.strftime("%Y-%m")
        if plan.tiingo_month != month:
            plan.tiingo_month, plan.tiingo_symbols = month, []
        old = {s.ticker: s for s in plan.stocks}
        wl_ids = {i.id for i in self.wl.instruments}
        stocks: list[HistoricalStock] = []
        for t in sample_tickers(ms, sample, since):
            s = old.get(t) or HistoricalStock(ticker=t, id=instrument_id(t))
            s.periods = [p for p in by[t] if p.overlaps(since)]
            stocks.append(s)
        plan.stocks = stocks
        done = 0
        for n, s in enumerate(stocks, 1):
            if s.id in wl_ids:
                s.status, s.note = "watchlist", None
                continue
            final = s.status in ("senza_cik", "senza_bilanci") or (
                s.status == "senza_prezzi" and not s.listed
            )
            if final and not retry:
                continue
            try:
                self._resolve(s, plan, today)
            except ProviderError as exc:  # un titolo non ferma gli altri
                s.note = f"errore della fonte: {exc}"
            done += 1
            self.say(f"[{n}/{len(stocks)}] {s.id}: {s.status}" + (f" ({s.note})" if s.note else ""))
            if checkpoint is not None and done % CHECKPOINT_EVERY == 0:
                save_plan(self.repo, plan, started, self.now())
                checkpoint()
        etfs = load_etfs(etf_path)
        plan.etfs = self._etfs(etfs, plan, today, wl_ids)
        run_id = save_plan(self.repo, plan, started, self.now())
        if checkpoint is not None:
            checkpoint()
        return summary(plan, run_id, self._budget_left(plan))

    def _etfs(
        self, etfs: list[HistoricalEtf], plan: HistoricalPlan, today: date, wl_ids: set[str]
    ) -> list[str]:
        years = today.year - plan.since.year + 1
        out: list[str] = []
        for e in etfs:
            if e.id in wl_ids:
                continue  # gia' nella watchlist
            item = etf_instrument(e)
            start = fetch_start(self.repo.bar_date_range(e.id), today, years)
            if start <= today:
                try:
                    ingest_prices(self.repo, item, self.prices, start, today, self.now)
                except ProviderError as exc:
                    self.say(f"ETF {e.id}: {exc}")
            if self.repo.bar_date_range(e.id)[0] is not None:
                out.append(e.id)
            else:
                self.say(f"ETF {e.id}: nessun prezzo")
        return out


def summary(plan: HistoricalPlan, run_id: int | None, budget_left: int) -> dict[str, Any]:
    counts: dict[str, int] = {}
    for s in plan.stocks:
        counts[s.status] = counts.get(s.status, 0) + 1
    return {
        "calc_run_id": run_id,
        "titoli": len(plan.stocks),
        "stati": counts,
        "etf_con_prezzi": len(plan.etfs),
        "tiingo_mese": plan.tiingo_month,
        "tiingo_simboli_usati": len(plan.tiingo_symbols),
        "tiingo_rimasti": max(budget_left, 0),
        "da_rifare": [s.id for s in plan.stocks if s.status == "da_fare"],
        "motivi": {
            s.id: s.note or "nessun motivo registrato"
            for s in plan.stocks
            if s.status not in ("pronto", "watchlist")
        },
    }


def format_summary(out: dict[str, Any]) -> str:
    labels = {
        "pronto": "pronti (prezzi e bilanci)",
        "watchlist": "gia' nella watchlist",
        "da_fare": "da fare (limite Tiingo o errore: rilancia)",
        "senza_prezzi": "senza prezzi gratuiti",
        "senza_cik": "senza societa' SEC trovata",
        "senza_bilanci": "senza bilanci XBRL del periodo",
    }
    lines = [f"Universo storico: {out['titoli']} titoli del campione"]
    for k, label in labels.items():
        if out["stati"].get(k):
            lines.append(f"  {label}: {out['stati'][k]}")
    lines.append(f"ETF con prezzi: {out['etf_con_prezzi']}")
    lines.append(
        f"Tiingo {out['tiingo_mese']}: {out['tiingo_simboli_usati']} simboli usati da questo "
        f"comando, ancora disponibili {out['tiingo_rimasti']}"
    )
    if out.get("motivi"):
        lines.append("Titoli non usabili e perche':")
        lines += [f"  {k}: {v}" for k, v in sorted(out["motivi"].items())]
    if out["da_rifare"]:
        lines.append("Rilancia il comando (anche il mese prossimo) per i titoli da fare.")
    return "\n".join(lines)
