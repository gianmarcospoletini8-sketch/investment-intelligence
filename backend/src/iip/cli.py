"""Comandi della piattaforma: ``iip <comando>``.

- ``check-sources``: verifica le fonti reali (primo avvio).
- ``run-jobs [--forza]``: esegue una volta i job dovuti, recuperando i giorni persi.
- ``worker``: esegue i job all'avvio e poi ogni sera alle 23:00 (ora italiana); dopo ogni
  esecuzione fa il controllo di salute e, se configurato, lo invia su Telegram (ADR 0020).
- ``salute [--invia]``: controllo di salute degli aggiornamenti automatici, subito.
- ``telegram-chat-id``: mostra l'id della chat da mettere in ``IIP_TELEGRAM_CHAT_ID``.
- ``backup`` / ``restore FILE``: backup cifrato e ripristino.
- ``fondamentali SOGGETTO [--as-of AAAA-MM-GG]``: bilanci normalizzati, indici e valori
  storici di riferimento in JSON, con i soli dati noti alla data indicata.
- ``valuta TITOLO [--as-of AAAA-MM-GG]``: WACC, DCF Bear/Base/Bull, sensitivita', DCF
  inverso e DDM con i dati noti alla data; il calcolo viene registrato in ``calc_run``.
- ``multipli TITOLO [--peers A,B,C] [--as-of AAAA-MM-GG]``: multipli del titolo e dei
  concorrenti, valori impliciti alla mediana e ai quartili; registrato in ``calc_run``.
- ``serie TITOLO [--as-of AAAA-MM-GG] [--anni N] [--eur]``: rendimenti totali calcolati da
  prezzi grezzi, split e dividendi noti alla data; buchi, qualita', capitalizzazione e TTM.
- ``tecnica TITOLO [--as-of AAAA-MM-GG] [--anni N]``: indicatori tecnici (ultimi valori,
  assestamento, riferimenti) su prezzi rettificati con i dati noti alla data.
- ``statistiche TITOLO [--as-of AAAA-MM-GG] [--anni N]``: rendimento, volatilita', Sharpe,
  Sortino e drawdown con intervalli di confidenza; regressioni a fattori Fama-French.
- ``fattori [--as-of AAAA-MM-GG]``: punteggi fattoriali dei titoli della watchlist.
- ``backtest FILE [--apri-cassaforte] [--as-of AAAA-MM-GG] [--completo]``: backtest di una
  strategia descritta in JSON (vedi config/backtest_esempio.json) con universo storico,
  esecuzione il giorno dopo, costi e imposte, walk-forward, Sharpe deflazionato e
  probabilita' di sovradattamento; registrato in ``calc_run``.
- ``portafoglio FILE [--as-of AAAA-MM-GG] [--completo]``: ricostruisce giorno per giorno
  un portafoglio modello descritto in JSON (vedi config/portafoglio_esempio.json): valore in
  euro, posizioni, costi, confronto con il benchmark (Fase 4.1, ADR 0019).
- ``screener FILE [--as-of AAAA-MM-GG]``: applica le regole di uno screen JSON (vedi
  config/screener_esempio.json) ai titoli della watchlist: chi passa, chi no e perche', chi
  non e' valutabile, con punteggi e confidenza; registrato in ``calc_run``.
- ``decisione [TITOLO ...] [--as-of AAAA-MM-GG] [--completo]``: scheda decisionale dei
  titoli della watchlist (pilastri, zona di prezzo, prezzo di ingresso, giudizio e
  confidenza; ADR 0025), salvata nello storico se qualcosa e' cambiato.
- ``taratura [--anni N]``: rigioca le schede a fine mese degli ultimi N anni (10 se non
  indicato) con i soli dati noti allora e misura quante volte le regole avrebbero detto
  "compra" e cosa e' successo nei 12 mesi dopo (ADR 0031).
- ``taratura --storico``: come sopra ma con l'universo storico (ADR 0032): a ogni fine
  mese i titoli del campione che erano nell'S&P 500 e gli ETF dell'elenco (fino a 16 anni).
- ``taratura --lordo``: simulazione senza imposte italiane e bollo (di norma incluse,
  ADR 0042).
- ``promemoria-mese [--invia]``: il promemoria "Cosa fare questo mese" della modalita'
  scelta, con la pagella dell'Arena; senza ``--invia`` lo mostra soltanto (ADR 0092).
- ``maestri``: scarica i portafogli 13F dei grandi gestori di ``config/maestri.json`` e i
  prezzi dei loro titoli, per la strategia "Copia i maestri" (ADR 0091).
- ``universo-storico [--campione N] [--limite-tiingo N] [--riprova]``: sceglie 300 titoli
  tra gli ex e attuali componenti dell'S&P 500 dal 2010, scarica prezzi (Tiingo entro il
  limite mensile gratuito, Yahoo), bilanci SEC ed ETF dell'elenco. Si puo' rilanciare.
- ``storico-decisioni TITOLO``: schede salvate del titolo e perche' il valore Base e'
  cambiato (crescita, margini, WACC, ...).
- ``operativa [--as-of AAAA-MM-GG]``: watchlist operativa (ADR 0026): prezzo di ingresso
  tuo o calcolato, distanza dal prezzo attuale e quanto comprare (peso, euro, azioni).
- ``ingresso TITOLO PREZZO [--nota TESTO]`` / ``ingresso TITOLO --togli``: scrive o toglie
  il tuo prezzo di ingresso, nella valuta di quotazione.
- ``avvisi [--invia]``: avvisi della notte (zona di ingresso, il tuo prezzo di ingresso,
  giudizio, valore Base, correlazioni; ADR 0027). Senza ``--invia`` li mostra soltanto;
  con ``--invia`` li manda su Telegram e li registra, come il job notturno.
- ``simulato``: portafoglio simulato in avanti (ADR 0028): valore, posizioni, ordini,
  confronto con il benchmark e rischio. Gli ordini si scrivono dalla pagina o dal diario.
- ``diario``: decisioni registrate con le revisioni a 3, 6 e 12 mesi.
- ``commento TITOLO [--forza]``: commento di Claude alla scheda (Sonnet; ADR 0029). Se i
  dati non sono cambiati dall'ultimo commento, lo riusa senza chiamare Claude.
- ``avvocato TITOLO [--opus]``: avvocato del diavolo con pre-mortem sulla scheda.
- ``prova-modelli [--titoli N]``: prova alla cieca Haiku/Sonnet/Opus su N titoli (10); i
  voti si danno nella pagina "Prova modelli".
- ``commenti-settimanali [--invia]``: registra gli esiti degli invii in blocco; con
  ``--invia`` manda subito in blocco le schede cambiate, anche se non e' venerdi'.
- ``notizie [TITOLO ...] [--storico] [--anni N]``: scarica le notizie dei titoli (comunicati
  SEC 8-K/6-K, Finnhub, Yahoo; ADR 0035), come il job notturno. Con ``--storico`` legge
  anche i comunicati SEC degli ultimi N anni (20 se non indicato).
- ``impatto-notizie [TITOLO] [--anni N]``: quanto i comunicati ufficiali muovono il prezzo
  (studio degli eventi, ADR 0036): per un titolo, o per tutti insieme (registrato in
  ``calc_run``).
- ``notizie-ai [TITOLO ...] [--subito] [--forza]``: classificazione AI delle notizie nuove
  (ADR 0038): registra gli esiti dei blocchi terminati e manda in blocco le notizie degli
  ultimi giorni non ancora lette; ``--subito`` le classifica subito (prezzo pieno),
  ``--forza`` invia anche se il blocco di oggi e' gia' partito.
- ``segmenti [TITOLO ...]``: legge i bilanci annuali SEC non ancora letti e salva ricavi e
  utile per segmento (ADR 0069), come il job notturno.
- ``rischi [TITOLO ...] [--ai]``: legge i 10-K non ancora letti e salva la sezione dei rischi
  (ADR 0072); con ``--ai`` fa riassumere a Claude Haiku i paragrafi nuovi.
- ``anagrafiche``: scarica subito il codice di settore SIC delle societa' SEC (watchlist e
  universo storico) per i concorrenti automatici (ADR 0073).
- ``compensi [TITOLO ...]``: legge le deleghe DEF 14A non ancora lette e salva la tabella
  compensi contro risultati (ADR 0074), come il job notturno.
- ``insider [--trimestri N] [--rileggi]``: scarica i data set trimestrali SEC dei moduli 4
  e 5 per i titoli USA della watchlist (ADR 0125); ``--rileggi`` rilegge anche i trimestri
  gia' letti (utile dopo aver aggiunto titoli).
- ``salute-mercato``: ricalcola subito la salute del mercato (ADR 0075) con i prezzi gia'
  salvati.
- ``trimestrali``: aggiorna subito la stagione delle trimestrali dai frames SEC (ADR 0090).
- ``sotp FILE``: somma delle parti da un file JSON di segmenti (vedi config/sotp_esempio.json).
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import time
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from iip.ai import decision_ai
from iip.ai.analyst import BudgetExceededError
from iip.ai.llm import AnthropicStructured
from iip.analysis import (
    alerts,
    calibration,
    decision,
    operational,
    paper,
    portfolio,
    reports,
    weekly_report,
)
from iip.analysis.backtest import compact, run_backtest
from iip.analysis.screener import run_screener
from iip.config import Settings
from iip.core.ucits_catalog import load_ucits_catalog
from iip.core.watchlist import load_watchlist
from iip.dal import notify
from iip.db.repository import Repository
from iip.db.runs import DbRunStore
from iip.engines.backtest.study import StudySpec
from iip.engines.portfolio.spec import PortfolioSpec
from iip.engines.screener.spec import ScreenSpec
from iip.engines.valuation.sotp import SotpInput, run_sotp
from iip.jobs import backup, health_check
from iip.jobs.check_sources import check_all
from iip.jobs.health import format_message
from iip.jobs.scheduler import JobSpec, next_run_at, run_due
from iip.jobs.tasks import build_jobs, telegram_sender

log = logging.getLogger("iip")
POLL_EVERY = timedelta(minutes=30)


def _now() -> datetime:
    return datetime.now(UTC)


def _run_once(settings: Settings, force: bool = False, report_health: bool = False) -> int:
    engine = create_engine(settings.database_url, pool_pre_ping=True)
    sf = sessionmaker(engine)
    jobs, disabled = build_jobs(settings, load_watchlist(Path(settings.watchlist_path)), sf)
    for reason in disabled:
        log.warning("job non attivo: %s", reason)
    failures = 0
    for rep in run_due(jobs, DbRunStore(sf), _now, force=force):
        log.info(
            "%s: eseguiti %s, falliti %s, giorni non recuperabili %s",
            rep.job,
            [d.isoformat() for d in rep.ran],
            rep.failed,
            [d.isoformat() for d in rep.unrecoverable],
        )
        failures += len(rep.failed)
    if report_health:
        _health(settings, sf, jobs, disabled)
    engine.dispose()
    return 1 if failures else 0


def _storico_dir(settings: Settings) -> Path:
    return Path(settings.watchlist_path).parent / "storico"


def _masters(settings: Settings) -> int:
    """``iip maestri``: portafogli 13F dei grandi gestori e prezzi dei loro titoli (ADR 0091)."""
    from iip.dal.adapters import openfigi, sec_13f, yahoo  # noqa: PLC0415
    from iip.jobs.masters import MastersDownloader, format_summary  # noqa: PLC0415

    if "@" not in settings.sec_user_agent:
        print("Serve IIP_SEC_USER_AGENT con un contatto email nel file .env", file=sys.stderr)  # noqa: T201
        return 1
    engine = create_engine(settings.database_url, pool_pre_ping=True)
    try:
        with sessionmaker(engine)() as session:
            repo = Repository(session)
            ya = yahoo.YahooAdapter()
            repo.upsert_source(ya.info)
            dl = MastersDownloader(
                repo,
                sec_13f.Sec13fAdapter(settings.sec_user_agent),
                openfigi.OpenFigiAdapter(),
                {"yfinance": ya},
                _now,
                lambda line: print(line, flush=True),  # noqa: T201
            )
            out = dl.run(Path(settings.watchlist_path).parent, checkpoint=session.commit)
            session.commit()
    finally:
        engine.dispose()
    print(format_summary(out))  # noqa: T201
    return 0


def _modes_notice(settings: Settings, really: bool) -> int:
    """``iip promemoria-mese``: mostra (o manda con --invia) il promemoria del mese della
    modalita' scelta, con la pagella dell'Arena (ADR 0092)."""
    from iip.analysis.modes_notice import run_notices  # noqa: PLC0415

    def show(text: str) -> None:
        print(text + "\n")  # noqa: T201

    def send(text: str) -> None:
        notify.send_telegram(settings.telegram_bot_token, settings.telegram_chat_id, text)

    wl = load_watchlist(Path(settings.watchlist_path))
    engine = create_engine(settings.database_url, pool_pre_ping=True)
    try:
        with sessionmaker(engine)() as session:
            out = run_notices(
                Repository(session),
                wl,
                Path(settings.watchlist_path).parent,
                _now,
                send if really else show,
                force_monthly=True,
            )
            if really:
                session.commit()
            else:
                session.rollback()
    finally:
        engine.dispose()
    if out.get("nota"):
        print(out["nota"])  # noqa: T201
    for e in out.get("errori", []):
        print(f"Errore: {e}", file=sys.stderr)  # noqa: T201
    return 0


def _historical(settings: Settings, args: argparse.Namespace) -> int:
    """``iip universo-storico``: scarica a rate titoli, bilanci ed ETF (ADR 0032)."""
    from iip.dal.adapters import sec_edgar, sec_listings, tiingo, yahoo  # noqa: PLC0415
    from iip.dal.contracts import Provider  # noqa: PLC0415
    from iip.jobs.historical import (  # noqa: PLC0415
        ETF_FILE,
        MEMBERSHIP_FILE,
        HistoricalDownloader,
        format_summary,
    )

    if "@" not in settings.sec_user_agent:
        print("Serve IIP_SEC_USER_AGENT con un contatto email nel file .env", file=sys.stderr)  # noqa: T201
        return 1
    prices: dict[str, Provider] = {"yfinance": yahoo.YahooAdapter()}
    if settings.tiingo_token:
        prices["tiingo"] = tiingo.TiingoAdapter(settings.tiingo_token)
    else:
        print("IIP_TIINGO_TOKEN mancante: solo titoli ancora quotati (Yahoo)", file=sys.stderr)  # noqa: T201
    folder = _storico_dir(settings)
    engine = create_engine(settings.database_url, pool_pre_ping=True)
    try:
        with sessionmaker(engine)() as session:
            repo = Repository(session)
            for adapter in prices.values():
                repo.upsert_source(adapter.info)
            repo.upsert_source(sec_edgar.INFO)
            dl = HistoricalDownloader(
                repo,
                load_watchlist(Path(settings.watchlist_path)),
                prices,
                sec_edgar.SecEdgarAdapter(settings.sec_user_agent),
                sec_listings.SecListingsAdapter(settings.sec_user_agent),
                _now,
                args.limite_tiingo,
                lambda line: print(line, flush=True),  # noqa: T201
            )
            out = dl.run(
                folder / MEMBERSHIP_FILE,
                folder / ETF_FILE,
                args.campione,
                retry=args.riprova,
                checkpoint=session.commit,
            )
            session.commit()
    finally:
        engine.dispose()
    print(format_summary(out))  # noqa: T201
    return 0


def _news(settings: Settings, args: argparse.Namespace) -> int:
    """``iip notizie``: scarica le notizie dei titoli (ADR 0035)."""
    from iip.dal.adapters import finnhub, sec_filings, yahoo_news  # noqa: PLC0415
    from iip.jobs.news import NewsSources, ingest_news  # noqa: PLC0415

    sources = NewsSources(yahoo=yahoo_news.YahooNewsAdapter())
    if "@" in settings.sec_user_agent:
        sources.sec = sec_filings.SecFilingsAdapter(settings.sec_user_agent)
    else:
        print("IIP_SEC_USER_AGENT senza email: niente comunicati SEC", file=sys.stderr)  # noqa: T201
    if settings.finnhub_api_key:
        sources.finnhub = finnhub.FinnhubAdapter(settings.finnhub_api_key)
    else:
        print("IIP_FINNHUB_API_KEY mancante: niente notizie Finnhub", file=sys.stderr)  # noqa: T201
    since = None
    if args.storico:
        since = _now().date() - timedelta(days=round(365.25 * max(1, args.anni)))
    engine = create_engine(settings.database_url, pool_pre_ping=True)
    try:
        with sessionmaker(engine)() as session, session.begin():
            repo = Repository(session)
            for info in (sec_filings.INFO, finnhub.INFO, yahoo_news.INFO):
                repo.upsert_source(info)
            out = ingest_news(
                repo,
                load_watchlist(Path(settings.watchlist_path)),
                sources,
                _now,
                only=args.instruments or None,
                sec_history_since=since,
                progress=lambda line: print(line, flush=True),  # noqa: T201
            )
    finally:
        engine.dispose()
    print(json.dumps({"nuove": out["nuove"], "errori": out["errori"]}, ensure_ascii=False))  # noqa: T201
    return 0


def _segments(settings: Settings, args: argparse.Namespace) -> int:
    """``iip segmenti``: ricavi e utile per segmento dai bilanci SEC (ADR 0069)."""
    from iip.analysis.segments import ingest_segments  # noqa: PLC0415
    from iip.dal.adapters import sec_segments  # noqa: PLC0415

    if "@" not in settings.sec_user_agent:
        print("IIP_SEC_USER_AGENT senza email: impossibile leggere i bilanci SEC", file=sys.stderr)  # noqa: T201
        return 1
    adapter = sec_segments.SecSegmentsAdapter(settings.sec_user_agent)
    engine = create_engine(settings.database_url, pool_pre_ping=True)
    try:
        with sessionmaker(engine)() as session, session.begin():
            repo = Repository(session)
            repo.upsert_source(sec_segments.INFO)
            out = ingest_segments(
                repo,
                load_watchlist(Path(settings.watchlist_path)),
                adapter,
                _now,
                only=args.instruments or None,
            )
    finally:
        engine.dispose()
    print(json.dumps(out, ensure_ascii=False, indent=1))  # noqa: T201
    return 0


def _insider(settings: Settings, args: argparse.Namespace) -> int:
    """``iip insider``: operazioni degli insider dai data set SEC (ADR 0125)."""
    from iip.analysis.insider import ingest_insider  # noqa: PLC0415
    from iip.dal.adapters import sec_insider  # noqa: PLC0415

    if "@" not in settings.sec_user_agent:
        print("IIP_SEC_USER_AGENT senza email: impossibile leggere i dati SEC", file=sys.stderr)  # noqa: T201
        return 1
    adapter = sec_insider.SecInsiderAdapter(settings.sec_user_agent)
    engine = create_engine(settings.database_url, pool_pre_ping=True)
    try:
        with sessionmaker(engine)() as session, session.begin():
            repo = Repository(session)
            repo.upsert_source(sec_insider.INFO)
            out = ingest_insider(
                repo,
                load_watchlist(Path(settings.watchlist_path)),
                adapter,
                _now,
                quarters=args.trimestri,
                reread=args.rileggi,
                max_per_run=args.trimestri,
            )
    finally:
        engine.dispose()
    print(json.dumps(out, ensure_ascii=False, indent=1))  # noqa: T201
    return 0


def _pay(settings: Settings, args: argparse.Namespace) -> int:
    """``iip compensi``: compensi del capo azienda contro rendimento (ADR 0074)."""
    from iip.analysis.pay import ingest_pay  # noqa: PLC0415
    from iip.dal.adapters import sec_pay  # noqa: PLC0415

    if "@" not in settings.sec_user_agent:
        print("IIP_SEC_USER_AGENT senza email: impossibile leggere le deleghe SEC", file=sys.stderr)  # noqa: T201
        return 1
    adapter = sec_pay.SecPayAdapter(settings.sec_user_agent)
    engine = create_engine(settings.database_url, pool_pre_ping=True)
    try:
        with sessionmaker(engine)() as session, session.begin():
            repo = Repository(session)
            repo.upsert_source(sec_pay.INFO)
            out = ingest_pay(
                repo,
                load_watchlist(Path(settings.watchlist_path)),
                adapter,
                _now,
                only=args.instruments or None,
            )
    finally:
        engine.dispose()
    print(json.dumps(out, ensure_ascii=False, indent=1))  # noqa: T201
    return 0


def _earnings_season(settings: Settings) -> int:
    """``iip trimestrali``: stagione delle trimestrali dai frames SEC (ADR 0090)."""
    from iip.analysis.earnings_season import run  # noqa: PLC0415
    from iip.dal.adapters import sec_frames  # noqa: PLC0415

    if "@" not in settings.sec_user_agent:
        print("IIP_SEC_USER_AGENT senza email: impossibile leggere i dati SEC", file=sys.stderr)  # noqa: T201
        return 1
    engine = create_engine(settings.database_url, pool_pre_ping=True)
    try:
        with sessionmaker(engine)() as session, session.begin():
            repo = Repository(session)
            repo.upsert_source(sec_frames.INFO)
            out = run(
                repo,
                load_watchlist(Path(settings.watchlist_path)),
                sec_frames.SecFramesAdapter(settings.sec_user_agent),
                _now,
            )
    finally:
        engine.dispose()
    print(json.dumps(out, ensure_ascii=False, indent=1))  # noqa: T201
    return 0


def _breadth(settings: Settings) -> int:
    """``iip salute-mercato``: partecipazione dei titoli dell'S&P 500 (ADR 0075)."""
    from iip.analysis import breadth  # noqa: PLC0415

    engine = create_engine(settings.database_url, pool_pre_ping=True)
    try:
        with sessionmaker(engine)() as session, session.begin():
            out = breadth.run(
                Repository(session), load_watchlist(Path(settings.watchlist_path)), _now
            )
    finally:
        engine.dispose()
    print(json.dumps(out, ensure_ascii=False, indent=1))  # noqa: T201
    return 0


def _risks(settings: Settings, args: argparse.Namespace) -> int:
    """``iip rischi``: fattori di rischio dei 10-K (ADR 0072)."""
    from iip.ai.llm import AnthropicStructured  # noqa: PLC0415
    from iip.analysis.risks import ingest_risks, summarize  # noqa: PLC0415
    from iip.dal.adapters import sec_risks  # noqa: PLC0415

    if "@" not in settings.sec_user_agent:
        print("IIP_SEC_USER_AGENT senza email: impossibile leggere i 10-K", file=sys.stderr)  # noqa: T201
        return 1
    wl = load_watchlist(Path(settings.watchlist_path))
    engine = create_engine(settings.database_url, pool_pre_ping=True)
    try:
        with sessionmaker(engine)() as session, session.begin():
            repo = Repository(session)
            repo.upsert_source(sec_risks.INFO)
            adapter = sec_risks.SecRisksAdapter(settings.sec_user_agent)
            out = ingest_risks(repo, wl, adapter, _now, only=args.instruments or None)
            if args.ai:
                if not settings.anthropic_api_key:
                    print("ANTHROPIC_API_KEY mancante: niente riassunti", file=sys.stderr)  # noqa: T201
                else:
                    client = AnthropicStructured(settings.anthropic_api_key)
                    out["riassunti"] = summarize(repo, client, settings, wl, _now)
    finally:
        engine.dispose()
    print(json.dumps(out, ensure_ascii=False, indent=1))  # noqa: T201
    return 0


def _profiles(settings: Settings) -> int:
    """``iip anagrafiche``: codice SIC delle societa' SEC (ADR 0073)."""
    from iip.analysis.peers import ingest_profiles, profile_targets  # noqa: PLC0415
    from iip.dal.adapters import sec_profile  # noqa: PLC0415

    if "@" not in settings.sec_user_agent:
        print("IIP_SEC_USER_AGENT senza email: impossibile leggere la SEC", file=sys.stderr)  # noqa: T201
        return 1
    engine = create_engine(settings.database_url, pool_pre_ping=True)
    try:
        with sessionmaker(engine)() as session, session.begin():
            repo = Repository(session)
            repo.upsert_source(sec_profile.INFO)
            items = profile_targets(repo, load_watchlist(Path(settings.watchlist_path)))
            adapter = sec_profile.SecProfileAdapter(settings.sec_user_agent)
            out = ingest_profiles(repo, items, adapter, _now)
    finally:
        engine.dispose()
    print(json.dumps(out, ensure_ascii=False))  # noqa: T201
    return 0


def _news_impact(settings: Settings, args: argparse.Namespace) -> int:
    """``iip impatto-notizie``: studio degli eventi sui comunicati (ADR 0036)."""
    from iip.analysis import news_impact  # noqa: PLC0415

    engine = create_engine(settings.database_url, pool_pre_ping=True)
    wl = load_watchlist(Path(settings.watchlist_path))
    try:
        with sessionmaker(engine)() as session, session.begin():
            repo = Repository(session)
            if args.instrument:
                out = news_impact.impact_report(
                    repo, wl, args.instrument.upper(), _now(), args.anni
                )
                out.pop("eventi_recenti", None)
            else:
                out = news_impact.impact_overview(repo, wl, _now(), _now, args.anni)
    except (LookupError, ValueError) as exc:
        print(f"non possibile: {exc}", file=sys.stderr)  # noqa: T201
        return 1
    finally:
        engine.dispose()
    print("\n".join(out["lettura"]))  # noqa: T201
    print(json.dumps(out, indent=2, ensure_ascii=False))  # noqa: T201
    return 0


def _news_ai(settings: Settings, args: argparse.Namespace) -> int:
    """``iip notizie-ai``: classificazione AI delle notizie nuove (ADR 0038)."""
    from iip.ai import news_ai  # noqa: PLC0415

    if not settings.anthropic_api_key:
        print("IIP_ANTHROPIC_API_KEY mancante: niente classificazione", file=sys.stderr)  # noqa: T201
        return 1
    client = AnthropicStructured(settings.anthropic_api_key)
    engine = create_engine(settings.database_url, pool_pre_ping=True)
    wl = load_watchlist(Path(settings.watchlist_path))
    only = [x.upper() for x in args.instruments] or None
    try:
        with sessionmaker(engine)() as session, session.begin():
            repo = Repository(session)
            out: dict[str, Any] = {"esiti": news_ai.collect_news(repo, client, settings, _now)}
            if args.subito:
                out["subito"] = news_ai.classify_now(repo, client, settings, wl, _now, only)
            else:
                out["invio"] = news_ai.submit_news(
                    repo, client, settings, wl, _now, only, force=args.forza
                )
            out["stato"] = news_ai.labels_status(repo, settings, _now())
    finally:
        engine.dispose()
    print(json.dumps(out, indent=2, ensure_ascii=False, default=str))  # noqa: T201
    return 0


def _health(
    settings: Settings,
    sf: sessionmaker[Session],
    jobs: list[JobSpec],
    disabled: list[str],
    send: bool = True,
    force: bool = False,
) -> bool:
    """Controllo di salute; un errore qui non deve mai fermare il worker."""
    try:
        report = health_check.collect(settings, sf, jobs, disabled, _now())
    except Exception as exc:  # noqa: BLE001
        log.warning("controllo di salute non riuscito: %s", exc)
        return False
    if send:
        log.info(health_check.deliver(settings, report, force=force))
    return report.ok


def _ai_client(settings: Settings) -> AnthropicStructured | None:
    return AnthropicStructured(settings.anthropic_api_key) if settings.anthropic_api_key else None


def _weekly_report(settings: Settings, force: bool, send_now: bool) -> int:
    """Prepara (se manca o con ``force``) e, con ``send_now``, invia il report (ADR 0037)."""
    engine = create_engine(settings.database_url, pool_pre_ping=True)
    client = _ai_client(settings)
    try:
        with sessionmaker(engine)() as session, session.begin():
            repo = Repository(session)
            wl = load_watchlist(Path(settings.watchlist_path))
            out: dict[str, Any] = {
                "preparazione": weekly_report.prepare_weekly(
                    repo, wl, settings, client, _now, force
                )
            }
            if send_now:
                out["invio"] = weekly_report.deliver_weekly(
                    repo, settings, client, _now, telegram_sender(settings), force=True
                )
            out["messaggio"] = weekly_report.report_view(repo, limit=1)["report"][0]["messaggio"]
    finally:
        engine.dispose()
    print(json.dumps(out, indent=2, ensure_ascii=False))  # noqa: T201
    return 0


def _poll_weekly(settings: Settings) -> None:
    """Tra un aggiornamento e l'altro: commento di Claude pronto e invio del sabato."""
    if not settings.weekly_report_enabled:
        return
    engine = create_engine(settings.database_url, pool_pre_ping=True)
    try:
        with sessionmaker(engine)() as session, session.begin():
            weekly_report.deliver_weekly(
                Repository(session), settings, _ai_client(settings), _now, telegram_sender(settings)
            )
    except Exception as exc:  # noqa: BLE001 - il controllo non deve fermare il worker
        log.warning("report settimanale: controllo non riuscito (%s)", exc)
    finally:
        engine.dispose()


def _worker(settings: Settings) -> None:
    _run_once(settings, report_health=True)  # recupero all'avvio del computer
    while True:
        target = next_run_at(_now())
        log.info("prossima esecuzione: %s", target.isoformat())
        # Attese brevi: se il computer va in sospensione, al risveglio si recupera subito.
        last_poll = _now()
        while _now() < target:
            time.sleep(60)
            if _now() - last_poll >= POLL_EVERY:
                last_poll = _now()
                _poll_weekly(settings)
        _run_once(settings, report_health=True)


def _ai_command(args: argparse.Namespace, settings: Settings) -> int:
    """Comandi dell'AI per le decisioni (Fase 5.5, ADR 0029)."""
    if not settings.anthropic_api_key:
        print("AI non configurata: inserire IIP_ANTHROPIC_API_KEY nel file .env", file=sys.stderr)  # noqa: T201
        return 1
    client = AnthropicStructured(settings.anthropic_api_key)
    engine = create_engine(settings.database_url, pool_pre_ping=True)
    out: Any
    try:
        with sessionmaker(engine)() as session, session.begin():
            repo = Repository(session)
            if args.cmd == "commento":
                row, reused = decision_ai.comment_card(
                    repo, client, settings, args.instrument.upper(), _now, args.forza
                )
                out = {**decision_ai.comment_json(row), "riusato": reused}
            elif args.cmd == "avvocato":
                row = decision_ai.devil_advocate(
                    repo, client, settings, args.instrument.upper(), _now, args.opus
                )
                out = decision_ai.comment_json(row)
            elif args.cmd == "prova-modelli":
                trial = decision_ai.run_trial(repo, client, settings, _now, args.titoli)
                view = decision_ai.trial_view(repo, trial)
                out = {
                    "prova": trial,
                    "titoli": [t["titolo"] for t in view["titoli"]],
                    "prossimo_passo": "dare i voti nella pagina Prova modelli",
                }
            else:
                out = {"esiti": decision_ai.collect_batches(repo, client, settings, _now)}
                if args.invia:
                    out["invio"] = decision_ai.submit_weekly(repo, client, settings, _now, True)
    except (BudgetExceededError, LookupError, ValueError) as exc:
        print(f"non possibile: {exc}", file=sys.stderr)  # noqa: T201
        return 1
    finally:
        engine.dispose()
    print(json.dumps(out, indent=2, ensure_ascii=False))  # noqa: T201
    return 0


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    # httpx scrive ogni URL a livello INFO, chiavi API comprese: nei log solo gli avvisi.
    for noisy in ("httpx", "httpcore"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    parser = argparse.ArgumentParser(prog="iip")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check-sources")
    rj = sub.add_parser("run-jobs")
    rj.add_argument(
        "--forza", action="store_true", help="esegue tutti i job anche se oggi sono gia' andati"
    )
    sub.add_parser("worker")
    sa = sub.add_parser("salute")
    sa.add_argument("--invia", action="store_true", help="invia il messaggio anche su Telegram")
    sub.add_parser("telegram-chat-id")
    sub.add_parser("backup")
    r = sub.add_parser("restore")
    r.add_argument("file", type=Path)
    f = sub.add_parser("fondamentali")
    f.add_argument("subject", help="es. CIK0000320193 oppure il LEI per gli emittenti ESEF")
    f.add_argument("--as-of", type=date.fromisoformat, default=None)
    v = sub.add_parser("valuta")
    v.add_argument("instrument", help="id del titolo nella watchlist, es. AAPL")
    v.add_argument("--as-of", type=date.fromisoformat, default=None)
    v.add_argument("--subject", default=None, help="CIK o LEI, se non e' nella watchlist")
    v.add_argument("--benchmark", default=None, help="id dell'indice per il beta")
    mu = sub.add_parser("multipli")
    mu.add_argument("instrument", help="id del titolo nella watchlist")
    mu.add_argument("--peers", default=None, help="concorrenti separati da virgola")
    mu.add_argument("--as-of", type=date.fromisoformat, default=None)
    se = sub.add_parser("serie")
    se.add_argument("instrument", help="id del titolo nella watchlist, es. AAPL")
    se.add_argument("--as-of", type=date.fromisoformat, default=None)
    se.add_argument("--anni", type=int, default=5, help="anni di storico (predefinito 5)")
    se.add_argument("--eur", action="store_true", help="aggiunge il rendimento in euro")
    te = sub.add_parser("tecnica")
    te.add_argument("instrument", help="id del titolo nella watchlist, es. AAPL")
    te.add_argument("--as-of", type=date.fromisoformat, default=None)
    te.add_argument("--anni", type=int, default=3, help="anni di storico (predefinito 3)")
    sta = sub.add_parser("statistiche")
    sta.add_argument("instrument", help="id del titolo nella watchlist, es. AAPL")
    sta.add_argument("--as-of", type=date.fromisoformat, default=None)
    sta.add_argument("--anni", type=int, default=5, help="anni di storico (predefinito 5)")
    fa = sub.add_parser("fattori")
    fa.add_argument("--as-of", type=date.fromisoformat, default=None)
    bt = sub.add_parser("backtest")
    bt.add_argument("file", type=Path, help="file JSON della strategia")
    bt.add_argument(
        "--apri-cassaforte",
        action="store_true",
        help="prova finale sull'ultimo periodo, da fare una sola volta a strategia decisa",
    )
    bt.add_argument("--as-of", type=date.fromisoformat, default=None)
    bt.add_argument("--completo", action="store_true", help="include le serie giornaliere")
    sc = sub.add_parser("screener")
    sc.add_argument("file", type=Path, help="file JSON dello screen")
    sc.add_argument("--as-of", type=date.fromisoformat, default=None)
    po = sub.add_parser("portafoglio")
    po.add_argument("file", type=Path, help="file JSON del portafoglio")
    po.add_argument("--as-of", type=date.fromisoformat, default=None)
    po.add_argument("--completo", action="store_true", help="include le serie giornaliere")
    de = sub.add_parser("decisione")
    de.add_argument("instruments", nargs="*", help="titoli (vuoto = tutta la watchlist)")
    de.add_argument("--as-of", type=date.fromisoformat, default=None)
    de.add_argument("--completo", action="store_true", help="schede complete in JSON")
    sub.add_parser("simulato")
    sub.add_parser("diario")
    cm = sub.add_parser("commento")
    cm.add_argument("instrument")
    cm.add_argument("--forza", action="store_true")
    adv = sub.add_parser("avvocato")
    adv.add_argument("instrument")
    adv.add_argument("--opus", action="store_true")
    pm = sub.add_parser("prova-modelli")
    pm.add_argument("--titoli", type=int, default=10)
    cs = sub.add_parser("commenti-settimanali")
    cs.add_argument("--invia", action="store_true")
    rs = sub.add_parser("report-settimanale")
    rs.add_argument("--forza", action="store_true", help="rifai i fatti della settimana")
    rs.add_argument("--invia", action="store_true", help="manda subito su Telegram")
    av = sub.add_parser("avvisi")
    av.add_argument("--invia", action="store_true", help="invia su Telegram e registra")
    op_ = sub.add_parser("operativa")
    op_.add_argument("--as-of", type=date.fromisoformat, default=None)
    ing = sub.add_parser("ingresso")
    ing.add_argument("instrument", help="id del titolo nella watchlist")
    ing.add_argument("price", nargs="?", type=float, default=None, help="prezzo di ingresso")
    ing.add_argument("--nota", default="")
    ing.add_argument("--togli", action="store_true", help="togli il tuo prezzo di ingresso")
    ta = sub.add_parser("taratura")
    ta.add_argument(
        "--anni", type=int, default=10, help="anni da rigiocare (1-10, 16 con --storico)"
    )
    ta.add_argument(
        "--storico",
        action="store_true",
        help="universo storico: titoli dell'S&P 500 alla data ed ETF dell'elenco (ADR 0032)",
    )
    ta.add_argument(
        "--lordo",
        action="store_true",
        help="simulazione senza imposte italiane e bollo (di norma incluse, ADR 0042)",
    )
    ta.add_argument(
        "--etf-europei",
        action="store_true",
        help="il modello ETF sceglie fra i 100 ETF europei di config/etf_ucits.json (ADR 0151)",
    )
    ta.add_argument(
        "--capitale",
        type=float,
        default=None,
        help="capitale della simulazione in euro (di norma IIP_PAPER_CAPITAL_EUR)",
    )
    sub.add_parser("maestri")
    pm = sub.add_parser("promemoria-mese")
    pm.add_argument("--invia", action="store_true", help="manda subito su Telegram e registra")
    us = sub.add_parser("universo-storico")
    us.add_argument("--campione", type=int, default=300, help="titoli del campione (300)")
    us.add_argument(
        "--limite-tiingo",
        type=int,
        default=480,
        help="simboli Tiingo al mese in tutto, watchlist compresa (piano gratuito: 500)",
    )
    us.add_argument(
        "--riprova", action="store_true", help="riprova anche i titoli scartati in precedenza"
    )
    sd = sub.add_parser("storico-decisioni")
    sd.add_argument("instrument", help="id del titolo nella watchlist")
    no = sub.add_parser("notizie")
    no.add_argument("instruments", nargs="*", help="id dei titoli (tutti se vuoto)")
    no.add_argument("--storico", action="store_true", help="anche i comunicati SEC piu' vecchi")
    no.add_argument("--anni", type=int, default=20, help="anni di comunicati SEC (20)")
    na = sub.add_parser("notizie-ai")
    na.add_argument("instruments", nargs="*", help="id dei titoli (tutti se vuoto)")
    na.add_argument("--subito", action="store_true", help="classifica subito, a prezzo pieno")
    na.add_argument("--forza", action="store_true", help="invia anche se oggi e' gia' partito")
    im = sub.add_parser("impatto-notizie")
    im.add_argument("instrument", nargs="?", default=None, help="id del titolo (tutti se vuoto)")
    im.add_argument("--anni", type=int, default=10, help="anni di prezzi e comunicati (10)")
    sg = sub.add_parser("segmenti")
    sg.add_argument("instruments", nargs="*", help="id dei titoli (tutti se vuoto)")
    sub.add_parser("salute-mercato")
    sub.add_parser("trimestrali")
    ins = sub.add_parser("insider")
    ins.add_argument("--trimestri", type=int, default=8, help="trimestri da leggere (1-40)")
    ins.add_argument("--rileggi", action="store_true", help="rilegge anche i trimestri gia' letti")
    cp = sub.add_parser("compensi")
    cp.add_argument("instruments", nargs="*", help="id dei titoli (tutti se vuoto)")
    rk = sub.add_parser("rischi")
    rk.add_argument("instruments", nargs="*", help="id dei titoli (tutti se vuoto)")
    rk.add_argument("--ai", action="store_true", help="riassunto AI dei paragrafi nuovi")
    sub.add_parser("anagrafiche")
    so = sub.add_parser("sotp")
    so.add_argument("file", type=Path, help="file JSON con i segmenti")
    args = parser.parse_args(argv)
    settings = Settings()
    if args.cmd == "check-sources":
        results = check_all(settings, _now().date())
        for c in results:
            print(f"{c.label} {c.source:14} {c.detail}")  # noqa: T201
        return 0 if all(c.ok for c in results) else 1
    if args.cmd == "notizie":
        return _news(settings, args)
    if args.cmd == "anagrafiche":
        return _profiles(settings)
    if args.cmd == "rischi":
        return _risks(settings, args)
    if args.cmd == "trimestrali":
        return _earnings_season(settings)
    if args.cmd == "salute-mercato":
        return _breadth(settings)
    if args.cmd == "insider":
        return _insider(settings, args)
    if args.cmd == "compensi":
        return _pay(settings, args)
    if args.cmd == "segmenti":
        return _segments(settings, args)
    if args.cmd == "impatto-notizie":
        return _news_impact(settings, args)
    if args.cmd == "notizie-ai":
        return _news_ai(settings, args)
    if args.cmd == "sotp":
        try:
            sotp_in = SotpInput.model_validate_json(args.file.read_text())
        except ValueError as exc:
            print(f"file SOTP non valido: {exc}", file=sys.stderr)  # noqa: T201
            return 1
        out = run_sotp(sotp_in).model_dump(mode="json")
        print(json.dumps(out, indent=2, ensure_ascii=False))  # noqa: T201
        return 0
    if args.cmd == "screener":
        try:
            screen = ScreenSpec.model_validate_json(args.file.read_text())
        except ValueError as exc:
            print(f"file dello screen non valido: {exc}", file=sys.stderr)  # noqa: T201
            return 1
        as_of = reports.end_of_day(args.as_of, _now)
        engine = create_engine(settings.database_url, pool_pre_ping=True)
        try:
            with sessionmaker(engine)() as session, session.begin():
                sc_report = run_screener(
                    Repository(session),
                    load_watchlist(Path(settings.watchlist_path)),
                    screen,
                    as_of,
                    _now,
                )
        except ValueError as exc:
            print(f"screener non possibile: {exc}", file=sys.stderr)  # noqa: T201
            return 1
        finally:
            engine.dispose()
        sc_report.pop("dettaglio", None)
        print(json.dumps(sc_report, indent=2, ensure_ascii=False))  # noqa: T201
        return 0
    if args.cmd in ("simulato", "diario"):
        engine = create_engine(settings.database_url, pool_pre_ping=True)
        try:
            with sessionmaker(engine)() as session, session.begin():
                repo = Repository(session)
                wl = load_watchlist(Path(settings.watchlist_path))
                t = reports.end_of_day(None, _now)
                rep = (
                    paper.paper_state(repo, wl, t, settings)
                    if args.cmd == "simulato"
                    else paper.journal_view(repo, wl, t, settings)
                )
        finally:
            engine.dispose()
        if args.cmd == "simulato":
            rep.pop("curve", None)
        print(json.dumps(rep, indent=2, ensure_ascii=False))  # noqa: T201
        return 0
    if args.cmd in ("commento", "avvocato", "prova-modelli", "commenti-settimanali"):
        return _ai_command(args, settings)
    if args.cmd == "report-settimanale":
        return _weekly_report(settings, args.forza, args.invia)
    if args.cmd == "avvisi":
        send = None
        if args.invia and settings.telegram_bot_token and settings.telegram_chat_id:

            def send(text: str) -> None:
                notify.send_telegram(settings.telegram_bot_token, settings.telegram_chat_id, text)

        engine = create_engine(settings.database_url, pool_pre_ping=True)
        try:
            with sessionmaker(engine)() as session, session.begin():
                res = alerts.run_alerts(
                    Repository(session),
                    load_watchlist(Path(settings.watchlist_path)),
                    reports.end_of_day(None, _now),
                    _now,
                    send,
                    save=args.invia,
                    settings=settings,
                )
        finally:
            engine.dispose()
        print(res["messaggio"] or "Nessun avviso nuovo.")  # noqa: T201
        print(f"({res['nota']})", file=sys.stderr)  # noqa: T201
        return 0
    if args.cmd in ("operativa", "ingresso"):
        if args.cmd == "ingresso" and (args.price is None) == (not args.togli):
            print("indica un prezzo oppure --togli", file=sys.stderr)  # noqa: T201
            return 2
        engine = create_engine(settings.database_url, pool_pre_ping=True)
        try:
            with sessionmaker(engine)() as session, session.begin():
                repo = Repository(session)
                wl = load_watchlist(Path(settings.watchlist_path))
                if args.cmd == "ingresso":
                    res = operational.set_entry_price(
                        repo, wl, args.instrument, args.price, args.nota, _now
                    )
                    print(json.dumps(res, indent=2, ensure_ascii=False))  # noqa: T201
                    return 0
                table = operational.operational_watchlist(
                    repo,
                    wl,
                    reports.end_of_day(args.as_of, _now),
                    operational.rules_from(settings),
                )
        except ValueError as exc:
            print(f"non possibile: {exc}", file=sys.stderr)  # noqa: T201
            return 1
        finally:
            engine.dispose()
        print(operational.format_table(table))  # noqa: T201
        return 0
    if args.cmd == "maestri":
        return _masters(settings)
    if args.cmd == "promemoria-mese":
        return _modes_notice(settings, args.invia)
    if args.cmd == "universo-storico":
        return _historical(settings, args)
    if args.cmd == "taratura":
        engine = create_engine(settings.database_url, pool_pre_ping=True)
        try:
            with sessionmaker(engine)() as session, session.begin():
                repo = Repository(session)
                hist = None
                if args.storico:
                    hist = calibration.load_historical(repo, _storico_dir(settings))
                    if hist is None:
                        print("Prima esegui: iip universo-storico", file=sys.stderr)  # noqa: T201
                        return 1
                cal = calibration.run_calibration(
                    repo,
                    load_watchlist(Path(settings.watchlist_path)),
                    _now,
                    args.anni,
                    settings.equity_risk_premium,
                    lambda i, n: print(f"\r{i}/{n} fine mese", end="", file=sys.stderr),  # noqa: T201
                    None,
                    args.capitale or settings.paper_capital_eur,
                    hist,
                    not args.lordo,
                    load_ucits_catalog(Path(settings.watchlist_path).parent).etf
                    if args.etf_europei
                    else None,
                )
        finally:
            engine.dispose()
        print(file=sys.stderr)  # noqa: T201
        print(calibration.format_calibration(cal))  # noqa: T201
        return 0
    if args.cmd in ("decisione", "storico-decisioni"):
        engine = create_engine(settings.database_url, pool_pre_ping=True)
        try:
            with sessionmaker(engine)() as session, session.begin():
                repo = Repository(session)
                if args.cmd == "storico-decisioni":
                    report = decision.card_history(repo, args.instrument)
                    print(json.dumps(report, indent=2, ensure_ascii=False))  # noqa: T201
                    return 0
                report = decision.run_decisions(
                    repo,
                    load_watchlist(Path(settings.watchlist_path)),
                    reports.end_of_day(args.as_of, _now),
                    _now,
                    settings.equity_risk_premium,
                    args.instruments or None,
                )
        except ValueError as exc:
            print(f"scheda non possibile: {exc}", file=sys.stderr)  # noqa: T201
            return 1
        finally:
            engine.dispose()
        if args.completo:
            print(json.dumps(report, indent=2, ensure_ascii=False))  # noqa: T201
        else:
            print(decision.format_table(report))  # noqa: T201
        return 0
    if args.cmd == "portafoglio":
        try:
            pspec = PortfolioSpec.model_validate_json(args.file.read_text())
        except ValueError as exc:
            print(f"file del portafoglio non valido: {exc}", file=sys.stderr)  # noqa: T201
            return 1
        as_of = reports.end_of_day(args.as_of, _now)
        engine = create_engine(settings.database_url, pool_pre_ping=True)
        try:
            with sessionmaker(engine)() as session, session.begin():
                pf_report = portfolio.run(
                    Repository(session),
                    load_watchlist(Path(settings.watchlist_path)),
                    pspec,
                    as_of,
                    _now,
                )
        except ValueError as exc:
            print(f"portafoglio non possibile: {exc}", file=sys.stderr)  # noqa: T201
            return 1
        finally:
            engine.dispose()
        pf_out = pf_report if args.completo else portfolio.compact(pf_report)
        print(json.dumps(pf_out, indent=2, ensure_ascii=False))  # noqa: T201
        return 0
    if args.cmd == "backtest":
        try:
            spec = StudySpec.model_validate_json(args.file.read_text())
        except ValueError as exc:
            print(f"file della strategia non valido: {exc}", file=sys.stderr)  # noqa: T201
            return 1
        as_of = reports.end_of_day(args.as_of, _now)
        engine = create_engine(settings.database_url, pool_pre_ping=True)
        try:
            with sessionmaker(engine)() as session, session.begin():
                bt_report = run_backtest(
                    Repository(session),
                    load_watchlist(Path(settings.watchlist_path)),
                    spec,
                    as_of,
                    _now,
                    args.apri_cassaforte,
                )
        except ValueError as exc:
            print(f"backtest non possibile: {exc}", file=sys.stderr)  # noqa: T201
            return 1
        finally:
            engine.dispose()
        out = bt_report if args.completo else compact(bt_report)
        print(json.dumps(out, indent=2, ensure_ascii=False))  # noqa: T201
        return 0
    if args.cmd in (
        "fondamentali",
        "valuta",
        "multipli",
        "serie",
        "tecnica",
        "statistiche",
        "fattori",
    ):
        as_of = reports.end_of_day(args.as_of, _now)
        engine = create_engine(settings.database_url, pool_pre_ping=True)
        try:
            with sessionmaker(engine)() as session, session.begin():
                if args.cmd == "fondamentali":
                    report = reports.fundamentals(session, args.subject, as_of)
                elif args.cmd == "statistiche":
                    report = reports.statistics(
                        session,
                        load_watchlist(Path(settings.watchlist_path)),
                        args.instrument,
                        as_of,
                        args.anni,
                    )
                elif args.cmd == "fattori":
                    report = reports.scores(
                        session, load_watchlist(Path(settings.watchlist_path)), as_of
                    )
                elif args.cmd == "tecnica":
                    full = reports.technical(
                        session,
                        load_watchlist(Path(settings.watchlist_path)),
                        args.instrument,
                        as_of,
                        args.anni,
                    )
                    # A riga di comando solo l'ultimo valore di ogni indicatore.
                    report = {k: v for k, v in full.items() if k not in ("dates", "close")}
                    report["indicators"] = [
                        {k: v for k, v in i.items() if k != "lines"} for i in full["indicators"]
                    ]
                elif args.cmd == "serie":
                    report = reports.series(
                        session,
                        load_watchlist(Path(settings.watchlist_path)),
                        args.instrument,
                        as_of,
                        args.anni,
                        args.eur,
                    )
                else:
                    wl = load_watchlist(Path(settings.watchlist_path))
                    if args.cmd == "multipli":
                        peers = [p.strip() for p in args.peers.split(",")] if args.peers else None
                        report = reports.comparables(
                            session, wl, args.instrument, as_of, _now, peers
                        )
                    else:
                        report = reports.valuation(
                            session,
                            wl,
                            args.instrument,
                            as_of,
                            settings.equity_risk_premium,
                            _now,
                            args.subject,
                            args.benchmark,
                        )
        except ValueError as exc:
            what = {
                "multipli": "confronto",
                "valuta": "valutazione",
                "serie": "serie",
                "tecnica": "analisi tecnica",
                "statistiche": "statistiche",
                "fattori": "punteggi",
            }.get(args.cmd, "lettura")
            print(f"{what} non possibile: {exc}", file=sys.stderr)  # noqa: T201
            return 1
        finally:
            engine.dispose()
        print(json.dumps(report, indent=2, ensure_ascii=False))  # noqa: T201
        return 0
    if args.cmd == "run-jobs":
        return _run_once(settings, force=args.forza)
    if args.cmd == "worker":
        _worker(settings)
        return 0
    if args.cmd == "salute":
        engine = create_engine(settings.database_url, pool_pre_ping=True)
        sf = sessionmaker(engine)
        jobs, disabled = build_jobs(settings, load_watchlist(Path(settings.watchlist_path)), sf)
        health = health_check.collect(settings, sf, jobs, disabled, _now())
        engine.dispose()
        print(format_message(health))  # noqa: T201
        if args.invia:
            print(health_check.deliver(settings, health, force=True))  # noqa: T201
        return 0 if health.ok else 1
    if args.cmd == "telegram-chat-id":
        if not settings.telegram_bot_token:
            print("Manca IIP_TELEGRAM_BOT_TOKEN nel file .env", file=sys.stderr)  # noqa: T201
            return 1
        try:
            ids = notify.telegram_updates_chat_ids(settings.telegram_bot_token)
        except notify.NotifyError as exc:
            print(exc, file=sys.stderr)  # noqa: T201
            return 1
        if not ids:
            print("Nessun messaggio trovato: scrivi 'ciao' al tuo bot su Telegram e riprova.")  # noqa: T201
            return 1
        for i in ids:
            print(f"IIP_TELEGRAM_CHAT_ID={i}")  # noqa: T201
        return 0
    pf = Path(settings.backup_passphrase_file)
    if args.cmd == "backup":
        path = backup.create_backup(
            settings.database_url, Path(settings.backup_dir), pf, _now(), settings.pg_bin_dir
        )
        print(path)  # noqa: T201
        return 0
    backup.restore_backup(args.file, settings.database_url, pf, settings.pg_bin_dir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
