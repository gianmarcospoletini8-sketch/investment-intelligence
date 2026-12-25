"""I job notturni concreti, costruiti dalla configurazione e dalla watchlist.

Un job viene creato solo se la sua fonte e' configurata (es. senza chiave FRED niente job
macro): la mancanza viene segnalata, non aggirata.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from iip.ai.decision_ai import collect_batches, submit_weekly
from iip.ai.llm import AnthropicStructured
from iip.ai.news_ai import collect_news, submit_news
from iip.analysis import breadth
from iip.analysis.alerts import run_alerts
from iip.analysis.breadth import current_members as breadth_members
from iip.analysis.calibration import load_historical_plan
from iip.analysis.decision import run_decisions
from iip.analysis.earnings_season import run as run_earnings_season
from iip.analysis.insider import ingest_insider
from iip.analysis.pay import ingest_pay
from iip.analysis.peers import ingest_profiles, profile_targets
from iip.analysis.risks import ingest_risks
from iip.analysis.risks import summarize as summarize_risks
from iip.analysis.segments import ingest_segments
from iip.analysis.weekly_report import deliver_weekly, prepare_weekly
from iip.analysis.why_moved import SECTOR_ETF
from iip.config import Settings
from iip.core.provenance import Nature, Provenance
from iip.core.ucits_catalog import load_ucits_catalog
from iip.dal import notify
from iip.dal.adapters import (
    ecb_fx,
    ecb_hicp,
    ecb_yc,
    eodhd,
    esef,
    esma_firds,
    finnhub,
    fred,
    french,
    sec_edgar,
    sec_filings,
    sec_frames,
    sec_insider,
    sec_listings,
    sec_pay,
    sec_profile,
    sec_risks,
    sec_segments,
    shiller,
    stooq,
    tiingo,
    yahoo,
    yahoo_estimates,
    yahoo_news,
    yahoo_short,
)
from iip.dal.contracts import Provider, ProviderError
from iip.dal.models import CorporateAction, FetchResult, PriceAdjustment, PriceBar
from iip.dal.reconcile import reconcile_closes
from iip.dal.universe import diff_snapshots, universe_as_of
from iip.dal.validation import validate_price_series
from iip.db.repository import Repository
from iip.jobs import backup, price_backup
from iip.jobs.news import NewsSources, ingest_earnings, ingest_news
from iip.jobs.scheduler import JobSpec, Mode
from iip.jobs.watchlist import WatchedInstrument, Watchlist

log = logging.getLogger(__name__)

Now = Callable[[], datetime]
SessionFactory = Callable[[], Session]


RESTORE_MODEL = "prova_ripristino"
RESTORE_EVERY_DAYS = 28


def utcnow() -> datetime:
    return datetime.now(UTC)


def _store(repo: Repository, res: FetchResult) -> dict[str, int]:
    return {
        "facts": repo.add_facts(res.facts),
        "quarantined": repo.quarantine(res.quarantined),
        "missing": res.missing,
    }


# Tolleranza sull'inizio dello storico: fine settimana, festivi, primo giorno di quotazione.
HISTORY_TOLERANCE = timedelta(days=31)
# Serie sempre scaricate perche' servono ai calcoli della piattaforma, anche se non sono
# nella watchlist: tasso privo di rischio a breve per Sharpe e Sortino (Fase 3.3).
# DTB3: liquidita' USA. Regimi di mercato (ADR 0041): VIX, spread Baa-Treasury (dal 1986),
# spread high yield ICE BofA (solo 3 anni gratis), indice di attivita' della Fed di Chicago
# (media a 3 mesi, con versioni) e curva 10 anni - 3 mesi. Brent per le sensibilita' (ADR 0062).
REQUIRED_FRED_SERIES = frozenset(
    {"DTB3", "VIXCLS", "BAA10Y", "BAMLH0A0HYM2", "CFNAIMA3", "T10Y3M", "DCOILBRENTEU"}
    | {"DGS10", "DFII10"}  # premio al rischio (ADR 0076) e probabilita' di recessione (0077)
    | {"WALCL", "WTREGEN", "RRPONTSYD", "ECBASSETSW"}  # liquidita' banche centrali (ADR 0080)
)
REQUIRED_ECB_MATURITIES = frozenset({"3M", "1Y", "2Y", "5Y", "10Y", "30Y"})  # BTP: ADR 0126


def fetch_start(stored: tuple[date | None, date | None], day: date, history_years: int) -> date:
    """Primo giorno da scaricare, dato il primo e l'ultimo giorno gia' salvati.

    Se lo storico salvato non arriva indietro di ``history_years`` anni (prima esecuzione, o
    solo pochi giorni salvati da una versione precedente) si riscarica tutto il periodo: i
    giorni gia' presenti vengono ignorati dal database. Altrimenti solo i giorni nuovi."""
    first, last = stored
    target = day - timedelta(days=round(365.25 * history_years))
    if first is None or last is None or first > target + HISTORY_TOLERANCE:
        return target
    return last + timedelta(days=1)


# Dal 20-F di un emittente europeo si tengono solo i principi IFRS (gli stessi del bilancio
# ESEF) e la copertina: un 20-F in US GAAP (es. ASML fino a qualche anno fa) mescolerebbe
# due principi contabili nello stesso esercizio.
SEC_LINK_TAXONOMIES = ("ifrs-full:", "dei:")


# Finestra in cui l'archivio della seconda fonte conferma i prezzi gia' salvati.
CONFIRM_WINDOW = timedelta(days=400)


def relabel_subject(res: FetchResult, subject: str) -> FetchResult:
    """Salva i fatti di un deposito SEC sotto un altro identificativo della stessa societa'
    (es. il LEI di TotalEnergies per i dati del suo 20-F). La fonte resta 'sec_edgar' e il
    riferimento al deposito resta invariato: ogni numero e' sempre verificabile."""
    facts = [
        f.model_copy(update={"subject": subject})
        for f in res.facts
        if f.metric.startswith(SEC_LINK_TAXONOMIES)
    ]
    return res.model_copy(update={"facts": facts})


def ingest_prices(
    repo: Repository,
    item: WatchedInstrument,
    price_adapters: dict[str, Provider],
    start: date,
    end: date,
    now: Now = utcnow,
    starts: dict[str, date] | None = None,
) -> dict[str, Any]:
    """Scarica da tutte le fonti indicate, valida la primaria, riconcilia con la seconda e
    salva tutto: le barre della primaria con l'esito, quelle delle altre fonti come archivio.

    ``starts`` puo' indicare un inizio diverso per fonte (di solito una seconda fonte appena
    aggiunta, che deve recuperare il suo storico). I giorni della seconda fonte che la
    primaria aveva gia' salvato vengono confermati a posteriori (``_confirm_stored``)."""
    starts = starts or {}
    fetched: list[tuple[str, FetchResult]] = []
    errors: dict[str, str] = {}
    for source_id, symbol in item.sources.items():
        adapter = price_adapters.get(source_id)
        if adapter is None:
            errors[source_id] = "fonte non configurata"
            continue
        src_start = min(start, starts.get(source_id, start))
        try:
            kwargs: dict[str, Any] = {"instrument": item.id}
            if source_id == "stooq":
                kwargs["currency"] = item.stooq_currency or item.currency
            elif source_id == "eodhd":
                kwargs["currency"] = item.currency
            res = adapter.daily_bars(symbol, src_start, end, **kwargs)  # type: ignore[attr-defined]
        except ProviderError as exc:
            errors[source_id] = str(exc)
            continue
        # Anche una risposta vuota conta: la fonte preferita resta la prima raggiungibile
        # (es. Yahoo senza la seduta di oggi non deve cedere il posto a EODHD).
        fetched.append((source_id, res))
    details: dict[str, Any] = {"instrument": item.id, "errors": errors}
    if not any(r.bars for _, r in fetched):
        details["bars"] = 0
        return details
    all_actions = [a for _, r in fetched for a in r.actions]
    for _, r in fetched:
        repo.add_actions(r.actions)
        repo.quarantine(r.quarantined)
    # Giorni nuovi (dal giorno richiesto in poi): li da' la prima fonte che ne ha, di solito
    # la preferita; le barre piu' vecchie (scaricate solo perche' una fonte recupera il suo
    # storico) servono alla conferma a posteriori.
    fresh = [(sid, [b for b in r.bars if b.trade_date >= start]) for sid, r in fetched]
    # Giorni gia' salvati per la fonte preferita (es. lo storico riscaricato quando
    # IIP_HISTORY_YEARS cresce): la stessa barra con la stessa known_at verrebbe ignorata
    # dal database, quindi passano dalla conferma a posteriori invece che da qui.
    stored_days = set(
        repo.latest_bars_with_status(item.id, fetched[0][0], [b.trade_date for b in fresh[0][1]])
    )
    if stored_days:
        fresh = [(sid, [b for b in bars if b.trade_date not in stored_days]) for sid, bars in fresh]
    lead = next((i for i, (_, bars) in enumerate(fresh) if bars), None)
    fresh_days: set[date] = set()
    if lead is not None:
        lead_id, lead_bars = fresh[lead]
        checked = validate_price_series(lead_bars, all_actions, now())
        repo.quarantine(checked.quarantined)
        details["primary"] = lead_id
        fresh_days = {b.trade_date for b in lead_bars}
        others = [(sid, bars) for i, (sid, bars) in enumerate(fresh) if i != lead]
        if others:
            secondary_id, secondary_bars = others[0]
            rep = reconcile_closes(checked.accepted, secondary_bars, now(), splits=all_actions)
            prim_single = [b for b in rep.single_source if b.provenance.source_id == lead_id]
            repo.add_bars(rep.agreed, "agreed")
            repo.add_bars(prim_single, "single_source")
            repo.quarantine(rep.quarantined)
            details |= {
                "secondary": secondary_id,
                "agreed": len(rep.agreed),
                "single_source": len(prim_single),
                "not_comparable": rep.not_comparable,
                "disagreements": len(rep.quarantined),
            }
        else:
            repo.add_bars(checked.accepted, "single_source")
            details["single_source"] = len(checked.accepted)
    else:
        details["new_days"] = 0
    preferred_id = fetched[0][0]
    if len(fetched) > 1:
        # La seconda fonte conferma i giorni della preferita ancora a fonte singola, con
        # quello che ha appena scaricato e con il suo archivio gia' salvato (cosi' lo storico
        # recuperato una volta non va riscaricato: EODHD gratuito ha 20 richieste al giorno).
        second_id = fetched[1][0]
        archive = {
            b.trade_date: b
            for b in repo.source_bars_since(item.id, second_id, end - CONFIRM_WINDOW)
        }
        archive.update({b.trade_date: b for b in fetched[1][1].bars})
        older = [b for d, b in sorted(archive.items()) if d not in fresh_days]
        if older:
            details["confirmed_later"] = _confirm_stored(
                repo, item.id, preferred_id, older, all_actions, now
            )
    for i, (_sid, r) in enumerate(fetched):
        if lead is not None and i == lead:
            if i != 0:  # fonte di ripiego: anche il suo storico resta in archivio
                repo.add_bars([b for b in r.bars if b.trade_date < start], "unchecked")
            continue
        if i != 0:
            repo.add_bars(r.bars, "unchecked")  # archivio: niente di scaricato va perso
    return details


def ingest_with_backup(
    repo: Repository,
    item: WatchedInstrument,
    price_adapters: dict[str, Provider],
    start: date,
    day: date,
    now: Now,
    starts: dict[str, date],
    used: list[str],
) -> dict[str, Any]:
    """``ingest_prices`` e, se nessuna fonte risponde e i prezzi sono vecchi, la fonte di
    riserva (ADR 0088). ``used`` raccoglie i titoli passati alla riserva nella notte."""
    res = ingest_prices(repo, item, price_adapters, start, day, now, starts)
    backup_src = price_backup.backup_source(item, set(price_adapters))
    if (
        res.get("bars") != 0
        or backup_src is None
        or len(used) >= price_backup.MAX_PER_NIGHT
        or not price_backup.is_stale(repo.bar_date_range(item.id)[1], day)
    ):
        return res
    used.append(item.id)
    alt = price_backup.with_backup(item, *backup_src)
    retry = ingest_prices(repo, alt, price_adapters, start, day, now)
    return res | {"riserva": backup_src[0], "riserva_esito": retry}


def _confirm_stored(
    repo: Repository,
    instrument: str,
    primary_id: str,
    secondary_bars: list[PriceBar],
    actions: list[CorporateAction],
    now: Now,
) -> dict[str, int]:
    """Conferma a posteriori i prezzi della primaria gia' salvati come 'fonte singola'.

    Per ogni giorno in cui la seconda fonte concorda si aggiunge una nuova versione della
    stessa barra con esito 'agreed'; se la smentisce, una versione 'disputed' (e la
    quarantena), che toglie il giorno dalle serie. La nuova versione ha ``known_at`` = ora:
    prima di oggi nessuno aveva confrontato quel prezzo, e le analisi "alla data" di ieri
    continuano a vederlo come fonte singola (nessun look-ahead). ADR 0018."""
    stored = repo.latest_bars_with_status(
        instrument, primary_id, [b.trade_date for b in secondary_bars]
    )
    todo = [bar for bar, status in stored.values() if status == "single_source"]
    out = {"agreed": 0, "disputed": 0, "already_checked": len(stored) - len(todo)}
    if not todo:
        return out
    t = now()
    rep = reconcile_closes(todo, secondary_bars, t, splits=actions)

    def reversion(b: PriceBar) -> PriceBar:
        prov = b.provenance.model_copy(update={"known_at": t, "retrieved_at": t})
        return b.model_copy(update={"provenance": prov})

    out["agreed"] = repo.add_bars([reversion(b) for b in rep.agreed], "agreed")
    disputed_days = {q.entity.rsplit("@", 1)[1] for q in rep.quarantined}
    disputed = [b for b in todo if b.trade_date.isoformat() in disputed_days]
    out["disputed"] = repo.add_bars([reversion(b) for b in disputed], "disputed")
    repo.quarantine(rep.quarantined)
    return out


def telegram_sender(settings: Settings) -> Callable[[str], None] | None:
    """Invio su Telegram, se il bot e' configurato nel .env."""
    if not (settings.telegram_bot_token and settings.telegram_chat_id):
        return None

    def send(text: str) -> None:
        notify.send_telegram(settings.telegram_bot_token, settings.telegram_chat_id, text)

    return send


def build_jobs(
    settings: Settings,
    watchlist: Watchlist,
    session_factory: SessionFactory,
    now: Now = utcnow,
) -> tuple[list[JobSpec], list[str]]:
    """Restituisce i job attivi e l'elenco di quelli non attivabili, con il motivo."""
    jobs: list[JobSpec] = []
    disabled: list[str] = []
    infos = [
        ecb_fx.INFO,
        ecb_hicp.INFO,
        ecb_yc.INFO,
        esef.INFO,
        esma_firds.INFO,
        fred.INFO,
        sec_edgar.INFO,
    ]
    infos += [
        sec_listings.INFO,
        stooq.INFO,
        tiingo.INFO,
        yahoo.INFO,
        french.INFO,
        eodhd.INFO,
        shiller.INFO,
    ]
    infos += [sec_filings.INFO, finnhub.INFO, yahoo_news.INFO, sec_segments.INFO, sec_risks.INFO]
    infos += [sec_profile.INFO, sec_pay.INFO, sec_frames.INFO, ecb_hicp.INFO, sec_insider.INFO]

    def with_repo(
        fn: Callable[[Repository, date], dict[str, Any]],
    ) -> Callable[[date], dict[str, Any]]:
        def run(day: date) -> dict[str, Any]:
            with session_factory() as s, s.begin():
                repo = Repository(s)
                for info in infos:
                    repo.upsert_source(info)
                return fn(repo, day)

        return run

    # Cambi BCE: nessuna chiave necessaria.
    fx = ecb_fx.EcbFxAdapter()

    years = settings.history_years

    def fx_job(repo: Repository, day: date) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for q in watchlist.fx_quotes:
            stored = repo.fact_end_range(f"FX:EUR/{q}", "ecb_reference_rate")
            start = fetch_start(stored, day, years)
            out[q] = _store(repo, fx.rates(q, start, day)) if start <= day else "aggiornato"
        return {"quotes": out}

    jobs.append(JobSpec("fx_ecb", Mode.PER_DAY, with_repo(fx_job)))

    # Curva BCE AAA (tasso privo di rischio in euro): nessuna chiave.
    yc = ecb_yc.EcbYieldCurveAdapter()

    def yc_job(repo: Repository, day: date) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for m in sorted(set(watchlist.ecb_yield_maturities) | REQUIRED_ECB_MATURITIES):
            stored = repo.fact_end_range(ecb_yc.SUBJECT, ecb_yc.metric_for(m))
            start = fetch_start(stored, day, years)
            out[m] = _store(repo, yc.spot_rates(m, start, day)) if start <= day else "aggiornato"
        return {"maturities": out}

    jobs.append(JobSpec("rates_ecb_yc", Mode.PER_DAY, with_repo(yc_job)))

    # Prezzi al consumo italiani per capitolo (ADR 0079): una richiesta per tutti i capitoli,
    # dall'ultimo mese salvato (la prima volta 6 anni, per l'inflazione personale a 5 anni).
    hicp = ecb_hicp.EcbHicpAdapter()

    def hicp_job(repo: Repository, day: date) -> dict[str, Any]:
        first, last = repo.fact_end_range(ecb_hicp.SUBJECT.format(country="IT"), ecb_hicp.TOTAL)
        start = (last - timedelta(days=62)) if last else day - timedelta(days=round(365.25 * 6))
        return _store(repo, hicp.indices(start))

    jobs.append(JobSpec("prices_hicp", Mode.LATEST, with_repo(hicp_job)))

    # Prezzi.
    price_adapters: dict[str, Provider] = {"yfinance": yahoo.YahooAdapter()}
    if settings.tiingo_token:
        price_adapters["tiingo"] = tiingo.TiingoAdapter(settings.tiingo_token)
    else:
        disabled.append("tiingo: IIP_TIINGO_TOKEN mancante")
    if settings.eodhd_api_key:
        price_adapters["eodhd"] = eodhd.EodhdAdapter(settings.eodhd_api_key)
    else:
        disabled.append("eodhd: IIP_EODHD_API_KEY mancante (seconda fonte prezzi europei)")
    if settings.stooq_api_key:
        price_adapters["stooq"] = stooq.StooqAdapter(
            settings.stooq_api_key,
            settings.stooq_key_param,
            PriceAdjustment(settings.stooq_adjustment),
        )
    else:
        disabled.append("stooq: IIP_STOOQ_API_KEY mancante (Stooq oggi accetta solo browser)")

    def prices_job(repo: Repository, day: date) -> dict[str, Any]:
        out = []
        backups: list[str] = []
        for item in watchlist.instruments:
            start = fetch_start(repo.bar_date_range(item.id), day, years)
            # Ogni fonte recupera il proprio storico (es. una seconda fonte aggiunta dopo):
            # l'adattatore lo limita a quello che la fonte offre (EODHD gratuito: 1 anno).
            starts = {
                sid: fetch_start(repo.bar_date_range(item.id, sid), day, years)
                for sid in item.sources
                if sid in price_adapters
            }
            if min([start, *starts.values()]) > day:
                out.append({"instrument": item.id, "bars": 0, "note": "aggiornato"})
                continue
            # Se solo una seconda fonte deve recuperare storico, la primaria riscarica
            # l'ultimo giorno (gia' presente: il database lo ignora).
            res = ingest_with_backup(
                repo, item, price_adapters, min(start, day), day, now, starts, backups
            )
            out.append(res)
        return {"instruments": out, "fonte_di_riserva": backups}

    jobs.append(JobSpec("prices", Mode.PER_DAY, with_repo(prices_job)))

    # Salute del mercato (ADR 0075): ogni sera solo Yahoo per i titoli dell'universo storico
    # ancora nell'S&P 500 (circa 200, la watchlist e' gia' aggiornata sopra) e per l'ETF a
    # pesi uguali RSP, poi il calcolo della partecipazione salvato per la pagina.
    yahoo_only: dict[str, Provider] = {"yfinance": price_adapters["yfinance"]}

    def universe_prices_job(repo: Repository, day: date) -> dict[str, Any]:
        plan = load_historical_plan(repo)
        have = {i.id for i in watchlist.instruments}
        items = [
            WatchedInstrument(id=s.id, currency="USD", sources={"yfinance": s.sources["yfinance"]})
            for s in (breadth_members(plan) if plan else [])
            if s.id not in have and "yfinance" in s.sources
        ]
        # ETF a pesi uguali (ADR 0075) ed ETF settoriali per "perche' si e' mosso" (ADR 0082)
        for etf in (breadth.EQUAL_WEIGHT, *SECTOR_ETF.values()):
            if etf not in have:
                items.append(WatchedInstrument(id=etf, currency="USD", sources={"yfinance": etf}))
        updated = errors = 0
        for item in items:
            start = fetch_start(repo.bar_date_range(item.id, "yfinance"), day, years)
            if start > day:
                continue
            start = max(start, day - timedelta(days=30))
            rep = ingest_prices(repo, item, yahoo_only, start, day, now)
            errors += bool(rep.get("errors"))
            updated += 1
        if updated and errors == updated:
            raise ProviderError("universo: nessun prezzo Yahoo scaricato")
        return {"titoli": len(items), "aggiornati": updated, "errori": errors}

    jobs.append(JobSpec("universe_prices", Mode.LATEST, with_repo(universe_prices_job)))

    # I 100 ETF europei scelti (ADR 0151): solo Yahoo; la prima volta tutta la storia.
    ucits = load_ucits_catalog(Path(settings.watchlist_path).parent).etf

    def ucits_prices_job(repo: Repository, day: date) -> dict[str, Any]:
        have = {i.id for i in watchlist.instruments}  # gia' aggiornati dal lavoro "prices"
        todo = [e.instrument() for e in ucits if e.id not in have]
        updated = 0
        errors: dict[str, Any] = {}
        for item in todo:
            start = fetch_start(repo.bar_date_range(item.id, "yfinance"), day, years)
            if start > day:
                continue
            rep = ingest_prices(repo, item, yahoo_only, start, day, now)
            updated += 1
            if rep.get("errors"):
                errors[item.id] = rep["errors"]
        if updated and len(errors) == updated:
            raise ProviderError("ETF europei: nessun prezzo Yahoo scaricato")
        return {"etf": len(todo), "aggiornati": updated - len(errors), "errori": errors}

    if ucits:
        jobs.append(JobSpec("ucits_prices", Mode.LATEST, with_repo(ucits_prices_job)))

    def breadth_job(repo: Repository, day: date) -> dict[str, Any]:
        return breadth.run(repo, watchlist, now)

    jobs.append(JobSpec("breadth", Mode.LATEST, with_repo(breadth_job)))

    # Macro USA (FRED): ogni esecuzione scarica tutte le versioni, quindi LATEST.
    if settings.fred_api_key:
        fr = fred.FredAdapter(settings.fred_api_key)

        def macro_job(repo: Repository, day: date) -> dict[str, Any]:
            out: dict[str, Any] = {}
            for sid in sorted(set(watchlist.fred_series) | REQUIRED_FRED_SERIES):
                try:
                    out[sid] = _store(repo, fr.series(sid))
                except ProviderError as exc:  # una serie difettosa non blocca le altre
                    out[sid] = {"error": str(exc)}
            if out and all("error" in v for v in out.values()):
                raise ProviderError(f"fred: nessuna serie scaricata ({out})")
            return out

        jobs.append(JobSpec("macro_fred", Mode.LATEST, with_repo(macro_job)))
    else:
        disabled.append("macro_fred: IIP_FRED_API_KEY mancante")

    # Bilanci e universo USA (SEC): serve lo User-Agent con contatto.
    if "@" in settings.sec_user_agent:
        sec = sec_edgar.SecEdgarAdapter(settings.sec_user_agent)
        secl = sec_listings.SecListingsAdapter(settings.sec_user_agent)

        links = watchlist.sec_links()

        def fundamentals_us(repo: Repository, day: date) -> dict[str, Any]:
            out: dict[str, Any] = {
                cik: _store(repo, sec.company_facts(cik)) for cik in watchlist.sec_ciks
            }
            # Emittenti europei con il 20-F alla SEC: i fatti vanno sotto il loro LEI.
            for cik, subject in sorted(links.items()):
                try:
                    out[f"{cik}->{subject}"] = _store(
                        repo, relabel_subject(sec.company_facts(cik), subject)
                    )
                except ProviderError as exc:  # un emittente non blocca gli altri
                    out[f"{cik}->{subject}"] = {"error": str(exc)}
            return out

        def universe_us(repo: Repository, day: date) -> dict[str, Any]:
            t = now()
            known = [
                e
                for e in repo.listing_events_known_at(t)
                if e.provenance.source_id == sec_listings.INFO.source_id
            ]
            previous = universe_as_of(known, t)
            current, tickers = secl.current_snapshot()
            prov = Provenance(
                source_id=sec_listings.INFO.source_id,
                source_ref=f"company_tickers_exchange {day.isoformat()}",
                nature=Nature.OFFICIAL,
                known_at=t,
                retrieved_at=t,
            )
            events = diff_snapshots(previous, current, day, prov, tickers)
            delisted = [e for cik in watchlist.sec_ciks for e in secl.delistings(cik)]
            return {
                "listed_now": len(current),
                "new_events": repo.add_listing_events(events + delisted),
            }

        jobs.append(JobSpec("fundamentals_us", Mode.LATEST, with_repo(fundamentals_us)))
        jobs.append(JobSpec("universe_us_sec", Mode.SNAPSHOT, with_repo(universe_us)))
    else:
        disabled.append("SEC: IIP_SEC_USER_AGENT senza contatto email")

    # Bilanci europei ed elenco ESMA: nessuna chiave.
    es = esef.EsefAdapter()

    def fundamentals_eu(repo: Repository, day: date) -> dict[str, Any]:
        return {lei: _store(repo, es.company_facts(lei)) for lei in watchlist.esef_leis}

    jobs.append(JobSpec("fundamentals_eu", Mode.LATEST, with_repo(fundamentals_eu)))
    firds = esma_firds.FirdsAdapter()

    def universe_eu(repo: Repository, day: date) -> dict[str, Any]:
        return {"new_events": repo.add_listing_events(firds.equity_listing_events(day))}

    jobs.append(JobSpec("universe_eu_firds", Mode.PER_DAY, with_repo(universe_eu), 10))

    # CAPE di Shiller (ADR 0041): file aggiornato circa una volta al mese.
    sh = shiller.ShillerAdapter(settings.shiller_url)

    def cape_job(repo: Repository, day: date) -> dict[str, Any]:
        return _store(repo, sh.cape())

    jobs.append(JobSpec("cape_shiller", Mode.LATEST, with_repo(cape_job)))

    # Fattori Fama-French e momentum (USA ed Europa): nessuna chiave.
    ff = french.FrenchAdapter()

    def factors_job(repo: Repository, day: date) -> dict[str, Any]:
        return {region: _store(repo, ff.factors(region)) for region in french.DATASETS}

    jobs.append(JobSpec("factors_french", Mode.LATEST, with_repo(factors_job)))

    # Stime degli analisti da Yahoo (ADR 0040): solo per i titoli con emittente, come
    # stima di terzi separata dai bilanci. Salva solo cio' che e' cambiato dall'ultima volta.
    est = yahoo_estimates.YahooEstimatesAdapter(clock=now)

    def estimates_job(repo: Repository, day: date) -> dict[str, Any]:
        out: dict[str, Any] = {}
        errors: dict[str, str] = {}
        tried = 0
        for item in watchlist.instruments:
            symbol = item.sources.get("yfinance")
            if not symbol or not item.subject:
                continue
            tried += 1
            try:
                res = est.estimates(symbol, item.id, item.currency, day)
            except ProviderError as exc:
                errors[item.id] = str(exc)[:200]
                continue
            stored = repo.subject_facts_as_of(
                yahoo_estimates.SUBJECT_PREFIX + item.id, yahoo_estimates.METRICS, now()
            )
            res.facts = yahoo_estimates.changed_only(res.facts, stored)
            out[item.id] = _store(repo, res)
        if tried and len(errors) == tried:
            raise ProviderError(f"nessuna stima scaricata: {next(iter(errors.values()))}")
        return {"instruments": out, "errors": errors}

    jobs.append(JobSpec("estimates_yahoo", Mode.LATEST, with_repo(estimates_job)))

    # Posizioni corte da Yahoo (ADR 0134): rilevazione quindicinale delle borse USA, salvata
    # solo quando il giorno di riferimento e' nuovo.
    shorts = yahoo_short.YahooShortAdapter(clock=now)

    def short_job(repo: Repository, day: date) -> dict[str, Any]:
        out: dict[str, Any] = {}
        errors: dict[str, str] = {}
        tried = 0
        for item in watchlist.instruments:
            symbol = item.sources.get("yfinance")
            if not symbol or not item.subject:
                continue
            tried += 1
            try:
                res = shorts.short_interest(symbol, item.id)
            except ProviderError as exc:
                errors[item.id] = str(exc)[:200]
                continue
            stored = repo.subject_facts_as_of(
                yahoo_short.SUBJECT_PREFIX + item.id, ["short:shares"], now()
            )
            out[item.id] = _store(repo, yahoo_short.new_only(res, {f.period.end for f in stored}))
        if tried and len(errors) == tried:
            raise ProviderError(f"nessun dato sulle posizioni corte: {next(iter(errors.values()))}")
        return {"instruments": out, "errors": errors}

    jobs.append(JobSpec("short_yahoo", Mode.LATEST, with_repo(short_job)))

    # Ricavi e utile per segmento dai bilanci annuali SEC (ADR 0069): si leggono solo i
    # bilanci nuovi, quindi quasi ogni notte nessuna richiesta oltre all'elenco dei depositi.
    if "@" in settings.sec_user_agent:
        segments_adapter = sec_segments.SecSegmentsAdapter(settings.sec_user_agent, clock=now)

        def segments_job(repo: Repository, day: date) -> dict[str, Any]:
            return ingest_segments(repo, watchlist, segments_adapter, now)

        jobs.append(JobSpec("segments", Mode.LATEST, with_repo(segments_job)))

        # Fattori di rischio dei 10-K (ADR 0072): Python trova i paragrafi nuovi, Haiku li
        # riassume una volta per coppia di 10-K. L'AI non ferma mai i dati.
        risks_adapter = sec_risks.SecRisksAdapter(settings.sec_user_agent, clock=now)

        def risks_job(repo: Repository, day: date) -> dict[str, Any]:
            out = ingest_risks(repo, watchlist, risks_adapter, now)
            if settings.anthropic_api_key:
                try:
                    client = AnthropicStructured(settings.anthropic_api_key)
                    out["riassunti"] = summarize_risks(repo, client, settings, watchlist, now)
                except Exception as exc:  # noqa: BLE001
                    out["riassunti"] = {"errore": str(exc)[:200]}
            return out

        jobs.append(JobSpec("risks", Mode.LATEST, with_repo(risks_job)))

        # Anagrafica SEC con il codice di settore SIC (ADR 0073), per i concorrenti
        # automatici: solo le societa' che non ce l'hanno o l'hanno da oltre un anno.
        profile_adapter = sec_profile.SecProfileAdapter(settings.sec_user_agent, clock=now)

        def profiles_job(repo: Repository, day: date) -> dict[str, Any]:
            return ingest_profiles(repo, profile_targets(repo, watchlist), profile_adapter, now)

        jobs.append(JobSpec("profiles", Mode.LATEST, with_repo(profiles_job)))

        # Compensi contro risultati dalle deleghe DEF 14A (ADR 0074): la prima volta solo
        # la delega piu' recente, poi una l'anno.
        pay_adapter = sec_pay.SecPayAdapter(settings.sec_user_agent, clock=now)

        def pay_job(repo: Repository, day: date) -> dict[str, Any]:
            return ingest_pay(repo, watchlist, pay_adapter, now)

        jobs.append(JobSpec("pay", Mode.LATEST, with_repo(pay_job)))

        # Insider (ADR 0125): data set trimestrali SEC dei moduli 4 e 5, al massimo due
        # trimestri per sera finche' non ci sono gli ultimi otto.
        insider_adapter = sec_insider.SecInsiderAdapter(settings.sec_user_agent, clock=now)

        def insider_job(repo: Repository, day: date) -> dict[str, Any]:
            return ingest_insider(repo, watchlist, insider_adapter, now)

        jobs.append(JobSpec("insider", Mode.LATEST, with_repo(insider_job)))

        # Stagione delle trimestrali (ADR 0090): "frames" SEC, una richiesta per voce e
        # trimestre per tutte le societa'; ogni sera solo gli ultimi due trimestri.
        frames_adapter = sec_frames.SecFramesAdapter(settings.sec_user_agent)

        def earnings_season_job(repo: Repository, day: date) -> dict[str, Any]:
            return run_earnings_season(repo, watchlist, frames_adapter, now)

        jobs.append(JobSpec("earnings_season", Mode.LATEST, with_repo(earnings_season_job)))

    # Notizie per titolo (ADR 0035): comunicati SEC, Finnhub e Yahoo. Ogni fonte e' a se':
    # il job fallisce solo se nessuna risponde.
    if settings.news_enabled:
        news_sources = NewsSources(yahoo=yahoo_news.YahooNewsAdapter())
        if "@" in settings.sec_user_agent:
            news_sources.sec = sec_filings.SecFilingsAdapter(settings.sec_user_agent)
        fh_adapter = (
            finnhub.FinnhubAdapter(settings.finnhub_api_key) if settings.finnhub_api_key else None
        )
        if fh_adapter is not None:
            news_sources.finnhub = fh_adapter
        else:
            disabled.append("notizie Finnhub: IIP_FINNHUB_API_KEY mancante (notizie USA)")

        def news_job(repo: Repository, day: date) -> dict[str, Any]:
            out = ingest_news(repo, watchlist, news_sources, now)
            calls = sum(len(r) for r in out["titoli"].values())
            if calls and out["errori"] == calls:
                raise ProviderError(f"notizie: nessuna fonte ha risposto ({out['titoli']})")
            res: dict[str, Any] = {"nuove": out["nuove"], "errori": out["errori"]}
            if fh_adapter is not None:  # date dei prossimi risultati (ADR 0052)
                res["risultati"] = ingest_earnings(repo, watchlist, fh_adapter, now)
            return res

        jobs.append(JobSpec("news", Mode.LATEST, with_repo(news_job)))

        # Classificazione AI delle notizie nuove (ADR 0038): si registrano gli esiti del
        # blocco della notte prima e si manda quello di stanotte. L'AI non ferma mai i dati.
        if settings.anthropic_api_key and settings.news_ai_enabled:

            def news_ai_job(repo: Repository, day: date) -> dict[str, Any]:
                client = AnthropicStructured(settings.anthropic_api_key)
                collected = collect_news(repo, client, settings, now)
                try:
                    sent = submit_news(repo, client, settings, watchlist, now)
                except Exception as exc:  # l'AI non deve mai fermare gli aggiornamenti
                    sent = {"inviato": False, "motivo": f"invio non riuscito: {exc}"}
                return {"esiti": collected, "invio": sent}

            jobs.append(JobSpec("news_ai", Mode.LATEST, with_repo(news_ai_job)))

    # Schede decisionali (Fase 5.1, ADR 0025): dopo prezzi, bilanci e tassi della notte.
    # Un titolo non valutabile non fa fallire il job: la sua scheda dice perche'.
    def decisions_job(repo: Repository, day: date) -> dict[str, Any]:
        out = run_decisions(repo, watchlist, now(), now, settings.equity_risk_premium)
        return {
            "schede": len(out["schede"]),
            "salvate": out["schede_salvate"],
            "non_valutabili": sum(1 for c in out["schede"] if c["judgment"] == "Non valutabile"),
        }

    jobs.append(JobSpec("decisions", Mode.LATEST, with_repo(decisions_job)))

    # Avvisi (Fase 5.3, ADR 0027): dopo le schede, un solo messaggio Telegram a notte e
    # solo se c'e' qualcosa di nuovo. Un invio fallito non fa fallire il job.
    def alerts_job(repo: Repository, day: date) -> dict[str, Any]:
        send = telegram_sender(settings) if settings.alerts_enabled else None
        out = run_alerts(repo, watchlist, now(), now, send, settings=settings)
        return {"nuovi": len(out["nuovi"]), "inviato": out["inviato"], "nota": out["nota"]}

    jobs.append(JobSpec("alerts", Mode.LATEST, with_repo(alerts_job)))

    # Commenti dell'AI alle schede (Fase 5.5, ADR 0029): ogni notte si registrano gli esiti
    # degli invii in blocco; il venerdi' si inviano le schede cambiate. Solo con la chiave.
    if settings.anthropic_api_key:

        def ai_comments_job(repo: Repository, day: date) -> dict[str, Any]:
            client = AnthropicStructured(settings.anthropic_api_key)
            collected = collect_batches(repo, client, settings, now)
            sent: dict[str, Any] = {"inviato": False, "motivo": "spenti (IIP_AI_WEEKLY_COMMENTS)"}
            if settings.ai_weekly_comments:
                try:
                    sent = submit_weekly(repo, client, settings, now)
                except Exception as exc:  # l'AI non deve mai fermare gli aggiornamenti
                    sent = {"inviato": False, "motivo": f"invio non riuscito: {exc}"}
            return {"esiti": collected, "invio": sent}

        jobs.append(JobSpec("ai_comments", Mode.LATEST, with_repo(ai_comments_job)))

    # Report settimanale (Fase 5.6, ADR 0037): il venerdi' sera dopo l'aggiornamento si
    # preparano i fatti e si invia il commento a Claude; il sabato mattina parte il
    # messaggio (il worker controlla ogni mezz'ora). Funziona anche senza la chiave di Claude.
    if settings.weekly_report_enabled:

        def weekly_report_job(repo: Repository, day: date) -> dict[str, Any]:
            client = (
                AnthropicStructured(settings.anthropic_api_key)
                if settings.anthropic_api_key
                else None
            )
            prepared = prepare_weekly(repo, watchlist, settings, client, now)
            delivered = deliver_weekly(repo, settings, client, now, telegram_sender(settings))
            return {"preparazione": prepared, "invio": delivered}

        jobs.append(
            JobSpec("weekly_report", Mode.LATEST, with_repo(weekly_report_job), weekdays_only=False)
        )

    # Copia i maestri (ADR 0091-0092): dopo ogni scadenza trimestrale dei 13F (45 giorni
    # dalla fine del trimestre) si riscaricano i depositi nuovi. Il primo scarico, lungo,
    # resta a mano con `iip maestri`.
    if "@" in settings.sec_user_agent:

        def masters_job(repo: Repository, day: date) -> dict[str, Any]:
            from iip.analysis.masters import MODEL as MASTERS_MODEL  # noqa: PLC0415
            from iip.dal.adapters import openfigi, sec_13f  # noqa: PLC0415
            from iip.engines.modes.notice import masters_due  # noqa: PLC0415
            from iip.jobs.masters import MastersDownloader  # noqa: PLC0415

            runs = repo.calc_runs(limit=1, model_name=MASTERS_MODEL)
            last = runs[0].finished_at.date() if runs and runs[0].finished_at else None
            if not masters_due(day, last):
                return {
                    "eseguito": False,
                    "motivo": "lancia `iip maestri` una volta"
                    if last is None
                    else "nessuna nuova scadenza dei 13F",
                }
            dl = MastersDownloader(
                repo,
                sec_13f.Sec13fAdapter(settings.sec_user_agent),
                openfigi.OpenFigiAdapter(),
                yahoo_only,
                now,
            )
            out = dl.run(Path(settings.watchlist_path).parent)
            return {
                "eseguito": True,
                "gestori": len(out["gestori"]),
                "titoli_con_prezzi": out["titoli_con_prezzi"],
            }

        jobs.append(JobSpec("masters_13f", Mode.LATEST, with_repo(masters_job)))

    # Promemoria delle modalita' guidate (ADR 0092): cambio di strategia nel satellite e
    # "Cosa fare questo mese" con la pagella, su Telegram.
    def modes_notices_job(repo: Repository, day: date) -> dict[str, Any]:
        from iip.analysis import operational, paper  # noqa: PLC0415
        from iip.analysis.modes_notice import run_notices  # noqa: PLC0415

        def occasions() -> list[dict[str, Any]]:
            t = now()
            try:
                held = paper.holdings_eur(repo, watchlist, t, settings)
                rows: list[dict[str, Any]] = operational.operational_watchlist(
                    repo, watchlist, t, operational.rules_from(settings), held
                )["titoli"]
            except (LookupError, ValueError):
                return []
            return rows

        send = telegram_sender(settings) if settings.alerts_enabled else None
        return run_notices(
            repo, watchlist, Path(settings.watchlist_path).parent, now, send, occasions
        )

    jobs.append(
        JobSpec("modes_notices", Mode.LATEST, with_repo(modes_notices_job), weekdays_only=False)
    )

    # Backup cifrato, per ultimo, cosi' include gli aggiornamenti della notte.
    passphrase = Path(settings.backup_passphrase_file)
    if passphrase.is_file():

        def backup_job(day: date) -> dict[str, Any]:
            path = backup.create_backup(
                settings.database_url,
                Path(settings.backup_dir),
                passphrase,
                now(),
                settings.pg_bin_dir,
            )
            removed = backup.rotate(Path(settings.backup_dir))
            out: dict[str, Any] = {
                "file": path.name,
                "size": path.stat().st_size,
                "removed": len(removed),
            }
            if settings.backup_copy_dir:
                # Seconda copia fuori dal disco (ADR 0020). Se non riesce il job risulta
                # fallito: il controllo di salute lo segnala e la sera dopo si ritenta.
                copy_dir = Path(settings.backup_copy_dir)
                backup.copy_backup(path, copy_dir)
                out["copy_removed"] = len(backup.rotate(copy_dir))
                out["copied"] = True
            return out

        jobs.append(JobSpec("backup", Mode.LATEST, backup_job, weekdays_only=False))

        # Prova di ripristino (ADR 0093): una volta al mese l'ultimo backup viene ripristinato
        # in un database di prova e contato; se non riesce il job fallisce e il controllo di
        # salute lo segnala su Telegram.
        def restore_test_job(day: date) -> dict[str, Any]:
            with session_factory() as s, s.begin():
                last = Repository(s).calc_runs(limit=1, model_name=RESTORE_MODEL)
            when = (last[0].finished_at or last[0].started_at) if last else None
            if when is not None and (now() - when).days < RESTORE_EVERY_DAYS:
                return {"saltata": f"ultima prova il {when:%Y-%m-%d}"}
            path = backup.latest_backup(Path(settings.backup_dir))
            if path is None:
                raise backup.BackupError("nessun backup da provare")
            started = now()
            out = backup.restore_check(path, settings.database_url, passphrase, settings.pg_bin_dir)
            with session_factory() as s, s.begin():
                Repository(s).save_calc_run(
                    RESTORE_MODEL, "1.0", {"tabelle": list(backup.CHECK_TABLES)},
                    {"file": path.name}, out, started, now(),
                )  # fmt: skip
            return out

        jobs.append(JobSpec("restore_test", Mode.LATEST, restore_test_job, weekdays_only=False))
    else:
        disabled.append(f"backup: file della passphrase {passphrase} assente")
    return jobs, disabled
