"""Report pronti per la riga di comando e per l'API, a partire da una sessione del database.

Una sola implementazione per ``iip valuta``/``multipli``/``fondamentali`` e per gli
endpoint ``/api/v1``: stessi dati as-of, stessi calcoli, stessa registrazione in calc_run.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from datetime import time as dtime
from typing import Any

from sqlalchemy.orm import Session

from iip.analysis.comparables import Company, run_comparables
from iip.analysis.quant import factor_scores, quant_report
from iip.analysis.series import series_report
from iip.analysis.technical import technical_report
from iip.analysis.valuation import ValuationRequest, run_valuation
from iip.core.watchlist import Watchlist
from iip.dal.models import PriceAdjustment, unique_splits
from iip.db.repository import Repository
from iip.engines.fundamentals import allocation, debt_maturity, stability
from iip.engines.fundamentals.concepts import ALL_CONCEPTS
from iip.engines.fundamentals.ratios import compute_ratios
from iip.engines.fundamentals.statements import build_history
from iip.engines.market import split_adjusted_closes
from iip.engines.valuation.bridge import reference_metrics

DISCLAIMER = "Strumento di ricerca, non consulenza finanziaria."


def fundamentals(session: Session, subject: str, as_of: datetime) -> dict[str, Any]:
    facts = Repository(session).subject_facts_as_of(subject, ALL_CONCEPTS, as_of)
    history = build_history(facts, subject, as_of)
    ratios = compute_ratios(history)
    return {
        "avvertenza": DISCLAIMER,
        "bilanci": history.model_dump(mode="json"),
        "indici": [r.model_dump(mode="json") for r in ratios],
        "stabilita": stability.overview(ratios),
        "allocazione": allocation.scorecard(history),
        "scadenze_debito": debt_maturity.schedule(history),
        "riferimenti_storici": reference_metrics(history).model_dump(mode="json"),
    }


def valuation(
    session: Session,
    wl: Watchlist,
    instrument: str,
    as_of: datetime,
    equity_risk_premium: float,
    now: Callable[[], datetime],
    subject: str | None = None,
    benchmark: str | None = None,
) -> dict[str, Any]:
    """WACC, DCF Bear/Base/Bull, DCF inverso e DDM; il calcolo resta in calc_run."""
    item = wl.instrument(instrument)
    subject = subject or (item.subject if item else None)
    if not subject:
        raise ValueError(f"emittente di {instrument} sconosciuto: indicare 'subject' (CIK o LEI)")
    req = ValuationRequest(
        subject=subject,
        instrument=instrument,
        benchmark=benchmark or (item.benchmark if item else None),
        as_of=as_of,
        equity_risk_premium=equity_risk_premium,
        price_sources=tuple(item.sources) if item else (),
    )
    return run_valuation(Repository(session), req, now).model_dump(mode="json")


def comparables(
    session: Session,
    wl: Watchlist,
    instrument: str,
    as_of: datetime,
    now: Callable[[], datetime],
    peers: list[str] | None = None,
) -> dict[str, Any]:
    def company(iid: str) -> Company:
        item = wl.instrument(iid)
        if item is None or not item.subject:
            raise ValueError(f"{iid}: titolo non in watchlist o senza 'subject' (CIK o LEI)")
        return Company(instrument=iid, subject=item.subject, price_sources=tuple(item.sources))

    target_item = wl.instrument(instrument)
    peer_ids = peers if peers is not None else (target_item.peers if target_item else [])
    automatic = False
    if not peer_ids:  # concorrenti automatici per settore SIC e dimensione (ADR 0073)
        from iip.analysis.peers import suggest  # noqa: PLC0415

        found = suggest(Repository(session), wl, instrument, as_of)["concorrenti"]
        peer_ids, automatic = [p["id"] for p in found[:5]], True
    if not peer_ids:
        raise ValueError(
            "nessun concorrente: indicare 'peers' nella watchlist (nessuno trovato "
            "automaticamente per settore SIC)"
        )
    target = company(instrument)
    peer_list = [company(p) for p in peer_ids]
    report = run_comparables(Repository(session), target, peer_list, as_of, now)
    return report.model_dump(mode="json") | {"concorrenti_automatici": automatic}


def price_history(
    session: Session, wl: Watchlist, instrument: str, as_of: datetime, days: int
) -> dict[str, Any]:
    """Chiusure validate note alla data, dalla fonte preferita della watchlist.

    I prezzi non rettificati si riportano alla scala di oggi con gli split noti alla data
    (ADR 0136): altrimenti su piu' anni uno split sembrerebbe un crollo."""
    item = wl.instrument(instrument)
    end = as_of.date()
    repo = Repository(session)
    bars = repo.bars_as_of(instrument, end - timedelta(days=days), end, as_of)
    prefs = list(item.sources) if item else []
    source = next((s for s in prefs if bars.get(s)), None) or (sorted(bars)[0] if bars else None)
    series = bars.get(source, []) if source else []
    actions = [a for a in repo.actions_as_of(instrument, as_of) if a.ex_date <= end]
    warnings: list[str] = []
    try:
        closes = split_adjusted_closes(series, actions)
    except ValueError as exc:  # rettifica sconosciuta o mista: si mostra il dato com'e'
        closes = [(b.trade_date, float(b.close)) for b in series]
        warnings.append(f"prezzi mostrati come li da' la fonte: {exc}")
    raw = bool(series) and not warnings and series[-1].adjustment is PriceAdjustment.RAW
    splits = [s for s in unique_splits(actions) if raw and s.ex_date > series[0].trade_date]
    return {
        "instrument": instrument,
        "source": source,
        "currency": series[-1].currency if series else (item.currency if item else None),
        "adjustment": series[-1].adjustment.value if series else None,
        "available_sources": sorted(bars),
        "split_applied": [
            {"data": s.ex_date.isoformat(), "rapporto": float(s.value)} for s in splits
        ],
        "warnings": warnings,
        "dates": [d.isoformat() for d, _ in closes],
        "close": [c for _, c in closes],
        "last_date": series[-1].trade_date.isoformat() if series else None,
        "as_of": as_of.isoformat(),
    }


def series(
    session: Session,
    wl: Watchlist,
    instrument: str,
    as_of: datetime,
    years: int = 5,
    in_eur: bool = False,
) -> dict[str, Any]:
    """Serie as-of: rendimenti totali dagli eventi, buchi, qualita', capitalizzazione, TTM."""
    item = wl.instrument(instrument)
    prefs = list(item.sources) if item else []
    subject = item.subject if item else None
    report = series_report(Repository(session), instrument, prefs, subject, as_of, years, in_eur)
    report["avvertenza"] = DISCLAIMER
    return report


def technical(
    session: Session, wl: Watchlist, instrument: str, as_of: datetime, years: int = 3
) -> dict[str, Any]:
    """Indicatori tecnici su prezzi rettificati as-of, con assestamento e riferimenti."""
    report = technical_report(Repository(session), wl, instrument, as_of, years)
    report["avvertenza"] = DISCLAIMER
    return report


def statistics(
    session: Session, wl: Watchlist, instrument: str, as_of: datetime, years: int = 5
) -> dict[str, Any]:
    """Rendimento, volatilita', Sharpe, Sortino, drawdown con intervalli e regressioni a
    fattori (CAPM, Fama-French 3, Fama-French 5 + momentum)."""
    report = quant_report(Repository(session), wl, instrument, as_of, years)
    report["avvertenza"] = DISCLAIMER
    return report


def scores(session: Session, wl: Watchlist, as_of: datetime) -> dict[str, Any]:
    """Punteggi fattoriali dei titoli della watchlist (z-score per settore)."""
    report = factor_scores(Repository(session), wl, as_of)
    report["avvertenza"] = DISCLAIMER
    return report


def end_of_day(d: date | None, now: Callable[[], datetime]) -> datetime:
    """Fine della giornata indicata (vale cio' che era noto entro quel giorno), o adesso."""
    return datetime.combine(d, dtime(23, 59, 59), tzinfo=UTC) if d else now()
