"""API FastAPI, versione 1 (Fase 2): dati, valutazioni e analisi AI per l'interfaccia web.

Raggiungibile solo dal computer locale (docker-compose pubblica 127.0.0.1). Le valutazioni
lanciate da qui sono le stesse di ``iip valuta``/``iip multipli`` e restano in calc_run.
"""

from __future__ import annotations

import threading
from collections.abc import Callable, Iterator
from datetime import UTC, date, datetime
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Any

from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, Query
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from iip.ai import decision_ai, news_ai
from iip.ai.analyst import BudgetExceededError, month_start, run_analysis
from iip.ai.client import AnthropicClient, LlmClient
from iip.ai.llm import AnthropicStructured, StructuredClient
from iip.analysis import (
    absence,
    ai_numbers,
    ai_usage,
    alerts,
    analogs,
    bonds,
    breadth,
    broker_import,
    calibration,
    cb_liquidity,
    compare,
    constituents,
    crash_plan,
    decision,
    dividends,
    earnings_quality,
    earnings_season,
    emergency,
    first_run,
    goals,
    inflation,
    insider,
    liquidity,
    look_through,
    news,
    news_impact,
    news_moves,
    operational,
    paper,
    pay,
    peers,
    portfolio,
    quarantine,
    quarter,
    quarter_report,
    recession,
    red_flags,
    regimes,
    reports,
    risk_premium,
    risks,
    scenario,
    screen_question,
    seasonality,
    segments,
    sensitivity,
    short_interest,
    side_by_side,
    strategy_library,
    tax,
    today,
    ucits,
    weekly_report,
    what_if,
    why_moved,
    year_end,
)
from iip.analysis import arena as arena_analysis
from iip.analysis import estimates as estimates_report
from iip.analysis import masters as masters_analysis
from iip.analysis import modes as modes_analysis
from iip.analysis.backtest import MODEL, run_backtest, strategies_catalog
from iip.analysis.intraday import IntradayService
from iip.analysis.screener import MODEL as SCREEN_MODEL
from iip.analysis.screener import fields_catalog, run_screener
from iip.config import Settings
from iip.core import chart_notes
from iip.core.chart_notes import load_notes as load_chart_notes
from iip.core.labels import load_labels, save_labels
from iip.core.labels import summary as labels_summary
from iip.core.labels import with_item as labels_with_item
from iip.core.ucits_catalog import UcitsEtf, load_ucits_catalog, with_ucits
from iip.core.watchlist import (
    WatchedInstrument,
    Watchlist,
    load_additions,
    load_watchlist,
    save_additions,
)
from iip.dal.adapters import (
    ecb_fx,
    ecb_yc,
    esef,
    esma_firds,
    finnhub,
    fred,
    sec_edgar,
    sec_filings,
    sec_listings,
    stooq,
    tiingo,
    yahoo,
    yahoo_news,
)
from iip.dal.adapters.yahoo_intraday import IntradayRange, YahooIntradayAdapter
from iip.dal.contracts import ProviderError, ProviderInfo
from iip.dal.historical_universe import (
    HistoricalEtf,
    HistoricalStock,
    etf_instrument,
    load_etfs,
    stock_instrument,
)
from iip.db.repository import Repository
from iip.db.schema import AiAnalysisRow, AiRatingRow, CalcRun
from iip.engines import search as search_engine
from iip.engines.backtest.study import StudySpec
from iip.engines.decision.operational import Answers
from iip.engines.goals.emergency import EmergencyInput
from iip.engines.goals.montecarlo import GoalSpec
from iip.engines.goals.pac import PacSpec
from iip.engines.modes.profile import Mode, Profile
from iip.engines.portfolio.scenario import Shocks as ScenarioShocks
from iip.engines.portfolio.spec import PortfolioSpec
from iip.engines.screener.spec import ScreenSpec

DISCLAIMER = (
    "Strumento di ricerca e supporto alle decisioni. Non costituisce consulenza "
    "finanziaria e non garantisce rendimenti."
)
app = FastAPI(title="Investment Intelligence Platform", version="0.2.0", description=DISCLAIMER)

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
    sec_filings.INFO,
    finnhub.INFO,
    yahoo_news.INFO,
]


# --- dipendenze (sostituibili nei test) --------------------------------------------------


def now() -> datetime:
    return datetime.now(UTC)


@lru_cache
def get_settings() -> Settings:
    return Settings()


@lru_cache
def _engine(url: str) -> Engine:
    return create_engine(url, pool_pre_ping=True)


def get_session(settings: Annotated[Settings, Depends(get_settings)]) -> Iterator[Session]:
    with sessionmaker(_engine(settings.database_url))() as session, session.begin():
        yield session


def get_watchlist(settings: Annotated[Settings, Depends(get_settings)]) -> Watchlist:
    path = Path(settings.watchlist_path)
    if not path.exists():
        raise HTTPException(503, f"watchlist non trovata: {path}")
    return load_watchlist(path)


def get_llm(settings: Annotated[Settings, Depends(get_settings)]) -> LlmClient:
    if not settings.anthropic_api_key:
        raise HTTPException(
            503, "AI non configurata: inserire IIP_ANTHROPIC_API_KEY nel file .env e riavviare"
        )
    return AnthropicClient(
        settings.anthropic_api_key, settings.ai_model, settings.ai_effort, settings.ai_max_tokens
    )


def get_structured(settings: Annotated[Settings, Depends(get_settings)]) -> StructuredClient:
    if not settings.anthropic_api_key:
        raise HTTPException(
            503, "AI non configurata: inserire IIP_ANTHROPIC_API_KEY nel file .env e riavviare"
        )
    return AnthropicStructured(settings.anthropic_api_key)


def get_optional_structured(
    settings: Annotated[Settings, Depends(get_settings)],
) -> StructuredClient | None:
    """Come ``get_structured``, ma senza chiave restituisce None (il report va comunque)."""
    return AnthropicStructured(settings.anthropic_api_key) if settings.anthropic_api_key else None


SessionDep = Annotated[Session, Depends(get_session)]
SettingsDep = Annotated[Settings, Depends(get_settings)]
StructuredDep = Annotated[StructuredClient, Depends(get_structured)]
WatchlistDep = Annotated[Watchlist, Depends(get_watchlist)]
AsOf = Annotated[date | None, Query(description="Solo dati noti entro questa data (AAAA-MM-GG)")]


def browse_watchlist(session: Session, settings: Settings, wl: Watchlist) -> Watchlist:
    """Watchlist piu' tutti i titoli e gli ETF dell'universo storico (ADR 0034): per aprire
    la pagina di qualunque strumento con dati salvati, anche fuori dalla watchlist. Serve
    solo alle letture e ai calcoli su richiesta di un titolo, mai ai lavori su tutta la
    watchlist (decisioni, screener, taratura)."""
    plan = calibration.load_historical_plan(Repository(session))
    have = {i.id for i in wl.instruments}
    extra: list[WatchedInstrument] = []
    for st in plan.stocks if plan else []:
        if st.id not in have and st.sources:
            extra.append(stock_instrument(st))
            have.add(st.id)
    for e in _historical_etfs(settings):
        if e.id not in have:
            extra.append(etf_instrument(e))
            have.add(e.id)
    out = wl.model_copy(update={"instruments": [*wl.instruments, *extra]})
    return with_ucits(out, _ucits_etfs(settings))


def get_browse_watchlist(session: SessionDep, settings: SettingsDep, wl: WatchlistDep) -> Watchlist:
    return browse_watchlist(session, settings, wl)


BrowseDep = Annotated[Watchlist, Depends(get_browse_watchlist)]


@lru_cache(maxsize=1)
def get_intraday() -> IntradayService:
    return IntradayService(YahooIntradayAdapter(), lambda: now())


IntradayDep = Annotated[IntradayService, Depends(get_intraday)]


def _as_of(d: date | None) -> datetime:
    return reports.end_of_day(d, now)


# --- stato e catalogo --------------------------------------------------------------------


@app.get("/api/v1/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/v1/sources")
def sources() -> list[ProviderInfo]:
    """Fonti note alla piattaforma con livello, licenza e limiti dichiarati."""
    return CATALOG


@app.get("/api/v1/watchlist")
def watchlist(wl: WatchlistDep, settings: SettingsDep) -> list[dict[str, Any]]:
    """Titoli seguiti; 'valutabile' indica se c'e' l'emittente per bilanci e DCF. 'tipo':
    titolo (con emittente), indice (usato come riferimento: beta dei titoli o confronto della
    simulazione) oppure etf (gli altri)."""
    bench: dict[str, int] = {}
    for i in wl.instruments:
        if i.subject and i.benchmark:
            bench[i.benchmark] = bench.get(i.benchmark, 0) + 1
    hist_etfs = _historical_etfs(settings)
    names = {e.id: e.nome for e in _ucits_etfs(settings)}
    names |= {e.id: e.nome for e in hist_etfs} | calibration.REFERENCES | calibration.CORE_ETFS
    index_etfs = {e.id for e in hist_etfs if _etf_kind(e) == "indice"}

    def kind(i: WatchedInstrument) -> str:
        if i.subject:
            return "titolo"
        if i.id in bench or i.id in calibration.REFERENCES or i.id in index_etfs:
            return "indice"
        return "etf"

    added = {i.id for i in load_additions(Path(settings.watchlist_path))}
    return [
        {
            "id": i.id,
            "aggiunto": i.id in added,
            "currency": i.currency,
            "sources": list(i.sources),
            "subject": i.subject,
            "benchmark": i.benchmark,
            "peers": i.peers,
            "valutabile": i.subject is not None,
            "tipo": kind(i),
            "nome": names.get(i.id),
            "settore": i.sector,
            "paese": i.exposure_country(),
            "titoli_collegati": bench.get(i.id, 0),
            "in_modello_etf": i.id in calibration.CORE_ETFS,
        }
        for i in wl.instruments
    ]


@app.get("/api/v1/index/sp500")
def index_sp500(
    settings: SettingsDep,
    wl: WatchlistDep,
    browse: BrowseDep,
    anni: Annotated[int, Query(ge=1, le=30)] = 5,
) -> dict[str, Any]:
    """Costituenti dell'S&P 500 con ingressi e uscite (ADR 0133)."""
    names = _sec_ticker_names(settings)
    storico = Path(settings.watchlist_path).parent / "storico"
    try:
        return constituents.view(storico, wl, browse, names, now().date(), anni)
    except FileNotFoundError as exc:
        raise HTTPException(404, "file storico dei membri non trovato") from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.get("/api/v1/historical-universe")
def historical_universe(session: SessionDep, settings: SettingsDep) -> dict[str, Any]:
    """Universo storico della taratura (ADR 0032): i titoli del campione con il loro stato e
    gli ETF dell'elenco. Vuoto finche' non si esegue ``iip universo-storico``."""
    plan = calibration.load_historical_plan(Repository(session))
    folder = Path(settings.watchlist_path).parent / "storico"
    try:
        etfs = load_etfs(folder / calibration.HISTORICAL_ETF_FILE)
    except FileNotFoundError:
        etfs = []
    downloaded = set(plan.etfs) if plan else set()
    return {
        "pronto": plan is not None,
        "dal": plan.since.isoformat() if plan else None,
        "elenco_aggiornato_al": plan.known_until.isoformat() if plan and plan.known_until else None,
        "titoli": [
            {
                "id": st.id,
                "stato": st.status,
                "quotato": st.listed,
                "nome": st.name,
                "cik": st.cik,
                "fonti": st.sources,
                "periodi": [
                    {"dal": p.start.isoformat(), "al": p.end.isoformat() if p.end else None}
                    for p in st.periods
                ],
                "nota": st.note,
            }
            for st in (plan.stocks if plan else [])
        ],
        "etf": [
            {"id": e.id, "nome": e.nome, "categoria": e.categoria, "prezzi": e.id in downloaded}
            for e in etfs
        ],
    }


# --- elenco generale e aggiunte alla watchlist (ADR 0034) --------------------------------

# Categorie degli ETF dell'universo storico che seguono un indice di mercato ampio: nella
# pagina stanno tra gli indici (es. VTI, DIA, MDY), gli altri tra gli ETF.
INDEX_CATEGORIES = {"Azioni USA", "Mondo"}


def _etf_kind(e: HistoricalEtf) -> str:
    return "indice" if e.categoria in INDEX_CATEGORIES else "etf"


def _historical_etfs(settings: Settings) -> list[HistoricalEtf]:
    folder = Path(settings.watchlist_path).parent / "storico"
    try:
        return load_etfs(folder / calibration.HISTORICAL_ETF_FILE)
    except FileNotFoundError:
        return []


def _ucits_etfs(settings: Settings) -> list[UcitsEtf]:
    """I 100 ETF europei scelti (ADR 0151)."""
    return load_ucits_catalog(Path(settings.watchlist_path).parent).etf


def _general_sources(
    session: Session, settings: Settings
) -> tuple[list[HistoricalStock], list[HistoricalEtf], set[str]]:
    plan = calibration.load_historical_plan(Repository(session))
    etfs = _historical_etfs(settings)
    return (plan.stocks if plan else []), etfs, set(plan.etfs) if plan else set()


def _stock_blocker(st: HistoricalStock) -> str | None:
    """Motivo per cui un titolo dell'universo storico non si puo' seguire ogni notte."""
    if st.listed is False:
        return "non piu' quotato"
    return None


# Nomi delle societa' dall'elenco SEC corrente (una richiesta al giorno, tenuta in memoria):
# l'universo storico salva il nome solo dei titoli non piu' quotati.
_SEC_NAMES: dict[str, Any] = {"at": None, "names": {}}
_SEC_NAMES_TTL_S = 24 * 3600
_SEC_NAMES_RETRY_S = 3600


def _sec_names(settings: Settings) -> dict[str, str]:
    if "@" not in settings.sec_user_agent:
        return {}
    t = now()
    at = _SEC_NAMES["at"]
    names: dict[str, str] = _SEC_NAMES["names"]
    ttl = _SEC_NAMES_TTL_S if names else _SEC_NAMES_RETRY_S
    if at is not None and (t - at).total_seconds() < ttl:
        return names
    try:
        names = sec_listings.SecListingsAdapter(settings.sec_user_agent).cik_names()
    except (ProviderError, ValueError, OSError):
        names = {}
    _SEC_NAMES.update(at=t, names=names)
    return names


_SEC_TICKERS: dict[str, Any] = {"at": None, "names": {}}


def _sec_ticker_names(settings: Settings) -> dict[str, str]:
    """Nome della societa' per ticker (elenco SEC corrente, una volta al giorno)."""
    if "@" not in settings.sec_user_agent:
        return {}
    t = now()
    at, names = _SEC_TICKERS["at"], _SEC_TICKERS["names"]
    ttl = _SEC_NAMES_TTL_S if names else _SEC_NAMES_RETRY_S
    if at is not None and (t - at).total_seconds() < ttl:
        return dict(names)
    try:
        ciks = sec_listings.SecListingsAdapter(settings.sec_user_agent).ticker_ciks()
        by_cik = _sec_names(settings)
        names = {tk: by_cik[c] for tk, c in ciks.items() if c in by_cik}
    except (ProviderError, ValueError, OSError):
        names = {}
    _SEC_TICKERS.update(at=t, names=names)
    return dict(names)


def _general_rows(
    session: Session,
    settings: Settings,
    wl: Watchlist,
    last_day: Callable[[str], date | None],
    only: str | None = None,
) -> list[dict[str, Any]]:
    """Righe dell'elenco generale (tutte, o solo lo strumento ``only``)."""
    stocks, etfs, with_prices = _general_sources(session, settings)
    sec = _sec_names(settings)
    names = {s.id: s.name or (sec.get(s.cik) if s.cik else None) for s in stocks}
    rows: list[dict[str, Any]] = []
    have: set[str] = set()

    def day(iid: str) -> str | None:
        d = last_day(iid)
        return d.isoformat() if d else None

    by_id = {i.id: i for i in wl.instruments}
    for w in watchlist(wl, settings):
        have.add(w["id"])
        if only is not None and w["id"] != only:
            continue
        item = by_id[w["id"]]
        cik = item.sec_cik or item.subject or ""
        rows.append(
            {
                "id": w["id"],
                "nome": w["nome"] or names.get(w["id"]) or sec.get(cik),
                "tipo": w["tipo"],
                "gruppo": w["settore"] or w["paese"],
                "origine": "watchlist",
                "in_watchlist": True,
                "aggiunto": w["aggiunto"],
                "aggiungibile": False,
                "motivo": None,
                "valuta": w["currency"],
                "dati_al": day(w["id"]),
                "nota": None,
                "valutabile": w["valutabile"],
                "concorrenti": w["peers"],
                "isin": item.isin,
                "simboli": sorted(set(item.sources.values())),
            }
        )
    for st in sorted(stocks, key=lambda x: x.id):
        if st.id in have:
            continue
        have.add(st.id)
        if only is not None and st.id != only:
            continue
        reason = _stock_blocker(st)
        rows.append(
            {
                "id": st.id,
                "nome": names.get(st.id),
                "tipo": "titolo",
                "gruppo": "S&P 500 (universo storico)",
                "origine": "universo_storico",
                "in_watchlist": False,
                "aggiunto": False,
                "aggiungibile": reason is None,
                "motivo": reason,
                "valuta": "USD",
                "dati_al": day(st.id),
                "nota": st.note,
                "stato": st.status,
                "valutabile": st.cik is not None,
                "concorrenti": [],
                "isin": None,
                "simboli": sorted(set(st.sources.values())),
            }
        )
    for e in etfs:
        if e.id in have:
            continue
        have.add(e.id)
        if only is not None and e.id != only:
            continue
        rows.append(
            {
                "id": e.id,
                "nome": e.nome,
                "tipo": _etf_kind(e),
                "gruppo": e.categoria,
                "origine": "universo_storico",
                "in_watchlist": False,
                "aggiunto": False,
                "aggiungibile": True,
                "motivo": None,
                "valuta": "USD",
                "dati_al": day(e.id),
                "nota": None if e.id in with_prices else "prezzi non ancora scaricati",
                "valutabile": False,
                "concorrenti": [],
                "isin": None,
                "simboli": [],
            }
        )
    for u in _ucits_etfs(settings):
        if u.id in have:
            continue
        have.add(u.id)
        if only is not None and u.id != only:
            continue
        rows.append(
            {
                "id": u.id,
                "nome": u.nome,
                "tipo": "etf",
                "gruppo": f"ETF europei: {u.categoria}",
                "origine": "etf_europei",
                "in_watchlist": False,
                "aggiunto": False,
                "aggiungibile": True,
                "motivo": None,
                "valuta": u.valuta,
                "dati_al": day(u.id),
                "nota": None if last_day(u.id) else "prezzi non ancora scaricati",
                "valutabile": False,
                "concorrenti": [],
                "isin": u.isin,
                "simboli": sorted({x for x in (u.yahoo, u.borsa_italiana, u.xetra) if x}),
            }
        )
    return rows


@app.get("/api/v1/general-list")
def general_list(session: SessionDep, settings: SettingsDep, wl: WatchlistDep) -> dict[str, Any]:
    """Tutti i titoli, gli ETF e gli indici noti alla piattaforma: la watchlist, i titoli e
    gli ETF dell'universo storico. 'in_watchlist' dice se sono gia' seguiti ogni notte,
    'aggiunto' se li ha aggiunti l'utente (si possono togliere), 'aggiungibile' se si possono
    aggiungere (con 'motivo' quando no). 'dati_al' e' l'ultimo giorno di prezzi salvato:
    se c'e', la pagina dello strumento si puo' aprire anche fuori dalla watchlist."""
    last = Repository(session).last_bar_dates()
    tags = load_labels(Path(settings.watchlist_path))
    rows = _general_rows(session, settings, wl, last.get)
    for r in rows:
        r["etichette"] = tags.get(r["id"], [])
    return {"strumenti": rows}


@app.get("/api/v1/search")
def quick_search(
    session: SessionDep,
    settings: SettingsDep,
    wl: WatchlistDep,
    q: Annotated[str, Query(max_length=60)] = "",
    limite: Annotated[int, Query(ge=1, le=50)] = search_engine.MAX_RESULTS,
) -> dict[str, Any]:
    """Ricerca rapida per nome, ticker o ISIN tra tutti gli strumenti noti (ADR 0096): la
    watchlist e l'universo storico. Ogni risultato ha 'dati_al' (se c'e', la pagina dello
    strumento si apre) e 'punteggio' (0 = ticker o ISIN identico)."""
    if not search_engine.normalize(q):
        return {"q": q, "risultati": []}
    last = Repository(session).last_bar_dates()
    rows = _general_rows(session, settings, wl, last.get)
    return {"q": q, "risultati": search_engine.search(q, rows, limite)}


@app.get("/api/v1/instruments/{instrument}/info")
def instrument_info(
    instrument: str, session: SessionDep, settings: SettingsDep, wl: WatchlistDep
) -> dict[str, Any]:
    """Scheda di uno strumento dell'elenco generale: nome, tipo, se e' nella watchlist."""
    repo = Repository(session)
    rows = _general_rows(
        session, settings, wl, lambda iid: repo.bar_date_range(iid)[1], only=instrument
    )
    if not rows:
        raise HTTPException(404, f"{instrument} non e' tra gli strumenti noti")
    return rows[0]


@app.get("/api/v1/labels")
def labels_list(settings: SettingsDep) -> dict[str, Any]:
    """Etichette personali (liste come "dividendi", "da studiare", "Europa", ADR 0097): ogni
    etichetta con i suoi strumenti, e per ogni strumento le sue etichette."""
    tags = load_labels(Path(settings.watchlist_path))
    return {"etichette": labels_summary(tags), "strumenti": tags}


class LabelsRequest(BaseModel):
    etichette: list[str] = Field(default_factory=list, max_length=50)


@app.put("/api/v1/labels/{instrument}")
def labels_set(
    instrument: str,
    req: LabelsRequest,
    session: SessionDep,
    settings: SettingsDep,
    wl: WatchlistDep,
) -> dict[str, Any]:
    """Sostituisce le etichette di uno strumento noto (lista vuota = le toglie tutte)."""
    iid = instrument.strip().upper()
    if not _general_rows(session, settings, wl, lambda _: None, only=iid):
        raise HTTPException(404, f"{iid} non e' tra gli strumenti noti")
    path = Path(settings.watchlist_path)
    try:
        tags = labels_with_item(load_labels(path), iid, req.etichette)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    try:
        save_labels(path, tags)
    except OSError as exc:
        raise HTTPException(503, f"non riesco a scrivere {path.parent}") from exc
    return {"id": iid, "etichette": tags.get(iid, [])}


class AddRequest(BaseModel):
    id: str


def _addition_for(
    iid: str,
    stocks: list[HistoricalStock],
    etfs: list[HistoricalEtf],
    ucits: list[UcitsEtf],
) -> WatchedInstrument:
    st = next((s for s in stocks if s.id == iid), None)
    if st is not None:
        reason = _stock_blocker(st)
        if reason:
            raise HTTPException(422, f"{iid}: {reason}, non si puo' seguire ogni notte")
        # Solo Yahoo per i prezzi notturni: Tiingo gratuito ha un tetto di simboli al mese,
        # gia' usato dall'universo storico (ADR 0032).
        item = stock_instrument(st)
        return item.model_copy(update={"sources": {"yfinance": st.sources.get("yfinance", iid)}})
    e = next((x for x in etfs if x.id == iid), None)
    if e is not None:
        return etf_instrument(e)
    u = next((x for x in ucits if x.id == iid), None)
    if u is not None:
        return u.instrument()
    raise HTTPException(404, f"{iid} non e' nell'elenco generale")


@app.post("/api/v1/watchlist/aggiunti")
def add_to_watchlist(
    req: AddRequest, session: SessionDep, settings: SettingsDep, wl: WatchlistDep
) -> dict[str, Any]:
    """Aggiunge alla watchlist un titolo o un ETF dell'elenco generale: da quella sera gli
    aggiornamenti notturni ne scaricano prezzi (Yahoo) e bilanci (SEC), e ha la sua pagina."""
    iid = req.id.strip().upper()
    if wl.instrument(iid) is not None:
        raise HTTPException(409, f"{iid} e' gia' nella watchlist")
    stocks, etfs, _ = _general_sources(session, settings)
    item = _addition_for(iid, stocks, etfs, _ucits_etfs(settings))
    path = Path(settings.watchlist_path)
    try:
        save_additions(path, [*load_additions(path), item])
    except OSError as exc:
        raise HTTPException(
            503, f"non riesco a scrivere {path.parent}: la cartella config e' in sola lettura?"
        ) from exc
    return {"id": iid, "aggiunto": True}


@app.delete("/api/v1/watchlist/aggiunti/{instrument}")
def remove_from_watchlist(instrument: str, settings: SettingsDep) -> dict[str, Any]:
    """Toglie un titolo aggiunto dall'utente (quelli di config/watchlist.json restano). I
    dati gia' scaricati restano nel database."""
    path = Path(settings.watchlist_path)
    items = load_additions(path)
    keep = [i for i in items if i.id != instrument]
    if len(keep) == len(items):
        raise HTTPException(404, f"{instrument} non e' tra i titoli aggiunti")
    try:
        save_additions(path, keep)
    except OSError as exc:
        raise HTTPException(503, f"non riesco a scrivere {path.parent}") from exc
    return {"id": instrument, "aggiunto": False}


# --- dati e calcoli per titolo ----------------------------------------------------------


@app.get("/api/v1/instruments/{instrument}/prices")
def prices(
    instrument: str,
    session: SessionDep,
    wl: BrowseDep,
    as_of: AsOf = None,
    days: Annotated[int, Query(ge=5, le=36600)] = 730,
) -> dict[str, Any]:
    return reports.price_history(session, wl, instrument, _as_of(as_of), days)


@app.get("/api/v1/instruments/{instrument}/intraday")
def intraday_prices(
    instrument: str,
    wl: BrowseDep,
    service: IntradayDep,
    periodo: Annotated[IntradayRange, Query()] = IntradayRange.DAY,
) -> dict[str, Any]:
    """Prezzi di 1 giorno, 1 settimana o tutta la storia scaricati ora da Yahoo e non
    salvati (ADR 0136): solo per il grafico."""
    try:
        return service.chart(wl, instrument, periodo)
    except KeyError as exc:
        raise HTTPException(404, f"{instrument} non e' tra gli strumenti con una pagina") from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except ProviderError as exc:
        raise HTTPException(503, f"prezzi da Yahoo non disponibili: {exc}") from exc


def _note_target(instrument: str, wl: Watchlist) -> str:
    if wl.instrument(instrument) is None:
        raise HTTPException(404, f"{instrument} non e' tra gli strumenti con una pagina")
    return instrument


@app.get("/api/v1/instruments/{instrument}/chart-notes")
def chart_notes_list(instrument: str, settings: SettingsDep, wl: BrowseDep) -> dict[str, Any]:
    """Note personali sul grafico dei prezzi (ADR 0098), in ordine di data."""
    iid = _note_target(instrument, wl)
    items = load_chart_notes(Path(settings.watchlist_path)).get(iid, [])
    items = sorted(items, key=lambda n: (n.data, n.creata))
    return {"id": iid, "note": [n.model_dump(mode="json") for n in items]}


class ChartNoteRequest(BaseModel):
    data: date
    testo: str = Field(min_length=1, max_length=chart_notes.MAX_TEXT)
    prezzo: float | None = Field(default=None, gt=0)


@app.post("/api/v1/instruments/{instrument}/chart-notes")
def chart_notes_add(
    instrument: str, req: ChartNoteRequest, settings: SettingsDep, wl: BrowseDep
) -> dict[str, Any]:
    """Aggiunge una nota personale (data, prezzo facoltativo, testo) al grafico."""
    iid = _note_target(instrument, wl)
    path = Path(settings.watchlist_path)
    try:
        notes, note = chart_notes.add(
            load_chart_notes(path), iid, req.data, req.testo, req.prezzo, now()
        )
    except (ValueError, ValidationError) as exc:
        raise HTTPException(422, str(exc)) from exc
    try:
        chart_notes.save_notes(path, notes)
    except OSError as exc:
        raise HTTPException(503, f"non riesco a scrivere {path.parent}") from exc
    return note.model_dump(mode="json")


@app.delete("/api/v1/instruments/{instrument}/chart-notes/{note_id}")
def chart_notes_delete(
    instrument: str, note_id: str, settings: SettingsDep, wl: BrowseDep
) -> dict[str, Any]:
    iid = _note_target(instrument, wl)
    path = Path(settings.watchlist_path)
    try:
        notes = chart_notes.remove(load_chart_notes(path), iid, note_id)
    except KeyError as exc:
        raise HTTPException(404, f"nota {note_id} non trovata") from exc
    try:
        chart_notes.save_notes(path, notes)
    except OSError as exc:
        raise HTTPException(503, f"non riesco a scrivere {path.parent}") from exc
    return {"id": note_id, "tolta": True}


@app.get("/api/v1/instruments/{instrument}/earnings-quality")
def instrument_earnings_quality(
    instrument: str, session: SessionDep, wl: BrowseDep, as_of: AsOf = None
) -> dict[str, Any]:
    """Qualita' dei bilanci (ADR 0123): Piotroski, Sloan e Beneish anno per anno."""
    try:
        return earnings_quality.view(Repository(session), wl, instrument, _as_of(as_of))
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc


@app.get("/api/v1/instruments/{instrument}/seasonality")
def instrument_seasonality(
    instrument: str,
    session: SessionDep,
    wl: BrowseDep,
    as_of: AsOf = None,
    anni: Annotated[int, Query(ge=5, le=40)] = 30,
) -> dict[str, Any]:
    """Stagionalita' (ADR 0124): mesi migliori e peggiori e "sell in May", con test corretti
    per le prove multiple."""
    try:
        return seasonality.view(Repository(session), wl, instrument, _as_of(as_of), anni)
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.get("/api/v1/instruments/{instrument}/analogs")
def instrument_analogs(
    instrument: str,
    session: SessionDep,
    wl: WatchlistDep,
    browse: BrowseDep,
    as_of: AsOf = None,
    mesi: Annotated[int, Query(ge=6, le=60)] = 24,
    dopo: Annotated[int, Query(ge=1, le=36)] = 12,
    correlazione: Annotated[float, Query(ge=0.0, le=0.99)] = 0.7,
    esteso: bool = False,
) -> dict[str, Any]:
    """Analoghi storici (ADR 0127): i periodi passati con un percorso di prezzo simile agli
    ultimi ``mesi`` e cosa e' successo nei ``dopo`` mesi seguenti, contro la base.
    ``esteso`` cerca anche nell'universo storico (piu' lento)."""
    universe = browse if esteso else wl
    if universe.instrument(instrument) is None and browse.instrument(instrument) is not None:
        item = browse.instrument(instrument)
        universe = universe.model_copy(update={"instruments": [item, *universe.instruments]})
    try:
        return analogs.view(
            Repository(session), universe, instrument, _as_of(as_of), mesi, dopo, correlazione
        )
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.get("/api/v1/instruments/{instrument}/quarter-report")
def instrument_quarter_report(
    instrument: str, session: SessionDep, wl: BrowseDep, as_of: AsOf = None
) -> dict[str, Any]:
    """Ultimo trimestre contro lo stesso dell'anno prima, dai depositi (ADR 0129)."""
    try:
        return quarter_report.view(Repository(session), wl, instrument, _as_of(as_of))
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.post("/api/v1/instruments/{instrument}/quarter-report/explain")
def instrument_quarter_report_explain(
    instrument: str, session: SessionDep, settings: SettingsDep, wl: BrowseDep, llm: StructuredDep
) -> dict[str, Any]:
    """Riassunto trimestrale di Claude Haiku sugli stessi numeri (ADR 0129)."""
    try:
        return quarter_report.explain(Repository(session), llm, settings, wl, instrument, now)
    except (BudgetExceededError, LookupError, ValueError) as exc:
        raise _ai_errors(exc) from exc


@app.get("/api/v1/instruments/{instrument}/short-interest")
def instrument_short_interest(
    instrument: str, session: SessionDep, wl: BrowseDep, as_of: AsOf = None
) -> dict[str, Any]:
    """Posizioni corte (ADR 0134): ultima rilevazione, variazione e livello."""
    try:
        return short_interest.view(Repository(session), wl, instrument, _as_of(as_of))
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc


@app.get("/api/v1/instruments/{instrument}/insider")
def instrument_insider(
    instrument: str,
    session: SessionDep,
    wl: BrowseDep,
    as_of: AsOf = None,
    mesi: Annotated[int, Query(ge=1, le=36)] = 12,
) -> dict[str, Any]:
    """Operazioni degli insider (ADR 0125): acquisti e vendite sul mercato, grappoli di
    acquisti, ultime operazioni."""
    try:
        return insider.view(Repository(session), wl, instrument, _as_of(as_of), mesi)
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc


@app.get("/api/v1/instruments/{instrument}/red-flags")
def instrument_red_flags(
    instrument: str,
    session: SessionDep,
    wl: BrowseDep,
    as_of: AsOf = None,
    anni: Annotated[int, Query(ge=1, le=25)] = 10,
) -> dict[str, Any]:
    """Campanelli d'allarme nei depositi SEC (ADR 0067): ritardi, riesposizioni, revisore."""
    try:
        return red_flags.red_flags_view(Repository(session), wl, instrument, _as_of(as_of), anni)
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc


@app.get("/api/v1/instruments/{instrument}/peers")
def instrument_peers(
    instrument: str, session: SessionDep, wl: BrowseDep, as_of: AsOf = None
) -> dict[str, Any]:
    """Concorrenti automatici per settore SIC e dimensione (ADR 0073)."""
    try:
        return peers.suggest(Repository(session), wl, instrument, _as_of(as_of))
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc


@app.get("/api/v1/instruments/{instrument}/risks")
def instrument_risks(
    instrument: str, session: SessionDep, wl: BrowseDep, as_of: AsOf = None
) -> dict[str, Any]:
    """Nuovi rischi nel 10-K rispetto all'anno prima (ADR 0072)."""
    try:
        return risks.risks_view(Repository(session), wl, instrument, _as_of(as_of))
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc


@app.get("/api/v1/instruments/{instrument}/pay")
def instrument_pay(
    instrument: str, session: SessionDep, wl: BrowseDep, as_of: AsOf = None
) -> dict[str, Any]:
    """Compensi del capo azienda contro rendimento per l'azionista (ADR 0074)."""
    try:
        return pay.pay_view(Repository(session), wl, instrument, _as_of(as_of))
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc


@app.get("/api/v1/instruments/{instrument}/why-moved")
def instrument_why_moved(
    instrument: str, session: SessionDep, wl: BrowseDep, as_of: AsOf = None
) -> dict[str, Any]:
    """Movimento diviso in mercato, settore e titolo (ADR 0082)."""
    try:
        return why_moved.view(Repository(session), wl, instrument, _as_of(as_of))
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc


class WhyMovedRequest(BaseModel):
    giorni: int = 5


@app.post("/api/v1/instruments/{instrument}/why-moved/explain")
def instrument_why_moved_explain(
    instrument: str,
    body: WhyMovedRequest,
    session: SessionDep,
    settings: SettingsDep,
    wl: BrowseDep,
    llm: StructuredDep,
) -> dict[str, Any]:
    """Due righe di Claude Haiku sul movimento gia' scomposto (ADR 0082)."""
    try:
        return why_moved.explain(
            Repository(session), llm, wl, settings, instrument, body.giorni, now
        )
    except (BudgetExceededError, LookupError, ValueError) as exc:
        raise _ai_errors(exc) from exc


@app.get("/api/v1/what-if")
def what_if_view(
    session: SessionDep,
    wl: BrowseDep,
    id: Annotated[str, Query(min_length=1, max_length=20)],
    dal: date,
    importo: Annotated[float, Query(gt=0, le=10_000_000)] = 10_000.0,
    confronto: Annotated[str | None, Query(max_length=20)] = "SPY",
    commissione: Annotated[float, Query(ge=0, le=1_000)] = 0.0,
) -> dict[str, Any]:
    """E se avessi... (ADR 0122): quanto varrebbe oggi ``importo`` euro investiti in ``id`` dal
    giorno ``dal``, al netto di commissioni, bollo e imposte, accanto al riferimento."""
    try:
        return what_if.view(
            Repository(session), wl, id, dal, importo, confronto or None, commissione, now()
        )
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.get("/api/v1/bond-calc")
def bond_calc(
    session: SessionDep,
    prezzo: Annotated[float, Query(gt=0, le=1_000)],
    cedola: Annotated[float, Query(ge=0, le=0.5)],
    scadenza: date,
    acquisto: date | None = None,
    frequenza: Annotated[int, Query(ge=1, le=12)] = 2,
    aliquota: Annotated[float, Query(ge=0, le=0.5)] = 0.125,
    deposito: Annotated[float | None, Query(ge=0, le=0.5)] = None,
) -> dict[str, Any]:
    """Calcolatore BTP (ADR 0126): rendimento lordo e netto, duration, rischio tasso,
    spread stimato sulla curva BCE AAA e confronto con un conto deposito."""
    t = now()
    try:
        return bonds.view(
            Repository(session), prezzo, cedola, scadenza, acquisto or t.date(),
            frequenza, aliquota, deposito, t,
        )  # fmt: skip
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.get("/api/v1/first-run")
def first_run_guide(session: SessionDep, settings: SettingsDep, wl: WatchlistDep) -> dict[str, Any]:
    """Guida al primo avvio (ADR 0099): passi di configurazione fatti e mancanti, con le
    istruzioni per Windows. Dice solo se una chiave c'e', mai il suo valore."""
    return first_run.view(Repository(session), wl, settings, now().date())


@app.get("/api/v1/today")
def today_view(session: SessionDep, settings: SettingsDep, wl: WatchlistDep) -> dict[str, Any]:
    """Cosa e' cambiato da ieri: prezzi, schede, avvisi, notizie (ADR 0094)."""
    return today.view(Repository(session), wl, settings, now())


class AbsenceRequest(BaseModel):
    dal: datetime


@app.get("/api/v1/absence")
def absence_view(
    dal: datetime, session: SessionDep, settings: SettingsDep, wl: WatchlistDep
) -> dict[str, Any]:
    """Cosa e' cambiato dalla tua ultima visita (ADR 0083)."""
    try:
        return absence.view(Repository(session), wl, settings, _aware(dal), now())
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.post("/api/v1/absence/explain")
def absence_explain(
    body: AbsenceRequest,
    session: SessionDep,
    settings: SettingsDep,
    wl: WatchlistDep,
    llm: StructuredDep,
) -> dict[str, Any]:
    """Poche frasi di Claude Haiku su cosa e' cambiato (ADR 0083)."""
    try:
        return absence.explain(Repository(session), llm, wl, settings, _aware(body.dal), now)
    except (BudgetExceededError, LookupError, ValueError) as exc:
        raise _ai_errors(exc) from exc


@app.get("/api/v1/quarantine")
def quarantine_view(session: SessionDep) -> dict[str, Any]:
    """Dati in quarantena non ancora decisi, raggruppati (ADR 0086)."""
    return quarantine.view(Repository(session))


class QuarantineRequest(BaseModel):
    chiave: str
    azione: str


@app.post("/api/v1/quarantine/resolve")
def quarantine_resolve(body: QuarantineRequest, session: SessionDep) -> dict[str, Any]:
    """Scarta o accetta in blocco un gruppo della quarantena (ADR 0086)."""
    try:
        out = quarantine.resolve(Repository(session), body.chiave, body.azione, now())
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return out


@app.get("/api/v1/side-by-side")
def side_by_side_view(
    ids: str, session: SessionDep, wl: BrowseDep, as_of: AsOf = None
) -> dict[str, Any]:
    """Da 2 a 4 titoli o ETF affiancati sugli stessi indicatori (ADR 0095); ids separati da
    virgole."""
    try:
        return side_by_side.view(Repository(session), wl, ids.split(","), _as_of(as_of))
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


class CompareRequest(BaseModel):
    a: str
    b: str


@app.get("/api/v1/compare")
def compare_view(a: str, b: str, session: SessionDep) -> dict[str, Any]:
    """Due schede decisionali voce per voce (ADR 0084)."""
    try:
        return compare.view(Repository(session), a, b)
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.post("/api/v1/compare/explain")
def compare_explain(
    body: CompareRequest, session: SessionDep, settings: SettingsDep, llm: StructuredDep
) -> dict[str, Any]:
    """Confronto ragionato di Claude sugli stessi numeri (ADR 0084)."""
    try:
        return compare.explain(Repository(session), llm, settings, body.a, body.b, now)
    except (BudgetExceededError, LookupError, ValueError) as exc:
        raise _ai_errors(exc) from exc


def _aware(t: datetime) -> datetime:
    return t if t.tzinfo else t.replace(tzinfo=UTC)


@app.get("/api/v1/instruments/{instrument}/segments")
def instrument_segments(
    instrument: str, session: SessionDep, wl: BrowseDep, as_of: AsOf = None
) -> dict[str, Any]:
    """Crescita per segmento dai bilanci SEC (ADR 0069)."""
    try:
        return segments.segments_view(Repository(session), wl, instrument, _as_of(as_of))
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc


@app.get("/api/v1/instruments/{instrument}/liquidity")
def instrument_liquidity(
    instrument: str,
    session: SessionDep,
    settings: SettingsDep,
    wl: BrowseDep,
    as_of: AsOf = None,
    importo_eur: Annotated[float | None, Query(gt=0)] = None,
) -> dict[str, Any]:
    """Liquidita' del titolo (ADR 0061): giorni per vendere la posizione e spread stimato."""
    try:
        return liquidity.liquidity_view(
            Repository(session), wl, instrument, _as_of(as_of), settings, importo_eur
        )
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.get("/api/v1/sensitivities")
def sensitivities(
    session: SessionDep,
    settings: SettingsDep,
    wl: BrowseDep,
    as_of: AsOf = None,
    titoli: Annotated[str | None, Query()] = None,
) -> dict[str, Any]:
    """Sensibilita' a mercato, tassi, petrolio e dollaro (ADR 0062); ``titoli`` separati da
    virgola, altrimenti tutti i titoli della watchlist."""
    ids = [t.strip() for t in titoli.split(",") if t.strip()] if titoli else None
    try:
        return sensitivity.sensitivity_view(Repository(session), wl, _as_of(as_of), settings, ids)
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc


@app.get("/api/v1/instruments/{instrument}/news")
def instrument_news(
    instrument: str,
    session: SessionDep,
    wl: BrowseDep,
    as_of: AsOf = None,
    days: Annotated[int, Query(ge=1, le=3650)] = 90,
) -> dict[str, Any]:
    """Notizie del titolo (ADR 0035): storie senza doppioni, argomento ufficiale, seduta in
    cui il prezzo puo' reagire. Solo notizie note alla data."""
    try:
        return news.news_view(Repository(session), wl, instrument, _as_of(as_of), days)
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc


@app.get("/api/v1/instruments/{instrument}/news-impact")
def instrument_news_impact(
    instrument: str,
    session: SessionDep,
    wl: WatchlistDep,
    as_of: AsOf = None,
    years: Annotated[int, Query(ge=2, le=20)] = 10,
) -> dict[str, Any]:
    """Quanto i comunicati ufficiali muovono il prezzo del titolo (studio degli eventi,
    ADR 0036), per tipo di comunicato, con i soli dati noti alla data."""
    try:
        return news_impact.impact_report(Repository(session), wl, instrument, _as_of(as_of), years)
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, f"misura non disponibile: {exc}") from exc


@app.get("/api/v1/instruments/{instrument}/news-moves")
def instrument_news_moves(
    instrument: str,
    session: SessionDep,
    wl: WatchlistDep,
    as_of: AsOf = None,
    days: Annotated[int, Query(ge=7, le=365)] = 90,
) -> dict[str, Any]:
    """Prossimi risultati e sedute con movimento anomalo, con le notizie (ADR 0052)."""
    try:
        return news_moves.news_moves(Repository(session), wl, instrument, _as_of(as_of), days)
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, f"misura non disponibile: {exc}") from exc


@app.get("/api/v1/news/feed")
def news_feed(
    session: SessionDep,
    wl: WatchlistDep,
    as_of: AsOf = None,
    days: Annotated[int, Query(ge=1, le=60)] = 7,
) -> dict[str, Any]:
    """Notizie della watchlist: risultati in arrivo, ultimo movimento e notizie rilevanti."""
    return news_moves.news_feed(Repository(session), wl, _as_of(as_of), days)


@app.get("/api/v1/news/impact")
def news_impact_overview(
    session: SessionDep,
    wl: WatchlistDep,
    as_of: AsOf = None,
    years: Annotated[int, Query(ge=2, le=20)] = 10,
) -> dict[str, Any]:
    """Tutti i titoli insieme: peso di ogni tipo di comunicato e riga per titolo."""
    return news_impact.impact_overview(
        Repository(session), wl, _as_of(as_of), now, years, save=False
    )


@app.get("/api/v1/news/status")
def news_status(
    session: SessionDep, wl: WatchlistDep, settings: Annotated[Settings, Depends(get_settings)]
) -> dict[str, Any]:
    """Archivio delle notizie: quante per titolo e fonte, la prima e l'ultima; e la
    classificazione AI del mese (ADR 0038)."""
    repo = Repository(session)
    out = news.news_status(repo, wl)
    out["classificazione_ai"] = news_ai.labels_status(repo, settings, now())
    return out


@app.get("/api/v1/instruments/{instrument}/series")
def series(
    instrument: str,
    session: SessionDep,
    wl: BrowseDep,
    as_of: AsOf = None,
    years: Annotated[int, Query(ge=1, le=30)] = 5,
    eur: bool = False,
) -> dict[str, Any]:
    """Rendimenti totali as-of, buchi, qualita', capitalizzazione e TTM."""
    try:
        return reports.series(session, wl, instrument, _as_of(as_of), years, eur)
    except ValueError as exc:
        raise HTTPException(422, f"serie non disponibile: {exc}") from exc


@app.get("/api/v1/instruments/{instrument}/technical")
def technical(
    instrument: str,
    session: SessionDep,
    wl: BrowseDep,
    as_of: AsOf = None,
    years: Annotated[int, Query(ge=1, le=60)] = 3,
) -> dict[str, Any]:
    """Indicatori tecnici (Wilder, Appel, Bollinger, Lane, Granville) con i dati noti."""
    try:
        return reports.technical(session, wl, instrument, _as_of(as_of), years)
    except ValueError as exc:
        raise HTTPException(422, f"analisi tecnica non disponibile: {exc}") from exc


@app.get("/api/v1/instruments/{instrument}/statistics")
def statistics(
    instrument: str,
    session: SessionDep,
    wl: BrowseDep,
    as_of: AsOf = None,
    years: Annotated[int, Query(ge=1, le=30)] = 5,
) -> dict[str, Any]:
    """Misure con intervalli di confidenza e regressioni a fattori, con i dati noti."""
    try:
        return reports.statistics(session, wl, instrument, _as_of(as_of), years)
    except ValueError as exc:
        raise HTTPException(422, f"statistiche non disponibili: {exc}") from exc


@app.get("/api/v1/factor-scores")
def factor_scores(session: SessionDep, wl: WatchlistDep, as_of: AsOf = None) -> dict[str, Any]:
    """Punteggi fattoriali trasversali dei titoli della watchlist."""
    return reports.scores(session, wl, _as_of(as_of))


def _subject(wl: Watchlist, instrument: str) -> str:
    item = wl.instrument(instrument)
    if item is None:
        raise HTTPException(404, f"{instrument} non e' tra gli strumenti noti")
    if not item.subject:
        raise HTTPException(422, f"{instrument}: manca 'subject' (CIK o LEI) nella watchlist")
    return item.subject


@app.get("/api/v1/instruments/{instrument}/estimates")
def analyst_estimates(
    instrument: str, session: SessionDep, wl: BrowseDep, as_of: AsOf = None
) -> dict[str, Any]:
    """Stime degli analisti da Yahoo (stima di terzi, non verificata; ADR 0040)."""
    _subject(wl, instrument)
    return estimates_report.estimates(session, instrument, _as_of(as_of))


@app.get("/api/v1/instruments/{instrument}/fundamentals")
def fundamentals(
    instrument: str, session: SessionDep, wl: BrowseDep, as_of: AsOf = None
) -> dict[str, Any]:
    return reports.fundamentals(session, _subject(wl, instrument), _as_of(as_of))


@app.post("/api/v1/instruments/{instrument}/valuation")
def valuation(
    instrument: str,
    session: SessionDep,
    wl: BrowseDep,
    settings: SettingsDep,
    as_of: AsOf = None,
    erp: Annotated[
        float | None,
        Query(ge=0.02, le=0.10, description="Premio per il rischio azionario (es. 0.045)"),
    ] = None,
) -> dict[str, Any]:
    """Esegue e registra una valutazione DCF/WACC/DDM con i dati noti alla data."""
    _subject(wl, instrument)
    premium = erp if erp is not None else settings.equity_risk_premium
    try:
        return reports.valuation(session, wl, instrument, _as_of(as_of), premium, now)
    except ValueError as exc:
        raise HTTPException(422, f"valutazione non possibile: {exc}") from exc


@app.post("/api/v1/instruments/{instrument}/multiples")
def multiples(
    instrument: str, session: SessionDep, wl: BrowseDep, as_of: AsOf = None
) -> dict[str, Any]:
    try:
        return reports.comparables(session, wl, instrument, _as_of(as_of), now)
    except ValueError as exc:
        raise HTTPException(422, f"confronto non possibile: {exc}") from exc


# --- backtest ------------------------------------------------------------------------------


class BacktestRequest(BaseModel):
    specifica: dict[str, Any]
    apri_cassaforte: bool = False


@app.get("/api/v1/backtest/strategies")
def backtest_strategies() -> list[dict[str, Any]]:
    return strategies_catalog()


@app.post("/api/v1/backtest")
def backtest(
    req: BacktestRequest, session: SessionDep, wl: WatchlistDep, as_of: AsOf = None
) -> dict[str, Any]:
    """Esegue e registra un backtest (lo stesso di ``iip backtest``)."""
    try:
        spec = StudySpec.model_validate(req.specifica)
    except ValidationError as exc:
        raise HTTPException(422, f"strategia non valida: {exc}") from exc
    try:
        return run_backtest(Repository(session), wl, spec, _as_of(as_of), now, req.apri_cassaforte)
    except ValueError as exc:
        raise HTTPException(422, f"backtest non possibile: {exc}") from exc


@app.get("/api/v1/backtest")
def backtests(
    session: SessionDep, limit: Annotated[int, Query(ge=1, le=200)] = 50
) -> list[dict[str, Any]]:
    """Backtest registrati, dal piu' recente, con i numeri principali."""
    out = []
    for r in Repository(session).calc_runs(limit, MODEL):
        o = r.output or {}
        dev = (o.get("development") or {}).get("summary") or {}
        out.append(
            {
                "id": r.id,
                "nome": (r.params or {}).get("nome"),
                "strategia": o.get("strategy"),
                "eseguito_il": r.started_at.isoformat(),
                "as_of": (r.params or {}).get("as_of"),
                "configurazioni": (r.params or {}).get("configurazioni"),
                "cassaforte_aperta": (o.get("cassaforte") or {}).get("aperta"),
                "sharpe_sviluppo": dev.get("sharpe_annual"),
                "sharpe_deflazionato": (o.get("deflated") or {}).get("probability"),
            }
        )
    return out


@app.get("/api/v1/backtest/{run_id}")
def backtest_run(run_id: int, session: SessionDep) -> dict[str, Any]:
    r = Repository(session).calc_run(run_id)
    if r is None or r.model_name != MODEL:
        raise HTTPException(404, f"backtest {run_id} inesistente")
    return (r.output or {}) | {"calc_run_id": r.id, "specifica": (r.params or {}).get("specifica")}


# --- screener ------------------------------------------------------------------------------


class ScreenRequest(BaseModel):
    specifica: dict[str, Any]


@app.get("/api/v1/screener/fields")
def screener_fields() -> list[dict[str, str]]:
    return fields_catalog()


@app.post("/api/v1/screener")
def screener(
    req: ScreenRequest, session: SessionDep, wl: WatchlistDep, as_of: AsOf = None
) -> dict[str, Any]:
    """Esegue e registra uno screen (lo stesso di ``iip screener``)."""
    try:
        spec = ScreenSpec.model_validate(req.specifica)
    except ValidationError as exc:
        raise HTTPException(422, f"screen non valido: {exc}") from exc
    try:
        return run_screener(Repository(session), wl, spec, _as_of(as_of), now)
    except ValueError as exc:
        raise HTTPException(422, f"screener non possibile: {exc}") from exc


class ScreenQuestion(BaseModel):
    domanda: str


@app.post("/api/v1/screener/question")
def screener_question(
    body: ScreenQuestion, session: SessionDep, settings: SettingsDep, llm: StructuredDep
) -> dict[str, Any]:
    """Domanda in italiano tradotta in uno screen (ADR 0128): restituisce la specifica da
    controllare ed eseguire, non i risultati."""
    try:
        return screen_question.translate(Repository(session), llm, settings, body.domanda, now)
    except (BudgetExceededError, LookupError, ValueError) as exc:
        raise _ai_errors(exc) from exc


@app.get("/api/v1/screener/{run_id}")
def screener_run(run_id: int, session: SessionDep) -> dict[str, Any]:
    r = Repository(session).calc_run(run_id)
    if r is None or r.model_name != SCREEN_MODEL:
        raise HTTPException(404, f"screen {run_id} inesistente")
    return (r.output or {}) | {"calc_run_id": r.id, "specifica": (r.params or {}).get("specifica")}


# --- schede decisionali (Fase 5.1, ADR 0025) ------------------------------------------------


@app.get("/api/v1/decisions")
def decisions(session: SessionDep, as_of: AsOf = None) -> dict[str, Any]:
    """Ultima scheda salvata di ogni titolo (calcolate ogni notte o con il ricalcolo)."""
    return decision.latest_cards(
        Repository(session), reports.end_of_day(as_of, now) if as_of else None
    )


class DecisionRequest(BaseModel):
    titoli: list[str] | None = None


@app.post("/api/v1/decisions")
def decisions_run(
    req: DecisionRequest,
    session: SessionDep,
    wl: WatchlistDep,
    settings: SettingsDep,
    as_of: AsOf = None,
) -> dict[str, Any]:
    """Ricalcola le schede (le stesse di ``iip decisione``) e salva quelle cambiate."""
    try:
        return decision.run_decisions(
            Repository(session),
            wl,
            _as_of(as_of),
            now,
            settings.equity_risk_premium,
            req.titoli or None,
        )
    except ValueError as exc:
        raise HTTPException(422, f"scheda non possibile: {exc}") from exc


@app.get("/api/v1/instruments/{instrument}/decision-history")
def decision_history(instrument: str, session: SessionDep) -> dict[str, Any]:
    """Schede salvate del titolo e scomposizione dei cambi del valore Base."""
    return decision.card_history(Repository(session), instrument)


# --- portafoglio simulato e diario (Fase 5.4, ADR 0028) ---------------------------------


@app.get("/api/v1/paper")
def paper_portfolio(
    session: SessionDep, wl: WatchlistDep, settings: SettingsDep, as_of: AsOf = None
) -> dict[str, Any]:
    """Portafoglio simulato ricostruito dagli ordini: posizioni, valore, benchmark, rischio."""
    return paper.paper_state(Repository(session), wl, _as_of(as_of), settings)


class PaperOrderRequest(BaseModel):
    titolo: str
    lato: str  # compra / vendi
    importo_eur: float | None = None
    tutto: bool = False
    nota: str = ""


@app.post("/api/v1/paper/orders")
def paper_order(req: PaperOrderRequest, session: SessionDep, wl: WatchlistDep) -> dict[str, Any]:
    """Nuovo ordine simulato: si esegue all'apertura della seduta successiva."""
    try:
        oid = paper.place_order(
            Repository(session), wl, req.titolo, req.lato, now, req.importo_eur, req.tutto,
            req.nota,
        )  # fmt: skip
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return {"id": oid}


@app.post("/api/v1/paper/orders/{order_id}/cancel")
def paper_cancel(
    order_id: int, session: SessionDep, wl: WatchlistDep, settings: SettingsDep
) -> dict[str, Any]:
    """Annulla un ordine ancora in attesa."""
    try:
        oid = paper.cancel_order(Repository(session), wl, order_id, now(), settings, now)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return {"id": oid}


@app.get("/api/v1/journal")
def journal(
    session: SessionDep, wl: WatchlistDep, settings: SettingsDep, as_of: AsOf = None
) -> dict[str, Any]:
    """Diario delle decisioni con correzioni e revisioni a 3, 6 e 12 mesi."""
    return paper.journal_view(Repository(session), wl, _as_of(as_of), settings)


@app.get("/api/v1/journal/patterns")
def journal_patterns(
    session: SessionDep, wl: WatchlistDep, settings: SettingsDep, as_of: AsOf = None
) -> dict[str, Any]:
    """Errori ricorrenti dalle decisioni del diario (ADR 0054)."""
    return paper.journal_patterns(Repository(session), wl, _as_of(as_of), settings)


@app.get("/api/v1/journal/quarter")
def journal_quarter(
    session: SessionDep,
    wl: WatchlistDep,
    settings: SettingsDep,
    anno: int | None = None,
    trimestre: int | None = None,
) -> dict[str, Any]:
    """Bilancio di un trimestre: portafoglio simulato e decisioni del diario (ADR 0085)."""
    try:
        return quarter.view(Repository(session), wl, settings, now(), anno, trimestre)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


class QuarterRequest(BaseModel):
    anno: int | None = None
    trimestre: int | None = None


@app.post("/api/v1/journal/quarter/explain")
def journal_quarter_explain(
    body: QuarterRequest,
    session: SessionDep,
    wl: WatchlistDep,
    settings: SettingsDep,
    llm: StructuredDep,
) -> dict[str, Any]:
    """Claude rilegge il trimestre sui numeri gia' calcolati (ADR 0085)."""
    try:
        return quarter.explain(
            Repository(session), llm, wl, settings, now, body.anno, body.trimestre
        )
    except (BudgetExceededError, LookupError, ValueError) as exc:
        raise _ai_errors(exc) from exc


class JournalRequest(BaseModel):
    titolo: str
    azione: str  # compro / non_compro / vendo / aspetto
    tesi: str = ""
    uscita: str = ""
    nota: str = ""
    checklist_id: int | None = None
    ordine_simulato_eur: float | None = None  # con "compro": anche l'acquisto simulato
    vendi_simulato: bool = False  # con "vendo": vende tutto nel simulato
    # condizioni misurabili della tesi (ADR 0053): [{"metric", "op", "threshold"}]
    condizioni: list[dict[str, Any]] | None = None


@app.post("/api/v1/journal")
def journal_add(
    req: JournalRequest, session: SessionDep, wl: WatchlistDep, settings: SettingsDep
) -> dict[str, Any]:
    try:
        return paper.add_decision(
            Repository(session), wl, req.titolo, req.azione, now, req.tesi, req.uscita,
            req.nota, req.checklist_id, req.ordine_simulato_eur, req.vendi_simulato,
            req.condizioni, settings.cooling_off_hours,
        )  # fmt: skip
    except (ValueError, ValidationError) as exc:
        raise HTTPException(422, str(exc)) from exc


@app.post("/api/v1/journal/waits/{wait_id}/confirm")
def journal_wait_confirm(wait_id: int, session: SessionDep, wl: WatchlistDep) -> dict[str, Any]:
    """Finito il periodo di riflessione, l'acquisto fuori piano diventa decisione (ADR 0060)."""
    try:
        return paper.confirm_wait(Repository(session), wl, wait_id, now)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


class CancelWaitRequest(BaseModel):
    nota: str = ""


@app.post("/api/v1/journal/waits/{wait_id}/cancel")
def journal_wait_cancel(
    wait_id: int, req: CancelWaitRequest, session: SessionDep
) -> dict[str, Any]:
    try:
        return {"id": paper.cancel_wait(Repository(session), wait_id, now, req.nota)}
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


class ReviewRequest(BaseModel):
    mesi: int
    nota: str


@app.post("/api/v1/journal/{entry_id}/review")
def journal_review(entry_id: int, req: ReviewRequest, session: SessionDep) -> dict[str, Any]:
    try:
        return {"id": paper.add_review(Repository(session), entry_id, req.mesi, req.nota, now)}
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


class CorrectionRequest(BaseModel):
    tesi: str | None = None
    uscita: str | None = None
    nota: str = ""
    condizioni: list[dict[str, Any]] | None = None  # None = non cambiate, [] = tolte


@app.post("/api/v1/journal/{entry_id}/correction")
def journal_correction(
    entry_id: int, req: CorrectionRequest, session: SessionDep
) -> dict[str, Any]:
    try:
        rid = paper.add_correction(
            Repository(session), entry_id, now, req.tesi, req.uscita, req.nota, req.condizioni
        )
    except (ValueError, ValidationError) as exc:
        raise HTTPException(422, str(exc)) from exc
    return {"id": rid}


# --- avvisi (Fase 5.3, ADR 0027) ------------------------------------------------------------


@app.get("/api/v1/alerts")
def alerts_recent(session: SessionDep, giorni: int = Query(30, ge=1, le=365)) -> dict[str, Any]:
    """Avvisi registrati negli ultimi giorni (inviati o no), dal piu' recente."""
    return alerts.recent_alerts(Repository(session), now(), giorni)


# --- watchlist operativa (Fase 5.2, ADR 0026) ----------------------------------------------


@app.get("/api/v1/operational")
def operational_watchlist(
    session: SessionDep, wl: WatchlistDep, settings: SettingsDep, as_of: AsOf = None
) -> dict[str, Any]:
    """Prezzi di ingresso (tuo e calcolato), distanza e quanto comprare, dalle ultime schede."""
    repo, t = Repository(session), _as_of(as_of)
    holdings = paper.holdings_eur(repo, wl, t, settings)
    return operational.operational_watchlist(
        repo, wl, t, operational.rules_from(settings), holdings
    )


class EntryPriceRequest(BaseModel):
    prezzo: float | None = None  # None = togli il tuo prezzo di ingresso
    nota: str = ""


@app.put("/api/v1/instruments/{instrument}/entry-price")
def entry_price(
    instrument: str, req: EntryPriceRequest, session: SessionDep, wl: WatchlistDep
) -> dict[str, Any]:
    """Scrive o toglie il tuo prezzo di ingresso (valuta di quotazione)."""
    try:
        return operational.set_entry_price(
            Repository(session), wl, instrument, req.prezzo, req.nota, now
        )
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


class BuyCheckRequest(BaseModel):
    importo_eur: float | None = None  # vuoto = importo suggerito
    gia_nel_titolo_eur: float | None = None  # vuoto = dal portafoglio simulato
    gia_nel_settore_eur: float | None = None
    risposte: Answers = Answers()
    salva: bool = False


@app.post("/api/v1/instruments/{instrument}/buy-check")
def buy_check(
    instrument: str,
    req: BuyCheckRequest,
    session: SessionDep,
    wl: WatchlistDep,
    settings: SettingsDep,
    as_of: AsOf = None,
) -> dict[str, Any]:
    """Checklist prima di un acquisto; con ``salva`` resta registrata com'e'."""
    repo, t = Repository(session), _as_of(as_of)
    try:
        return operational.buy_check(
            repo,
            wl,
            instrument,
            t,
            operational.rules_from(settings),
            req.risposte,
            now,
            req.importo_eur,
            req.gia_nel_titolo_eur,
            req.gia_nel_settore_eur,
            req.salva,
            paper.holdings_eur(repo, wl, t, settings),
        )
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.get("/api/v1/instruments/{instrument}/buy-checks")
def buy_checks(instrument: str, session: SessionDep) -> list[dict[str, Any]]:
    """Checklist salvate del titolo, dalla piu' recente."""
    return operational.buy_check_history(Repository(session), instrument)


# --- portafogli (Fase 4) -------------------------------------------------------------------


class BrokerImportRequest(BaseModel):
    testo: str = Field(min_length=1, max_length=2_000_000)


@app.post("/api/v1/broker-import")
def broker_import_view(
    req: BrokerImportRequest,
    session: SessionDep,
    settings: SettingsDep,
    wl: WatchlistDep,
    browse: BrowseDep,
) -> dict[str, Any]:
    """Legge il CSV delle operazioni del broker (generico o Degiro, ADR 0121) e restituisce le
    posizioni con il costo medio ponderato, collegate agli strumenti noti. Non salva nulla."""
    last = Repository(session).last_bar_dates()
    known = _general_rows(session, settings, wl, last.get)
    try:
        return broker_import.view(session, browse, known, req.testo, now())
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


class LookThroughPosition(BaseModel):
    id: str = Field(min_length=1, max_length=20)
    valore: float = Field(ge=0, le=1e9)
    composizione_csv: str | None = Field(None, max_length=3_000_000)


class LookThroughRequest(BaseModel):
    posizioni: list[LookThroughPosition]


@app.post("/api/v1/look-through")
def portfolio_look_through(body: LookThroughRequest, wl: WatchlistDep) -> dict[str, Any]:
    """Look-through (ADR 0135): titoli, settori e paesi sommando posizioni dirette e
    contenuto degli ETF dai file di composizione caricati. Nulla viene salvato."""
    try:
        return look_through.view(wl, [p.model_dump() for p in body.posizioni])
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


class PortfolioRequest(BaseModel):
    specifica: dict[str, Any]


@app.post("/api/v1/portfolio")
def portfolio_run(
    req: PortfolioRequest, session: SessionDep, wl: WatchlistDep, as_of: AsOf = None
) -> dict[str, Any]:
    """Ricostruisce e registra un portafoglio (lo stesso di ``iip portafoglio``)."""
    try:
        spec = PortfolioSpec.model_validate(req.specifica)
    except ValidationError as exc:
        raise HTTPException(422, f"portafoglio non valido: {exc}") from exc
    try:
        return portfolio.run(Repository(session), wl, spec, _as_of(as_of), now)
    except ValueError as exc:
        raise HTTPException(422, f"portafoglio non possibile: {exc}") from exc


@app.get("/api/v1/portfolio")
def portfolios(
    session: SessionDep, limit: Annotated[int, Query(ge=1, le=200)] = 50
) -> list[dict[str, Any]]:
    """Portafogli registrati, dal piu' recente, con i numeri principali."""
    out = []
    for r in Repository(session).calc_runs(limit, portfolio.MODEL):
        o = r.output or {}
        s = o.get("summary") or {}
        out.append(
            {
                "id": r.id,
                "nome": (r.params or {}).get("nome"),
                "eseguito_il": r.started_at.isoformat(),
                "as_of": (r.params or {}).get("as_of"),
                "dal": o.get("start"),
                "al": o.get("end"),
                "valore_finale_eur": s.get("final_value_eur"),
                "rendimento_annuo": s.get("annual_return"),
                "confidenza": o.get("confidence"),
                "var_storico": next(
                    (
                        m.get("var")
                        for m in ((o.get("risk") or {}).get("measures") or [])
                        if m.get("method") == "storico"
                    ),
                    None,
                ),
            }
        )
    return out


@app.get("/api/v1/portfolio/{run_id}")
def portfolio_saved(run_id: int, session: SessionDep) -> dict[str, Any]:
    r = Repository(session).calc_run(run_id)
    if r is None or r.model_name != portfolio.MODEL:
        raise HTTPException(404, f"portafoglio {run_id} inesistente")
    return (r.output or {}) | {"calc_run_id": r.id, "specifica": (r.params or {}).get("specifica")}


# --- storico dei calcoli -------------------------------------------------------------------


def _run_summary(r: CalcRun) -> dict[str, Any]:
    params = r.params or {}
    instrument = params.get("instrument") or (params.get("target") or {}).get("instrument")
    return {
        "id": r.id,
        "model_name": r.model_name,
        "model_version": r.model_version,
        "instrument": instrument,
        "as_of": params.get("as_of"),
        "started_at": r.started_at.isoformat(),
        "status": r.status,
    }


@app.get("/api/v1/calc-runs")
def calc_runs(
    session: SessionDep,
    limit: Annotated[int, Query(ge=1, le=500)] = 50,
    model: str | None = None,
    instrument: str | None = None,
) -> list[dict[str, Any]]:
    return [_run_summary(r) for r in Repository(session).calc_runs(limit, model, instrument)]


@app.get("/api/v1/calc-runs/{run_id}")
def calc_run(run_id: int, session: SessionDep) -> dict[str, Any]:
    r = Repository(session).calc_run(run_id)
    if r is None:
        raise HTTPException(404, f"calcolo {run_id} inesistente")
    return _run_summary(r) | {"params": r.params, "input_hash": r.input_hash, "output": r.output}


# --- AI Research Analyst -----------------------------------------------------------------


class AnalystRequest(BaseModel):
    calc_run_id: int
    comparables_run_id: int | None = None


def _analysis(row: AiAnalysisRow, full: bool) -> dict[str, Any]:
    out: dict[str, Any] = {
        "id": row.id,
        "calc_run_id": row.calc_run_id,
        "created_at": row.created_at.isoformat(),
        "model": row.model,
        "status": row.status,
        "cost_usd": float(row.cost_usd),
        "input_tokens": row.input_tokens,
        "output_tokens": row.output_tokens,
        "disclaimer": DISCLAIMER,
    }
    if full:
        out |= {"output": row.output, "validation": row.validation, "evidence": row.evidence_pack}
    return out


@app.get("/api/v1/ai/status")
def ai_status(session: SessionDep, settings: SettingsDep) -> dict[str, Any]:
    repo = Repository(session)
    start = month_start(now())
    spent = repo.ai_spend_since(start)
    return {
        "configured": bool(settings.anthropic_api_key),
        "model": settings.ai_model,
        "effort": settings.ai_effort,
        "monthly_budget_usd": settings.ai_monthly_budget_usd,
        "spent_this_month_usd": float(spent),
        "spent_by_kind_usd": {k: float(v) for k, v in repo.ai_spend_by_kind(start).items()},
        "model_routine": settings.ai_model_routine,
        "model_deep": settings.ai_model_deep,
        "weekly_comments": settings.ai_weekly_comments,
        "key_expires": settings.ai_key_expires.isoformat() if settings.ai_key_expires else None,
        "key_days_left": ai_usage.key_days_left(settings, now()),
    }


@app.get("/api/v1/ai/number-check")
def ai_number_check(session: SessionDep, as_of: AsOf = None) -> dict[str, Any]:
    """Verifica dei numeri scritti dall'AI, ultimi 90 giorni (ADR 0081)."""
    return ai_numbers.view(Repository(session), _as_of(as_of))


@app.get("/api/v1/ai/usage")
def ai_usage_view(
    session: SessionDep, settings: SettingsDep, mesi: int = Query(12, ge=1, le=36)
) -> dict[str, Any]:
    """Consumo dell'API di Claude per funzione, modello e mese (ADR 0056)."""
    return ai_usage.usage_view(Repository(session), settings, now(), mesi)


# --- AI per le decisioni (Fase 5.5, ADR 0029) -------------------------------------------


class AiCommentRequest(BaseModel):
    titolo: str
    forza: bool = False


class AiDevilRequest(BaseModel):
    titolo: str
    approfondito: bool = False


class AiTrialRequest(BaseModel):
    titoli: int = decision_ai.TRIAL_SIZE


class AiRatingRequest(BaseModel):
    voto: int
    nota: str = ""


_trial_lock = threading.Lock()
_trial_state: dict[str, Any] = {"in_corso": False, "errore": None}


def _ai_errors(exc: Exception) -> HTTPException:
    if isinstance(exc, BudgetExceededError):
        return HTTPException(402, str(exc))
    if isinstance(exc, LookupError):
        return HTTPException(404, str(exc))
    return HTTPException(422, str(exc))


class ScenarioRequest(BaseModel):
    testo: str


class ScenarioShocksRequest(BaseModel):
    mercato_pct: float | None = None
    tassi_pb: float | None = None
    petrolio_pct: float | None = None
    dollaro_pct: float | None = None


@app.post("/api/v1/scenario")
def scenario_ask(
    body: ScenarioRequest,
    session: SessionDep,
    settings: SettingsDep,
    wl: WatchlistDep,
    llm: StructuredDep,
) -> dict[str, Any]:
    """Scenario a parole (ADR 0063): Claude traduce in shock, Python calcola l'impatto."""
    try:
        return scenario.ask(Repository(session), llm, wl, settings, body.testo, now(), now)
    except (BudgetExceededError, LookupError, ValueError) as exc:
        raise _ai_errors(exc) from exc


@app.post("/api/v1/scenario/impact")
def scenario_impact(
    body: ScenarioShocksRequest, session: SessionDep, settings: SettingsDep, wl: WatchlistDep
) -> dict[str, Any]:
    """Impatto di shock scelti a mano, senza AI."""
    shocks = ScenarioShocks(**body.model_dump())
    return scenario.impact_view(Repository(session), wl, settings, now(), shocks)


@app.get("/api/v1/scenario/history")
def scenario_history(session: SessionDep) -> list[dict[str, Any]]:
    return scenario.history(Repository(session))


@app.get("/api/v1/ai/instruments/{instrument}")
def ai_for_instrument(instrument: str, session: SessionDep) -> dict[str, Any]:
    """Ultimo commento e ultimo avvocato del diavolo del titolo."""
    return decision_ai.instrument_ai(Repository(session), instrument.upper())


@app.get("/api/v1/ai/comments")
def ai_comments(
    session: SessionDep, limit: Annotated[int, Query(ge=1, le=200)] = 50
) -> list[dict[str, Any]]:
    rows = Repository(session).ai_comments(kind="commento", limit=limit)
    return [decision_ai.comment_json(r) for r in rows]


@app.post("/api/v1/ai/comment")
def ai_comment(
    body: AiCommentRequest, session: SessionDep, settings: SettingsDep, llm: StructuredDep
) -> dict[str, Any]:
    """Commento di Claude alla scheda di oggi; riusa l'ultimo se i dati non sono cambiati."""
    try:
        row, reused = decision_ai.comment_card(
            Repository(session), llm, settings, body.titolo.upper(), now, body.forza
        )
    except (BudgetExceededError, LookupError, ValueError) as exc:
        raise _ai_errors(exc) from exc
    return {**decision_ai.comment_json(row), "riusato": reused}


@app.post("/api/v1/ai/devil")
def ai_devil(
    body: AiDevilRequest, session: SessionDep, settings: SettingsDep, llm: StructuredDep
) -> dict[str, Any]:
    """Avvocato del diavolo con pre-mortem (Opus con ``approfondito``)."""
    try:
        row = decision_ai.devil_advocate(
            Repository(session), llm, settings, body.titolo.upper(), now, body.approfondito
        )
    except (BudgetExceededError, LookupError, ValueError) as exc:
        raise _ai_errors(exc) from exc
    return decision_ai.comment_json(row)


# --- PAC e obiettivi (ADR 0040) -----------------------------------------------------------


class PacRequest(BaseModel):
    titolo: str
    importo_eur: float = 200.0
    ogni_mesi: int = 1
    giorno: int = 1
    commissione_eur: float = 0.0
    commissione_pct: float = 0.0
    dal: date | None = None
    al: date | None = None
    anni_finestre: int = 5


class GoalRequest(BaseModel):
    pesi: dict[str, float]
    iniziale_eur: float = 0.0
    mensile_eur: float = 200.0
    anni: int = 20
    obiettivo_eur: float
    inflazione: float = 0.02
    costi_annui: float = 0.002
    rendimento_prudente: float = 0.05


@app.post("/api/v1/goals/pac")
def goals_pac(body: PacRequest, session: SessionDep, wl: WatchlistDep) -> dict[str, Any]:
    """PAC sullo storico di uno strumento, contro l'unica soluzione e il PAC trimestrale."""
    try:
        spec = PacSpec(
            amount_eur=body.importo_eur,
            every_months=body.ogni_mesi,
            day_of_month=body.giorno,
            fee_eur=body.commissione_eur,
            fee_pct=body.commissione_pct,
        )
        return goals.pac_history(
            Repository(session), wl, body.titolo.upper(), spec, body.dal, body.al, now(),
            body.anni_finestre,
        )  # fmt: skip
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.post("/api/v1/goals/simulate")
def goals_simulate(body: GoalRequest, session: SessionDep, wl: WatchlistDep) -> dict[str, Any]:
    """Probabilita' di raggiungere l'obiettivo (Monte Carlo a blocchi, storico e prudente)."""
    try:
        spec = GoalSpec(
            initial_eur=body.iniziale_eur,
            monthly_eur=body.mensile_eur,
            years=body.anni,
            target_eur=body.obiettivo_eur,
            inflation=body.inflazione,
            annual_costs=body.costi_annui,
            prudent_return=body.rendimento_prudente,
        )
        return goals.goal(Repository(session), wl, {k.upper(): v for k, v in body.pesi.items()},
                          spec, now())  # fmt: skip
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.get("/api/v1/year-end")
def year_end_review(
    session: SessionDep, settings: SettingsDep, wl: WatchlistDep, as_of: AsOf = None
) -> dict[str, Any]:
    """Revisione di fine anno (ADR 0065): lista guidata con le voci calcolate."""
    return year_end.review(Repository(session), wl, _as_of(as_of), settings)


class EmergencyRequest(BaseModel):
    spese_mensili_eur: float
    lavoro: str = "stabile"
    un_solo_reddito: bool = False
    persone_a_carico: int = 0
    casa_di_proprieta: bool = False
    auto: bool = False
    liquidita_eur: float = 0.0
    risparmio_mensile_eur: float = 0.0
    correzione_mesi: int = 0


class InflationRequest(BaseModel):
    pesi: dict[str, float] = Field(default_factory=dict)  # capitolo ECOICOP -> quota di spesa


@app.post("/api/v1/goals/inflation")
def goals_inflation(
    body: InflationRequest, session: SessionDep, as_of: AsOf = None
) -> dict[str, Any]:
    """Inflazione personale contro quella ufficiale (ADR 0079); i pesi non sono salvati."""
    if any(v < 0 for v in body.pesi.values()):
        raise HTTPException(422, "i pesi non possono essere negativi")
    return inflation.view(Repository(session), body.pesi, _as_of(as_of))


@app.post("/api/v1/goals/emergency")
def goals_emergency(body: EmergencyRequest, session: SessionDep) -> dict[str, Any]:
    """Fondo di emergenza (ADR 0064): mesi di spese da tenere fuori dal mercato."""
    try:
        x = EmergencyInput(
            monthly_expenses_eur=body.spese_mensili_eur,
            work=body.lavoro,
            single_income=body.un_solo_reddito,
            dependents=body.persone_a_carico,
            homeowner=body.casa_di_proprieta,
            car=body.auto,
            liquid_eur=body.liquidita_eur,
            monthly_saving_eur=body.risparmio_mensile_eur,
            extra_months=body.correzione_mesi,
        )
    except ValidationError as exc:
        raise HTTPException(422, str(exc)) from exc
    return emergency.emergency_view(Repository(session), x, now())


# --- equivalenti europei degli ETF americani (ADR 0045) ---------------------------------


@app.get("/api/v1/ucits/elenco")
def ucits_list(session: SessionDep, settings: SettingsDep, wl: WatchlistDep) -> dict[str, Any]:
    """I 100 ETF europei scelti (ADR 0151): criteri, dati di ogni fondo con giorno e fonte,
    e periodo dei prezzi gia' salvati (vuoto finche' non passa l'aggiornamento notturno)."""
    cat = load_ucits_catalog(Path(settings.watchlist_path).parent)
    repo = Repository(session)
    rows = []
    for e in cat.etf:
        first, last = repo.bar_date_range(e.id)
        rows.append(
            e.model_dump(mode="json")
            | {
                "in_watchlist": wl.instrument(e.id) is not None,
                "prezzi_dal": first.isoformat() if first else None,
                "prezzi_al": last.isoformat() if last else None,
            }
        )
    return {"criteri": cat.criteri, "etf": rows}


@app.get("/api/v1/ucits")
def ucits_equivalents(
    session: SessionDep, settings: SettingsDep, wl: WatchlistDep
) -> dict[str, Any]:
    """Per ogni ETF americano dei test l'equivalente acquistabile in Italia e la differenza
    storica di rendimento in euro."""
    folder = Path(settings.watchlist_path).parent
    return ucits.equivalents(Repository(session), wl, folder, now())


# --- modalita' guidate (ADR 0055) ------------------------------------------------------------


def _config_dir(settings: Settings) -> Path:
    return Path(settings.watchlist_path).parent


@app.get("/api/v1/strategies")
def strategies_overview(session: SessionDep, settings: SettingsDep) -> dict[str, Any]:
    """Modalita' Strategie d'investimento (ADR 0100): le schede e le loro prove."""
    return strategy_library.overview(Repository(session), _config_dir(settings))


@app.get("/api/v1/strategies/{sid}")
def strategy_detail(sid: str, session: SessionDep, settings: SettingsDep) -> dict[str, Any]:
    """Una scheda completa con il testo e le prove nella Taratura."""
    try:
        return strategy_library.detail(Repository(session), _config_dir(settings), sid)
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc


@app.get("/api/v1/modes")
def modes_overview(session: SessionDep, settings: SettingsDep) -> dict[str, Any]:
    """Le cinque modalita', i prodotti, le prove delle strategie e il profilo salvato."""
    try:
        return modes_analysis.overview(Repository(session), _config_dir(settings))
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc


@app.post("/api/v1/modes/suggest")
def modes_suggest(
    body: Profile, session: SessionDep, settings: SettingsDep, wl: WatchlistDep
) -> dict[str, Any]:
    """Dalle cinque risposte la modalita' consigliata, con il perche' e la probabilita' di
    arrivare all'obiettivo."""
    try:
        return modes_analysis.suggestion(
            Repository(session), wl, _config_dir(settings), body, now()
        )
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc


@app.put("/api/v1/modes/profile")
def modes_save(body: modes_analysis.Saved, settings: SettingsDep) -> dict[str, Any]:
    """Salva risposte, modalita' scelta e posizioni (file accanto alla watchlist)."""
    saved = modes_analysis.save_saved(_config_dir(settings), body, now)
    return saved.model_dump(mode="json")


@app.get("/api/v1/arena")
def arena_overview(
    session: SessionDep,
    settings: SettingsDep,
    wl: WatchlistDep,
    anni: Annotated[int | None, Query(ge=3, le=30)] = None,
    as_of: AsOf = None,
) -> dict[str, Any]:
    """Modalita' e strategie contro indici e gestori professionali, alle stesse regole."""
    return arena_analysis.arena(Repository(session), wl, _config_dir(settings), _as_of(as_of), anni)


@app.get("/api/v1/masters")
def masters_overview(session: SessionDep, as_of: AsOf = None) -> dict[str, Any]:
    """Copia i maestri: ultimi portafogli 13F dei grandi gestori e la lista di oggi."""
    return masters_analysis.overview(Repository(session), _as_of(as_of))


@app.get("/api/v1/modes/plan")
def modes_plan(
    session: SessionDep, settings: SettingsDep, wl: WatchlistDep, as_of: AsOf = None
) -> dict[str, Any]:
    """Cosa fare questo mese con la modalita' scelta."""
    folder = _config_dir(settings)
    saved = modes_analysis.load_saved(folder)
    if saved is None:
        raise HTTPException(404, "nessuna modalita' scelta: rispondi alle domande di Inizia qui")
    repo, t = Repository(session), _as_of(as_of)
    occasions: list[dict[str, Any]] = []
    if saved.modalita == Mode.CACCIATORE:
        try:
            holdings = paper.holdings_eur(repo, wl, t, settings)
            occasions = operational.operational_watchlist(
                repo, wl, t, operational.rules_from(settings), holdings
            )["titoli"]
        except (LookupError, ValueError):
            occasions = []
    try:
        return modes_analysis.plan(repo, folder, saved, occasions, t)
    except (LookupError, ValueError) as exc:
        raise HTTPException(422, str(exc)) from exc


# --- dividendo netto reale (ADR 0046) -----------------------------------------------------


@app.get("/api/v1/dividends/net")
def dividends_net(session: SessionDep, settings: SettingsDep, wl: WatchlistDep) -> dict[str, Any]:
    """Rendimento da dividendi lordo e netto (ritenute estere e 26% italiano)."""
    return dividends.dividend_table(Repository(session), wl, settings, now())


# --- piano per i crolli (ADR 0050) --------------------------------------------------------


@app.get("/api/v1/crash-plan")
def crash_plan_view(session: SessionDep, settings: SettingsDep, wl: WatchlistDep) -> dict[str, Any]:
    """Il piano scritto per i crolli, il calo attuale dell'indice e le soglie superate."""
    return crash_plan.plan_view(Repository(session), wl, Path(settings.watchlist_path), now())


@app.put("/api/v1/crash-plan")
def crash_plan_save(
    body: crash_plan.CrashPlan, settings: SettingsDep, wl: WatchlistDep
) -> dict[str, Any]:
    """Salva il piano (sostituisce il precedente); l'avviso su Telegram ripetera' il testo."""
    if wl.instrument(body.index) is None:
        raise HTTPException(422, f"{body.index} non e' nella watchlist")
    plan = body.model_copy(update={"written_at": now()})
    try:
        crash_plan.save_plan(Path(settings.watchlist_path), plan)
    except OSError as exc:
        raise HTTPException(503, "non riesco a scrivere la cartella config") from exc
    return plan.model_dump(mode="json")


# --- regimi di mercato (ADR 0041) ---------------------------------------------------------


@app.get("/api/v1/regimes")
def market_regimes(session: SessionDep, wl: WatchlistDep) -> dict[str, Any]:
    """Fase di mercato attuale e storica (ciclo, tensione, valutazione) e rendimenti per fase."""
    return regimes.regimes(Repository(session), wl, now())


@app.get("/api/v1/market-breadth")
def market_breadth(session: SessionDep) -> dict[str, Any]:
    """Salute del mercato: partecipazione dei titoli dell'S&P 500 (ADR 0075), ultimo calcolo."""
    return breadth.view(Repository(session))


@app.get("/api/v1/risk-premium")
def market_risk_premium(
    session: SessionDep, wl: WatchlistDep, as_of: AsOf = None
) -> dict[str, Any]:
    """Premio al rischio implicito dell'S&P 500 (ADR 0076)."""
    return risk_premium.view(Repository(session), wl, _as_of(as_of))


@app.get("/api/v1/recession-probability")
def recession_probability(session: SessionDep, as_of: AsOf = None) -> dict[str, Any]:
    """Probabilita' di recessione USA a 12 mesi dalla curva dei tassi (ADR 0077)."""
    return recession.view(Repository(session), _as_of(as_of))


@app.get("/api/v1/earnings-season")
def earnings_season_view(session: SessionDep) -> dict[str, Any]:
    """Stagione delle trimestrali: utili e ricavi contro l'anno prima (ADR 0090)."""
    return earnings_season.view(Repository(session))


@app.get("/api/v1/central-bank-liquidity")
def central_bank_liquidity(
    session: SessionDep, wl: WatchlistDep, as_of: AsOf = None
) -> dict[str, Any]:
    """Bilanci di Fed e BCE e liquidita' netta della Fed (ADR 0080)."""
    return cb_liquidity.view(Repository(session), wl, _as_of(as_of))


# --- fiscalita' italiana (ADR 0039) -------------------------------------------------------


class TaxCalcRequest(BaseModel):
    regime: str = "amministrato"
    operazioni: list[dict[str, Any]]
    zainetto: list[dict[str, Any]] = []


@app.get("/api/v1/tax/paper")
def tax_paper(
    session: SessionDep,
    settings: SettingsDep,
    wl: WatchlistDep,
    regime: Annotated[str | None, Query(pattern="^(amministrato|dichiarativo)$")] = None,
) -> dict[str, Any]:
    """Imposte del portafoglio simulato con le regole italiane, zainetto e bollo."""
    return tax.paper_tax(Repository(session), wl, now(), settings, regime)


@app.post("/api/v1/tax/calculate")
def tax_calculate(body: TaxCalcRequest) -> dict[str, Any]:
    """Calcolatore: operazioni in euro -> imposte, zainetto con scadenze, posizioni."""
    if body.regime not in ("amministrato", "dichiarativo"):
        raise HTTPException(422, "regime: amministrato o dichiarativo")
    try:
        return tax.calculate(body.operazioni, body.zainetto, body.regime, now().date())
    except (ValueError, ValidationError) as exc:
        raise HTTPException(422, str(exc)) from exc


# --- report settimanale (Fase 5.6, ADR 0037) ---------------------------------------------


@app.get("/api/v1/weekly-reports")
def weekly_reports(
    session: SessionDep, limit: Annotated[int, Query(ge=1, le=52)] = 12
) -> dict[str, Any]:
    """Report settimanali dal piu' recente, con fatti, commento di Claude e invii."""
    return weekly_report.report_view(Repository(session), limit)


@app.post("/api/v1/weekly-reports")
def weekly_report_now(
    session: SessionDep,
    settings: SettingsDep,
    wl: WatchlistDep,
    llm: Annotated[StructuredClient | None, Depends(get_optional_structured)],
) -> dict[str, Any]:
    """Rifa' subito i fatti della settimana chiusa (e il commento in blocco, se c'e' la
    chiave). Non manda niente su Telegram: il messaggio parte il sabato dal worker."""
    repo = Repository(session)
    out = weekly_report.prepare_weekly(repo, wl, settings, llm, now, force=True)
    return {**out, **weekly_report.report_view(repo, limit=1)}


_calibration_lock = threading.Lock()
_calibration_state: dict[str, Any] = {"in_corso": False, "errore": None, "fatti": 0, "totale": 0}


class CalibrationRequest(BaseModel):
    anni: int = 10
    # ADR 0032: titoli dell'S&P 500 alla data ed ETF dell'elenco (dopo iip universo-storico)
    universo_storico: bool = False
    # ADR 0042: imposte italiane e bollo nella simulazione (False = al lordo)
    imposte: bool = True
    # capitale della simulazione in euro (None = IIP_PAPER_CAPITAL_EUR): con piu' capitale la
    # commissione minima pesa meno sulle strategie con molti titoli
    capitale: float | None = Field(default=None, ge=1_000, le=10_000_000)
    # ADR 0151: il modello ETF sceglie fra i 100 ETF europei invece che fra quelli americani
    etf_europei: bool = False


@app.get("/api/v1/calibration")
def calibration_view(session: SessionDep) -> dict[str, Any]:
    """Ultima taratura storica salvata e stato di quella in corso (ADR 0031)."""
    repo = Repository(session)
    plan = calibration.load_historical_plan(repo)
    return {
        "ultima": calibration.latest_calibration(repo),
        "universo_storico_pronto": plan is not None,
        **_calibration_state,
    }


def _run_calibration_background(
    settings: Settings,
    wl: Watchlist,
    years: int,
    historical: bool = False,
    taxes: bool = True,
    capital: float | None = None,
    ucits: bool = False,
) -> None:
    def progress(i: int, n: int) -> None:
        _calibration_state.update(fatti=i, totale=n)

    try:
        with sessionmaker(_engine(settings.database_url))() as s, s.begin():
            repo = Repository(s)
            hist = None
            if historical:
                folder = Path(settings.watchlist_path).parent / "storico"
                hist = calibration.load_historical(repo, folder)
                if hist is None:
                    raise ValueError("universo storico non ancora scaricato: iip universo-storico")
            calibration.run_calibration(
                repo,
                wl,
                now,
                years,
                settings.equity_risk_premium,
                progress,
                None,
                capital or settings.paper_capital_eur,
                hist,
                taxes,
                _ucits_etfs(settings) if ucits else None,
            )
        _calibration_state["errore"] = None
    except Exception as exc:  # l'errore si mostra nella pagina
        _calibration_state["errore"] = str(exc)
    finally:
        _calibration_state["in_corso"] = False
        _calibration_lock.release()


@app.post("/api/v1/calibration", status_code=202)
def calibration_start(
    body: CalibrationRequest,
    settings: SettingsDep,
    wl: WatchlistDep,
    background: BackgroundTasks,
) -> dict[str, Any]:
    """Avvia la taratura (alcuni minuti): la pagina controlla quando e' finita."""
    cap = calibration.MAX_YEARS_HISTORICAL if body.universo_storico else calibration.MAX_YEARS
    years = max(1, min(body.anni, cap))
    if not _calibration_lock.acquire(blocking=False):
        raise HTTPException(409, "una taratura e' gia' in corso")
    _calibration_state.update(in_corso=True, errore=None, fatti=0, totale=years * 12)
    background.add_task(
        _run_calibration_background,
        settings,
        wl,
        years,
        body.universo_storico,
        body.imposte,
        body.capitale,
        body.etf_europei,
    )
    return {
        "avviata": True,
        "anni": years,
        "universo_storico": body.universo_storico,
        "imposte": body.imposte,
        "capitale": body.capitale or settings.paper_capital_eur,
        "etf_europei": body.etf_europei,
    }


@app.get("/api/v1/ai/trial")
def ai_trial(session: SessionDep, prova: int | None = None, mostra: bool = False) -> dict[str, Any]:
    """Prova alla cieca: testi con etichette A/B/C; i modelli si vedono a voti completi."""
    out = decision_ai.trial_view(Repository(session), prova, mostra)
    return {**out, "in_corso": _trial_state["in_corso"], "errore": _trial_state["errore"]}


def _run_trial_background(settings: Settings, size: int) -> None:
    try:
        with sessionmaker(_engine(settings.database_url))() as s, s.begin():
            decision_ai.run_trial(
                Repository(s), AnthropicStructured(settings.anthropic_api_key), settings, now, size
            )
        _trial_state["errore"] = None
    except Exception as exc:  # l'errore si mostra nella pagina della prova
        _trial_state["errore"] = str(exc)
    finally:
        _trial_state["in_corso"] = False
        _trial_lock.release()


@app.post("/api/v1/ai/trial", status_code=202)
def ai_trial_start(
    body: AiTrialRequest,
    session: SessionDep,
    settings: SettingsDep,
    background: BackgroundTasks,
    llm: StructuredDep,
) -> dict[str, Any]:
    """Avvia la prova alla cieca (alcuni minuti): la pagina controlla quando e' finita."""
    size = max(1, min(body.titoli, 20))
    try:
        worst = decision_ai.check_trial_budget(Repository(session), settings, now(), size)
    except (BudgetExceededError, ValueError) as exc:
        raise _ai_errors(exc) from exc
    if not _trial_lock.acquire(blocking=False):
        raise HTTPException(409, "una prova e' gia' in corso")
    _trial_state.update(in_corso=True, errore=None)
    background.add_task(_run_trial_background, settings, size)
    return {"avviata": True, "titoli": size, "costo_massimo_usd": float(worst)}


@app.post("/api/v1/ai/trial/ratings/{comment_id}")
def ai_trial_rate(comment_id: int, body: AiRatingRequest, session: SessionDep) -> dict[str, Any]:
    if not 1 <= body.voto <= 5:
        raise HTTPException(422, "il voto va da 1 a 5")
    repo = Repository(session)
    row = repo.ai_comment(comment_id)
    if row is None or row.kind != "prova":
        raise HTTPException(404, f"testo della prova {comment_id} inesistente")
    rid = repo.save_ai_rating(
        AiRatingRow(created_at=now(), comment_id=comment_id, score=body.voto, note=body.nota)
    )
    return {"id": rid, "testo": comment_id, "voto": body.voto}


@app.post("/api/v1/analyst")
def analyst(
    body: AnalystRequest,
    session: SessionDep,
    settings: SettingsDep,
    llm: Annotated[LlmClient, Depends(get_llm)],
) -> dict[str, Any]:
    """Chiede a Claude di interpretare una valutazione salvata; esito validato e registrato."""
    repo = Repository(session)
    try:
        outcome = run_analysis(
            repo,
            llm,
            body.calc_run_id,
            Decimal(str(settings.ai_monthly_budget_usd)),
            now,
            body.comparables_run_id,
        )
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    except BudgetExceededError as exc:
        raise HTTPException(402, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    row = repo.ai_analysis(outcome.id)
    assert row is not None  # noqa: S101 - appena salvata
    return _analysis(row, full=True)


@app.get("/api/v1/analyst")
def analyses(
    session: SessionDep,
    calc_run_id: int | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[dict[str, Any]]:
    return [_analysis(r, full=False) for r in Repository(session).ai_analyses(calc_run_id, limit)]


@app.get("/api/v1/analyst/{analysis_id}")
def analysis(analysis_id: int, session: SessionDep) -> dict[str, Any]:
    row = Repository(session).ai_analysis(analysis_id)
    if row is None:
        raise HTTPException(404, f"analisi {analysis_id} inesistente")
    return _analysis(row, full=True)
