"""Premio al rischio implicito dell'S&P 500 dal database (ADR 0076)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from iip.analysis.portfolio import _series
from iip.analysis.series import load_series
from iip.core.watchlist import Watchlist
from iip.dal.adapters import shiller
from iip.db.repository import Repository
from iip.engines.regime import risk_premium as rp
from iip.engines.series.returns import ReturnKind

INDEX = "SPY"
REAL = ("FRED:DFII10", "DFII10")
NOMINAL = ("FRED:DGS10", "DGS10")
NOTE = (
    "Stima di lungo periodo, non una previsione per i prossimi mesi: con un premio basso "
    "le azioni hanno reso in media meno nei 10 anni successivi, ma il legame e' debole sul "
    "breve. Fonti: CAPE di Robert Shiller (Yale), SPY, FRED DFII10 e DGS10."
)


def view(repo: Repository, wl: Watchlist, as_of: datetime) -> dict[str, Any]:
    spy = wl.instrument(INDEX)
    try:
        series, _ = load_series(repo, INDEX, list(spy.sources) if spy else ["yfinance"], as_of, 2)
        levels = series.levels(ReturnKind.PRICE)
    except ValueError:
        levels = []
    out = rp.premium(
        repo.fact_versions(shiller.SUBJECT, shiller.METRIC),
        levels,
        _series(repo, *REAL, as_of),
        _series(repo, *NOMINAL, as_of),
        as_of,
    )
    return out | {"as_of": as_of.isoformat(), "nota": NOTE}
