"""Sensibilita' a tassi, petrolio e dollaro dai dati del database (ADR 0062)."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

import numpy as np

from iip.analysis.backtest import load_data
from iip.analysis.portfolio import TEN_YEAR, _series
from iip.config import Settings
from iip.core.watchlist import Watchlist
from iip.db.repository import Repository
from iip.engines.portfolio import sensitivity as sens
from iip.engines.portfolio.risk import return_matrix
from iip.engines.portfolio.stress import weekly_returns

WINDOW_DAYS = 756  # ~3 anni di sedute
HISTORY_DAYS = 1200
OIL = ("FRED:DCOILBRENTEU", "DCOILBRENTEU")
DISCLAIMER = (
    "Sensibilita' stimate sugli ultimi 3 anni: descrivono il passato, non prevedono. "
    "Strumento di ricerca, non consulenza finanziaria."
)


def _empty(inst: str, reason: str) -> sens.InstrumentSensitivity:
    return sens.InstrumentSensitivity(instrument=inst, weeks=0, r2=None, items=[], reason=reason)


def sensitivity_view(
    repo: Repository,
    wl: Watchlist,
    as_of: datetime,
    settings: Settings,
    instruments: list[str] | None = None,
) -> dict[str, Any]:
    """Sensibilita' dei titoli scelti (o di tutti quelli valutabili della watchlist)."""
    rows, notes, bench = compute(repo, wl, as_of, settings, instruments)
    return {
        "as_of": as_of.isoformat(),
        "titoli": [r.model_dump(mode="json") for r in rows],
        "shock": sens.SHOCKS,
        "etichette": sens.LABELS,
        "benchmark": bench,
        "tassi": {c: lbl for c, (_, _, lbl) in TEN_YEAR.items()},
        "note": notes,
        "versione_modello": sens.MODEL_VERSION,
        "avvertenza": DISCLAIMER,
    }


def compute(
    repo: Repository,
    wl: Watchlist,
    as_of: datetime,
    settings: Settings,
    instruments: list[str] | None = None,
) -> tuple[list[sens.InstrumentSensitivity], list[str], dict[str, float] | None]:
    """Sensibilita' stimate, note sui dati mancanti e benchmark usato per il mercato."""
    bench = dict(settings.paper_benchmark)
    ids = instruments or [i.id for i in wl.instruments if not i.riferimento]
    unknown = [i for i in ids if wl.instrument(i) is None]
    if unknown:
        raise LookupError(f"titoli sconosciuti: {unknown}")
    end = as_of.date()
    data, _ = load_data(
        repo, wl, sorted(set(ids) | set(bench)), end - timedelta(HISTORY_DAYS), as_of
    )
    oil = _series(repo, *OIL, as_of)
    usd_per_eur = _series(repo, "FX:EUR/USD", "ecb_reference_rate", as_of)
    eur_per_usd = [(d, 1 / v) for d, v in usd_per_eur if v]
    yields = {c: _series(repo, s, m, as_of) for c, (s, m, _) in TEN_YEAR.items()}
    notes: list[str] = []
    if not oil:
        notes.append("serie del Brent (FRED DCOILBRENTEU) non ancora scaricata: petrolio escluso")
    if not eur_per_usd:
        notes.append("cambio EUR/USD non disponibile: dollaro escluso")
    bench_ok = bool(bench) and all(b in data.instruments for b in bench)
    rows = []
    for inst in ids:
        if inst not in data.instruments:
            rows.append(_empty(inst, "nessun prezzo utilizzabile"))
            continue
        cols = [inst] + (sorted(bench) if bench_ok else [])
        try:
            days, m, _ = return_matrix(data, cols, end, WINDOW_DAYS)
        except ValueError as exc:
            rows.append(_empty(inst, str(exc)))
            continue
        week_ends, wm = weekly_returns(days, m)
        regs: dict[str, list[float | None]] = {}
        if bench_ok:
            bw = np.zeros(len(days))
            for b, w in bench.items():
                bw += w * m[:, cols.index(b)]
            _, bwm = weekly_returns(days, bw.reshape(-1, 1))
            regs["mercato"] = [float(v) for v in bwm[:, 0]]
        ccy = data.instruments[inst].currency
        if yields.get(ccy):
            regs["tassi"] = sens.weekly_changes(week_ends, yields[ccy], relative=False)
        if oil:
            regs["petrolio"] = sens.weekly_changes(week_ends, oil, relative=True)
        if eur_per_usd:
            regs["dollaro"] = sens.weekly_changes(week_ends, eur_per_usd, relative=True)
        rows.append(sens.sensitivity(inst, [float(v) for v in wm[:, 0]], regs))
    return rows, notes, (bench if bench_ok else None)
