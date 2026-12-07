"""Analisi tecnica di un titolo con i soli dati noti alla data (``iip tecnica``, ADR 0014)."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from iip.analysis.series import load_series
from iip.core.watchlist import Watchlist
from iip.db.repository import Repository
from iip.engines.series.returns import ReturnKind, adjusted_ohlcv
from iip.engines.technical.analysis import compute


def technical_report(
    repo: Repository, wl: Watchlist, instrument: str, as_of: datetime, years: int = 3
) -> dict[str, Any]:
    item = wl.instrument(instrument)
    prefs = list(item.sources) if item else []
    series, notes = load_series(repo, instrument, prefs, as_of, years)
    end = as_of.date()
    bars = repo.bars_as_of(instrument, end - timedelta(days=366 * years + 7), end, as_of)
    px = adjusted_ohlcv(series, bars.get(series.source_id, []))

    bench_close: list[float | None] | None = None
    bench_reason: str | None = None
    bench_id = item.benchmark if item else None
    bench_info: dict[str, Any] | None = None
    if not bench_id:
        bench_reason = "nessun benchmark per questo titolo nella watchlist"
    else:
        b_item = wl.instrument(bench_id)
        try:
            b_series, _ = load_series(
                repo, bench_id, list(b_item.sources) if b_item else [], as_of, years
            )
        except ValueError as exc:
            bench_reason = f"benchmark {bench_id}: {exc}"
        else:
            if b_series.currency != series.currency:
                bench_reason = (
                    f"benchmark {bench_id} in {b_series.currency}, titolo in {series.currency}: "
                    "confronto non fatto per non mescolare l'effetto del cambio"
                )
            else:
                levels = dict(b_series.levels(ReturnKind.PRICE))
                bench_close = [levels.get(day) for day in px.dates]
                bench_info = {"id": bench_id, "fonte": b_series.source_id}

    result = compute(px, bench_close, bench_reason)
    return {
        "titolo": instrument,
        "as_of": as_of.isoformat(),
        "fonte": series.source_id,
        "valuta": series.currency,
        "base_prezzi": (
            "rettificati per split, scala dell'ultima seduta"
            if result.basis == ReturnKind.PRICE.value
            else "rettificati per split e dividendi (la fonte non fornisce altro)"
        ),
        "benchmark": bench_info,
        "qualita_serie": series.quality.model_dump(mode="json"),
        "regola_tempi": (
            "un valore calcolato sulla chiusura di una seduta e' utilizzabile dalla seduta "
            "successiva"
        ),
        "avvisi": list(series.warnings) + notes + result.warnings,
        **result.model_dump(mode="json"),
    }
