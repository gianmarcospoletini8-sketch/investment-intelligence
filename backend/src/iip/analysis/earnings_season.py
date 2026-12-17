"""Stagione delle trimestrali dal database e dalla SEC (ADR 0090)."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any

from iip.analysis.breadth import current_members
from iip.analysis.calibration import load_historical_plan
from iip.analysis.segments import sec_cik_of
from iip.core.watchlist import Watchlist
from iip.dal.adapters.sec_edgar import normalize_cik
from iip.dal.adapters.sec_frames import SecFramesAdapter
from iip.dal.contracts import ProviderError
from iip.db.repository import Repository
from iip.engines.fundamentals import earnings_season as es

MODEL = "stagione_trimestrali"
FIRST_RUN_QUARTERS = 8
NIGHTLY_QUARTERS = 2
# (voce, unita', concetti in ordine di preferenza): il primo che la societa' usa vince
TAGS = {
    "utile": ("USD", ("NetIncomeLoss",)),
    "eps": ("USD-per-shares", ("EarningsPerShareDiluted", "EarningsPerShareBasic")),
    "ricavi": (
        "USD",
        ("Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet"),
    ),
}
NOTE = (
    "Trimestri dichiarati alla SEC (10-Q e 10-K) dalle societa' dell'S&P 500 presenti "
    "nell'universo storico e nella watchlist, assegnati dalla SEC al trimestre di calendario "
    "piu' vicino. Confronto con lo stesso trimestre dell'anno prima; per l'utile si usa "
    "l'utile per azione diluito quando c'e'. Nessuna stima degli analisti."
)


def universe(repo: Repository, wl: Watchlist) -> dict[str, str]:
    out: dict[str, str] = {}
    plan = load_historical_plan(repo)
    for s in current_members(plan) if plan else []:
        if s.cik:
            out[f"CIK{normalize_cik(s.cik):010d}"] = s.id
    for item in wl.instruments:
        cik = sec_cik_of(item)
        if cik and not item.riferimento and item.country in (None, "US"):
            out[f"CIK{normalize_cik(cik):010d}"] = item.id
    return out


def _values(
    adapter: SecFramesAdapter, year: int, quarter: int, cache: dict[Any, Any]
) -> dict[str, dict[str, float]]:
    out: dict[str, dict[str, float]] = {}
    for key, (unit, tags) in TAGS.items():
        merged: dict[str, float] = {}
        for tag in tags:
            ck = (tag, unit, year, quarter)
            if ck not in cache:
                cache[ck] = adapter.frame(tag, unit, year, quarter)
            for cik, v in cache[ck].items():
                merged.setdefault(cik, v.value)
        out[key] = merged
    return out


def run(
    repo: Repository, wl: Watchlist, adapter: SecFramesAdapter, now: Callable[[], datetime]
) -> dict[str, Any]:
    started = now()
    uni = universe(repo, wl)
    if not uni:
        return {"nota": "nessuna societa' USA con CIK"}
    first = not repo.calc_runs(limit=1, model_name=MODEL)
    quarters = es.recent_quarters(started.date(), FIRST_RUN_QUARTERS if first else NIGHTLY_QUARTERS)
    cache: dict[Any, Any] = {}
    out: dict[str, Any] = {}
    for y, q in quarters:
        try:
            cur = _values(adapter, y, q, cache)
            prev = _values(adapter, y - 1, q, cache)
        except ProviderError as exc:
            out[f"{y}Q{q}"] = {"errore": str(exc)[:200]}
            continue
        out[f"{y}Q{q}"] = es.quarter_stats(cur, prev, uni, y, q, started.date())
    if all("errore" in v for v in out.values()):
        raise ProviderError(f"trimestrali: nessun dato SEC ({out})")
    good = {k: v for k, v in out.items() if "errore" not in v}
    repo.save_calc_run(
        MODEL, es.MODEL_VERSION, {"trimestri": list(good)}, {"universo": sorted(uni)},
        {"trimestri": good}, started, now(),
    )  # fmt: skip
    return {k: v.get("riportati", v.get("errore")) for k, v in out.items()}


def view(repo: Repository) -> dict[str, Any]:
    """Ultima versione di ogni trimestre fra i calcoli salvati."""
    merged: dict[str, Any] = {}
    for r in reversed(repo.calc_runs(limit=60, model_name=MODEL)):
        for k, v in (r.output or {}).get("trimestri", {}).items():
            merged[k] = v
    if not merged:
        return {
            "trimestri": [],
            "motivo": "non ancora calcolata: arriva con l'aggiornamento notturno "
            "(o con il comando iip trimestrali)",
            "nota": NOTE,
        }
    ordered = [merged[k] for k in sorted(merged)]
    return {"trimestri": ordered, "ultimo": ordered[-1], "nota": NOTE}
