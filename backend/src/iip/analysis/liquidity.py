"""Liquidita' del titolo dai prezzi del database (ADR 0061)."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from iip.analysis.paper import holdings_eur
from iip.analysis.screener import eur_per_unit
from iip.analysis.series import choose_source
from iip.config import Settings
from iip.core.watchlist import Watchlist
from iip.db.repository import Repository
from iip.engines import liquidity as liq

CALENDAR_DAYS = 120  # per avere 60 sedute


def liquidity_view(
    repo: Repository,
    wl: Watchlist,
    instrument: str,
    as_of: datetime,
    settings: Settings,
    amount_eur: float | None = None,
) -> dict[str, Any]:
    """Giorni per vendere la posizione e spread stimato. La posizione e' l'importo dato, o
    quella nel portafoglio simulato, o la posizione massima per titolo (capitale x limite)."""
    item = wl.instrument(instrument)
    if item is None:
        raise LookupError(f"titolo sconosciuto: {instrument}")
    end = as_of.date()
    bars = repo.bars_as_of(instrument, end - timedelta(days=CALENDAR_DAYS), end, as_of)
    source, _ = choose_source(bars, list(item.sources))
    if source is None:
        raise ValueError(f"nessun prezzo validato per {instrument}")
    # la fonte con piu' sedute con volume, a parita' quella preferita
    with_volume = {s: sum(1 for b in v if b.volume) for s, v in bars.items()}
    if with_volume.get(source, 0) < liq.MIN_DAYS:
        best = max(with_volume, key=lambda s: with_volume[s])
        if with_volume[best] > with_volume.get(source, 0):
            source = best
    series = bars[source]
    currency = series[-1].currency
    k = eur_per_unit(repo, currency, as_of)
    held, _ = holdings_eur(repo, wl, as_of, settings)
    if amount_eur is not None:
        position, origin = amount_eur, "importo scelto"
    elif held.get(instrument):
        position, origin = held[instrument], "posizione nel portafoglio simulato"
    else:
        position = settings.paper_capital_eur * settings.decision_max_stock
        origin = "posizione massima per titolo (capitale simulato x limite)"
    res = liq.liquidity(
        [
            liq.Bar(
                day=b.trade_date,
                high=float(b.high) if b.high is not None else None,
                low=float(b.low) if b.low is not None else None,
                close=float(b.close),
                volume=float(b.volume) if b.volume is not None else None,
            )
            for b in series
        ],
        k,
        position,
    )
    return {
        "titolo": instrument,
        "as_of": as_of.isoformat(),
        "fonte": source,
        "valuta": currency,
        "origine_posizione": origin,
        "partecipazione": liq.PARTICIPATION,
        **res.model_dump(mode="json"),
        "versione_modello": liq.MODEL_VERSION,
        "nota": "Spread stimato dai prezzi (Abdi-Ranaldo), non e' quello quotato in borsa.",
    }
