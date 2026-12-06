"""Valutazione per multipli rispetto ai concorrenti, con i soli dati noti a una data.

Per ogni societa': ultimo bilancio annuale noto, prezzo validato convertito nella valuta
del bilancio, azioni diluite dell'esercizio. I concorrenti senza dati sufficienti sono
esclusi con il motivo, non sostituiti.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict

from iip.analysis.valuation import DISCLAIMER, MarketContext, ValuationRequest
from iip.db.repository import Repository
from iip.engines.fundamentals.concepts import ALL_CONCEPTS, Item
from iip.engines.fundamentals.statements import AnnualStatement, build_history
from iip.engines.valuation.multiples import (
    CompanyMultiples,
    ImpliedValue,
    Multiple,
    PeerStats,
    company_multiples,
    implied_values,
    peer_stats,
)

MODEL_NAME = "multiples"
MODEL_VERSION = "1"
FISCAL_GAP_DAYS = 270


class Company(BaseModel):
    model_config = ConfigDict(frozen=True)

    instrument: str
    subject: str
    price_sources: tuple[str, ...] = ()


class ComparablesReport(BaseModel):
    model_config = ConfigDict(frozen=True)

    as_of: datetime
    target: CompanyMultiples
    peers: tuple[CompanyMultiples, ...]
    excluded: dict[str, str]  # concorrente -> motivo
    stats: dict[Multiple, PeerStats]
    implied: dict[Multiple, ImpliedValue]
    upside_at_median: dict[Multiple, float]
    warnings: tuple[str, ...]
    disclaimer: str = DISCLAIMER
    calc_run_id: int | None = None


def _load(
    repo: Repository, c: Company, as_of: datetime, warnings: list[str]
) -> tuple[CompanyMultiples, AnnualStatement]:
    history = build_history(
        repo.subject_facts_as_of(c.subject, ALL_CONCEPTS, as_of), c.subject, as_of
    )
    if not history.years:
        raise ValueError("nessun bilancio noto alla data")
    stmt = history.years[-1]
    shares = stmt.get(Item.SHARES_DILUTED) or stmt.get(Item.SHARES_OUTSTANDING)
    if shares is None:
        raise ValueError("mancano le azioni nel bilancio")
    ctx = MarketContext(
        repo,
        ValuationRequest(
            subject=c.subject, instrument=c.instrument, as_of=as_of, price_sources=c.price_sources
        ),
    )
    price, _ = ctx.price(stmt.currency)
    warnings.extend(ctx.warnings)
    return company_multiples(c.instrument, stmt, price.value, float(shares)), stmt


def run_comparables(
    repo: Repository,
    target: Company,
    peers: list[Company],
    as_of: datetime,
    now: Callable[[], datetime],
) -> ComparablesReport:
    started = now()
    warnings: list[str] = []
    t_mult, t_stmt = _load(repo, target, as_of, warnings)
    loaded: list[CompanyMultiples] = []
    excluded: dict[str, str] = {}
    for p in peers:
        try:
            m, _ = _load(repo, p, as_of, warnings)
        except ValueError as exc:
            excluded[p.instrument] = str(exc)
            continue
        gap = abs(date.fromisoformat(m.fiscal_year_end) - t_stmt.fiscal_year_end).days
        if gap > FISCAL_GAP_DAYS:
            warnings.append(
                f"{p.instrument}: esercizio {m.fiscal_year_end} lontano da quello del titolo"
            )
        loaded.append(m)
    stats = peer_stats(loaded)
    implied = implied_values(t_stmt, t_mult.shares, stats)
    upside = {m: iv.mid / t_mult.price - 1 for m, iv in implied.items() if iv.mid is not None}
    if len(loaded) < 5:
        warnings.append(f"solo {len(loaded)} concorrenti utilizzabili: statistiche fragili")
    report = ComparablesReport(
        as_of=as_of,
        target=t_mult,
        peers=tuple(loaded),
        excluded=excluded,
        stats=stats,
        implied=implied,
        upside_at_median=upside,
        warnings=tuple(dict.fromkeys(warnings)),
    )
    run_id = repo.save_calc_run(
        MODEL_NAME,
        MODEL_VERSION,
        params={
            "target": target.model_dump(),
            "peers": [p.model_dump() for p in peers],
            "as_of": as_of.isoformat(),
        },
        inputs={
            c.name: {"price": c.price, "shares": c.shares, "fy": c.fiscal_year_end}
            for c in (t_mult, *loaded)
        },
        output=report.model_dump(mode="json"),
        started_at=started,
        finished_at=now(),
    )
    return report.model_copy(update={"calc_run_id": run_id})
