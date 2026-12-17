"""Salute del mercato dal database (ADR 0075): calcolo notturno salvato e vista."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime
from typing import Any

from iip.analysis.calibration import load_historical_plan
from iip.analysis.series import load_series
from iip.core.watchlist import Watchlist
from iip.dal.historical_universe import HistoricalPlan, HistoricalStock
from iip.db.repository import Repository
from iip.engines.regime import breadth
from iip.engines.series.returns import ReturnKind

MODEL = "salute_mercato"
YEARS = 6  # 5 anni di storia piu' l'anno che serve a medie e massimi
INDEX, EQUAL_WEIGHT = "SPY", "RSP"
NOTE = (
    "Titoli dell'S&P 500 presenti nell'universo storico (un campione di circa 300, piu' la "
    "watchlist), ciascuno contato solo quando era nell'indice. L'elenco dei membri si ferma "
    "all'ultima data del file storico: entrate e uscite successive non sono ancora incluse. "
    "Prezzi rettificati per gli split, senza dividendi."
)


def current_members(plan: HistoricalPlan) -> list[HistoricalStock]:
    """Titoli utilizzabili ancora quotati e ancora nell'indice: sono quelli da aggiornare
    ogni sera per la salute del mercato di oggi."""
    return [
        s for s in plan.stocks if s.usable and s.listed and any(p.end is None for p in s.periods)
    ]


def _member_fn(plan: HistoricalPlan) -> Callable[[str, date], bool]:
    periods = {s.id: s.periods for s in plan.stocks}

    def member(stock_id: str, d: date) -> bool:
        return any(p.contains(d) for p in periods.get(stock_id, []))

    return member


def _levels(repo: Repository, instrument: str, prefs: list[str], as_of: datetime) -> list[Any]:
    try:
        series, _ = load_series(repo, instrument, prefs, as_of, YEARS)
        return series.levels(ReturnKind.PRICE)
    except ValueError:
        return []


def compute(repo: Repository, wl: Watchlist, as_of: datetime) -> dict[str, Any]:
    plan = load_historical_plan(repo)
    if plan is None:
        return {
            "stato": "non_valutabile",
            "motivo": "universo storico non ancora scaricato (comando iip universo-storico)",
            "nota": NOTE,
        }
    levels = {
        s.id: _levels(repo, s.id, ["yfinance", "tiingo"], as_of) for s in plan.stocks if s.usable
    }
    table = breadth.daily_breadth(levels, _member_fn(plan))
    spy = wl.instrument(INDEX)
    index = _levels(repo, INDEX, list(spy.sources) if spy else ["yfinance"], as_of)
    equal = _levels(repo, EQUAL_WEIGHT, ["yfinance"], as_of)
    return breadth.summary(table, index or None, equal or None) | {
        "as_of": as_of.isoformat(),
        "nota": NOTE,
    }


def run(repo: Repository, wl: Watchlist, now: Callable[[], datetime]) -> dict[str, Any]:
    """Calcolo notturno: salvato come calc_run, la pagina legge l'ultimo."""
    started = now()
    out = compute(repo, wl, started)
    repo.save_calc_run(
        MODEL,
        breadth.MODEL_VERSION,
        {"anni": YEARS},
        {"giorno": out.get("giorno"), "titoli": out.get("titoli")},
        out,
        started,
        now(),
    )
    return {k: out.get(k) for k in ("giorno", "titoli", "sopra_200", "stato")}


def view(repo: Repository) -> dict[str, Any]:
    runs = repo.calc_runs(limit=1, model_name=MODEL)
    if not runs or not runs[0].output:
        return {
            "stato": "non_valutabile",
            "motivo": "non ancora calcolata: arriva con l'aggiornamento notturno "
            "(o con il comando iip salute-mercato)",
            "nota": NOTE,
        }
    done = runs[0].finished_at
    return dict(runs[0].output) | {"calcolata_il": done.isoformat() if done else None}
