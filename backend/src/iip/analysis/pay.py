"""Compensi contro risultati: lettura delle deleghe SEC e vista per titolo (ADR 0074)."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any

from iip.analysis.segments import sec_cik_of
from iip.core.watchlist import Watchlist
from iip.dal.adapters.sec_pay import SecPayAdapter
from iip.dal.adapters.sec_segments import known_at
from iip.dal.contracts import ProviderError
from iip.db.repository import Repository
from iip.engines.fundamentals import pay


def to_read(filings: list[dict[str, Any]], done: set[str]) -> list[dict[str, Any]]:
    """Primo giro: solo la delega piu' recente (contiene gia' fino a cinque anni). Poi solo
    le deleghe depositate dopo l'ultima gia' letta."""
    if not filings:
        return []
    if not done:
        return [max(filings, key=lambda f: f["filed"])]
    read = [f for f in filings if f["accession"] in done]
    newest = max((f["filed"] for f in read), default=None)
    return [
        f for f in filings if f["accession"] not in done and (newest is None or f["filed"] > newest)
    ]


def ingest_pay(
    repo: Repository,
    wl: Watchlist,
    adapter: SecPayAdapter,
    now: Callable[[], datetime],
    only: list[str] | None = None,
) -> dict[str, Any]:
    """Legge le deleghe DEF 14A non ancora lette dei titoli USA con CIK."""
    wanted = {x.upper() for x in only} if only else None
    out: dict[str, Any] = {}
    errors = tried = 0
    for item in wl.instruments:
        cik = sec_cik_of(item)
        if not cik or not item.subject or item.riferimento:
            continue
        if wanted is not None and item.id.upper() not in wanted:
            continue
        tried += 1
        try:
            todo = to_read(adapter.filings(cik), repo.pay_accessions(item.subject))
            rep = {"deleghe": 0, "fatti": 0}
            for f in todo:
                res = adapter.read(cik, item.subject, f)
                when, _ = known_at(f)
                rep["fatti"] += repo.add_pay(item.subject, f["accession"], res, when, now())
                rep["deleghe"] += 1
            out[item.id] = rep
        except ProviderError as exc:
            out[item.id] = {"errore": str(exc)[:200]}
            errors += 1
    if tried and errors == tried:
        raise ProviderError(f"compensi: nessuna delega letta ({out})")
    return {"titoli": out, "errori": errors}


def pay_view(repo: Repository, wl: Watchlist, instrument: str, as_of: datetime) -> dict[str, Any]:
    item = wl.instrument(instrument)
    if item is None:
        raise LookupError(f"titolo sconosciuto: {instrument}")
    base: dict[str, Any] = {
        "instrument": instrument,
        "as_of": as_of.isoformat(),
        "nota": (
            "Dalla tabella Pay versus Performance delle deleghe SEC (DEF 14A, dal 2023). "
            "Il compenso 'effettivamente pagato' (CAP) ricalcola le azioni assegnate al valore "
            "di mercato: sale e scende con il titolo per costruzione, quindi un buon "
            "allineamento e' atteso; colpisce soprattutto il contrario."
        ),
    }
    if not item.subject or not sec_cik_of(item):
        return base | {"anni": [], "motivo": "solo per le societa' USA che depositano alla SEC"}
    rows = repo.pay_facts(item.subject, as_of)
    if not rows:
        return base | {
            "anni": [],
            "motivo": "nessuna tabella salvata (deleghe non lette o societa' esente)",
        }
    return base | pay.analyse(rows)
