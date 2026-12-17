"""Insider (ADR 0125): lettura dei data set trimestrali SEC e riepilogo per titolo."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime, timedelta
from typing import Any

from iip.analysis.paper import local_day
from iip.core.watchlist import Watchlist
from iip.dal.adapters.sec_insider import SecInsiderAdapter
from iip.dal.contracts import ProviderError
from iip.db.repository import Repository
from iip.engines import insider as ins

BACKFILL_QUARTERS = 8  # due anni la prima volta
MAX_PER_RUN = 2  # ogni file e' grande: al massimo due trimestri per sera
NOTE = (
    "Moduli 4 e 5 depositati alla SEC, dal data set trimestrale ufficiale: il trimestre in "
    "corso arriva solo dopo la sua chiusura (fino a qualche settimana di ritardo). Conta "
    "soprattutto chi compra sul mercato con i propri soldi; le vendite hanno molte ragioni."
)


def watch_ciks(wl: Watchlist) -> set[str]:
    out = {i.subject for i in wl.instruments if i.subject and i.subject.startswith("CIK")}
    out |= {i.sec_cik for i in wl.instruments if i.sec_cik}
    return {c for c in out if c}


def quarters_back(today: date, n: int) -> list[tuple[int, int]]:
    """Gli ultimi ``n`` trimestri gia' chiusi, dal piu' recente."""
    y, q = today.year, (today.month - 1) // 3 + 1
    out = []
    for _ in range(n):
        q -= 1
        if q == 0:
            y, q = y - 1, 4
        out.append((y, q))
    return out


def ingest_insider(
    repo: Repository,
    wl: Watchlist,
    adapter: SecInsiderAdapter,
    now: Callable[[], datetime],
    quarters: int = BACKFILL_QUARTERS,
    reread: bool = False,
    max_per_run: int = MAX_PER_RUN,
) -> dict[str, Any]:
    ciks = watch_ciks(wl)
    if not ciks:
        return {"saltata": "nessun titolo USA con CIK nella watchlist"}
    done = set() if reread else repo.insider_quarters()
    todo = [yq for yq in quarters_back(now().date(), quarters) if yq not in done]
    out: dict[str, Any] = {"letti": [], "non_pubblicati": [], "nuove_operazioni": 0}
    for y, q in todo[:max_per_run]:
        try:
            trades = adapter.quarter(y, q, ciks)
        except ProviderError as exc:
            out.setdefault("errori", []).append(f"{y}T{q}: {exc}")
            continue
        if trades is None:
            out["non_pubblicati"].append(f"{y}T{q}")
            continue
        out["nuove_operazioni"] += repo.add_insider(y, q, len(ciks), trades, now())
        out["letti"].append(f"{y}T{q}")
    out["da_leggere"] = [f"{y}T{q}" for y, q in todo[max_per_run:]]
    return out


def _row(r: Any) -> dict[str, Any]:
    return {
        "trans_date": r.trans_date,
        "filing_date": r.filing_date,
        "code": r.code,
        "acquired": r.acquired,
        "owner_name": r.owner_name,
        "relationship": r.relationship,
        "title": r.title,
        "shares": r.shares,
        "price": r.price,
        "owned_after": r.owned_after,
        "direct": r.direct,
        "form": r.form,
    }


def view(
    repo: Repository, wl: Watchlist, instrument: str, as_of: datetime, months: int = 12
) -> dict[str, Any]:
    item = wl.instrument(instrument)
    cik = (item.sec_cik or item.subject) if item else None
    if item is None or not cik or not cik.startswith("CIK"):
        raise LookupError(f"{instrument}: nessun emittente SEC")
    today = local_day(as_of)
    rows = [_row(r) for r in repo.insider_trades(cik, today - timedelta(days=3 * 366), as_of)]
    summary = ins.summarize(rows, today, months)
    recent = [
        {
            **{k: v for k, v in r.items() if k not in ("trans_date", "filing_date")},
            "data": r["trans_date"].isoformat(),
            "depositato": r["filing_date"].isoformat(),
            "controvalore": ins.value(r),
            "shares": float(r["shares"]) if r["shares"] is not None else None,
            "price": float(r["price"]) if r["price"] is not None else None,
            "owned_after": float(r["owned_after"]) if r["owned_after"] is not None else None,
        }
        for r in rows[:40]
    ]
    loaded = sorted(repo.insider_quarters())
    return {
        "instrument": instrument,
        "as_of": as_of.isoformat(),
        **summary,
        "ultime": recent,
        "trimestri_letti": [f"{y}T{q}" for y, q in loaded],
        "nota": NOTE,
    }
