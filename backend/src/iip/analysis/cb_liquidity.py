"""Liquidita' delle banche centrali dal database (ADR 0080)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from iip.analysis.portfolio import _series
from iip.analysis.series import load_series
from iip.core.watchlist import Watchlist
from iip.db.repository import Repository
from iip.engines.regime import cb_liquidity as cbl
from iip.engines.series.returns import ReturnKind

SERIES = {
    "fed": ("FRED:WALCL", "WALCL"),
    "tga": ("FRED:WTREGEN", "WTREGEN"),
    "rrp": ("FRED:RRPONTSYD", "RRPONTSYD"),
    "bce": ("FRED:ECBASSETSW", "ECBASSETSW"),
}
INDEX = "SPY"
NOTE = (
    "Bilanci settimanali di Fed (FRED WALCL, WTREGEN, RRPONTSYD) e BCE (ECBASSETSW), in "
    "miliardi. La liquidita' accompagna spesso i mercati, ma il legame cambia nel tempo: "
    "e' un contesto, non un segnale di acquisto o vendita."
)


def view(repo: Repository, wl: Watchlist, as_of: datetime) -> dict[str, Any]:
    data = {k: _series(repo, *v, as_of) for k, v in SERIES.items()}
    spy = wl.instrument(INDEX)
    try:
        s, _ = load_series(
            repo, INDEX, list(spy.sources) if spy else ["yfinance"], as_of, cbl.HISTORY_YEARS
        )
        levels = s.levels(ReturnKind.PRICE)
    except ValueError:
        levels = []
    out = cbl.liquidity(data["fed"], data["tga"], data["rrp"], data["bce"], levels, as_of.date())
    return out | {"as_of": as_of.isoformat(), "nota": NOTE}
