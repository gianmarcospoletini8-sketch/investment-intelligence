"""Concorrenti automatici: anagrafica SEC e scelta per settore e dimensione (ADR 0073)."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

from iip.analysis.segments import sec_cik_of
from iip.core.watchlist import WatchedInstrument, Watchlist
from iip.dal.adapters.sec_profile import SecProfileAdapter
from iip.dal.contracts import ProviderError
from iip.db.repository import Repository
from iip.engines import peers as pe
from iip.engines.fundamentals.concepts import ALL_CONCEPTS, Item
from iip.engines.fundamentals.statements import build_history

REFRESH_DAYS = 365
MAX_LOOKUPS = 40  # bilanci letti per scegliere tra i candidati dello stesso settore


def profile_targets(repo: Repository, wl: Watchlist) -> list[WatchedInstrument]:
    """Titoli della watchlist piu' quelli dell'universo storico (ADR 0032)."""
    from iip.analysis.calibration import load_historical_plan  # noqa: PLC0415
    from iip.dal.historical_universe import stock_instrument  # noqa: PLC0415

    plan = load_historical_plan(repo)
    have = {i.id for i in wl.instruments}
    extra = [stock_instrument(s) for s in (plan.stocks if plan else []) if s.id not in have]
    return [*wl.instruments, *extra]


def ingest_profiles(
    repo: Repository,
    items: list[WatchedInstrument],
    adapter: SecProfileAdapter,
    now: Callable[[], datetime],
) -> dict[str, Any]:
    """Anagrafica delle societa' SEC che non ce l'hanno o l'hanno da oltre un anno."""
    t = now()
    have = repo.profiles(t)
    added = errors = 0
    last_error = ""
    for item in items:
        cik = sec_cik_of(item)
        if not cik or not item.subject or item.riferimento:
            continue
        prev = have.get(item.subject)
        if prev is not None and prev.retrieved_at > t - timedelta(days=REFRESH_DAYS):
            continue
        try:
            added += repo.add_profiles([adapter.profile(cik, item.subject)])
        except ProviderError as exc:
            errors += 1
            last_error = str(exc)[:200]
    if errors and not added:
        raise ProviderError(f"anagrafiche SEC: nessuna scaricata ({last_error})")
    return {"nuove": added, "errori": errors}


Numbers = tuple[float | None, float | None]


def _profile_numbers(repo: Repository, subject: str, as_of: datetime) -> Numbers:
    """Ricavi e margine lordo dell'ultimo esercizio noto."""
    hist = build_history(repo.subject_facts_as_of(subject, ALL_CONCEPTS, as_of), subject, as_of)
    if not hist.years:
        return None, None
    last = hist.years[-1]
    rev, gp = last.get(Item.REVENUE), last.get(Item.GROSS_PROFIT)
    revenue = float(rev) if rev is not None else None
    margin = float(gp / rev) if gp is not None and rev else None
    return revenue, margin


def suggest(repo: Repository, wl: Watchlist, instrument: str, as_of: datetime) -> dict[str, Any]:
    item = wl.instrument(instrument)
    if item is None:
        raise LookupError(f"titolo sconosciuto: {instrument}")
    base: dict[str, Any] = {
        "instrument": instrument,
        "model_version": pe.MODEL_VERSION,
        "scelti_a_mano": list(item.peers),
        "nota": (
            "Scelti tra i titoli della piattaforma (watchlist e universo storico) con lo stesso "
            "codice di settore SIC della SEC e ricavi entro 20 volte, dal piu' simile. Servono "
            "al confronto per multipli quando nella watchlist non ci sono concorrenti scelti."
        ),
    }
    profiles = repo.profiles(as_of)
    me = profiles.get(item.subject or "")
    if me is None or not me.sic:
        return base | {
            "concorrenti": [],
            "motivo": "codice SIC non disponibile (solo societa' che depositano alla SEC)",
        }
    by_subject = {
        i.subject: i
        for i in wl.instruments
        if i.subject and not i.riferimento and i.id != instrument
    }
    pool = [
        (by_subject[s], p)
        for s, p in profiles.items()
        if s in by_subject and pe.common_digits(me.sic, p.sic) >= 2
    ]
    pool.sort(key=lambda x: -pe.common_digits(me.sic, x[1].sic))
    cands = []
    for inst, p in pool[:MAX_LOOKUPS]:
        rev, gm = _profile_numbers(repo, p.subject, as_of)
        cands.append(pe.Candidate(inst.id, p.name, p.sic, rev, gm))
    rev, gm = _profile_numbers(repo, me.subject, as_of)
    target = pe.Candidate(instrument, me.name, me.sic, rev, gm)
    found = pe.rank(target, cands)
    return base | {
        "settore": {"sic": me.sic, "descrizione": me.sic_description},
        "candidati": len(pool),
        "concorrenti": [
            {
                "id": p.id,
                "nome": p.name,
                "sic": p.sic,
                "cifre_in_comune": p.level,
                "ricavi_rispetto": p.size_ratio,
                "perche": p.reason,
                "in_watchlist": wl.instrument(p.id) is not None,
            }
            for p in found
        ],
    }
