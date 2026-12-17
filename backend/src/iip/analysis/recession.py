"""Probabilita' di recessione dal database (ADR 0077)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from iip.analysis.portfolio import _series
from iip.db.repository import Repository
from iip.engines.regime import recession as rec

TEN = ("FRED:DGS10", "DGS10")
BILL = ("FRED:DTB3", "DTB3")
NOTE = (
    "Modello pubblico della Fed di New York, ricalcolato qui con i dati FRED: puo' differire "
    "di poco dal valore pubblicato. La curva dei tassi ha anticipato le recessioni USA dal "
    "1960, ma con anticipo variabile e qualche falso allarme: e' un indizio, non una data."
)


def view(repo: Repository, as_of: datetime) -> dict[str, Any]:
    out = rec.recession(_series(repo, *TEN, as_of), _series(repo, *BILL, as_of), as_of.date())
    return out | {"as_of": as_of.isoformat(), "nota": NOTE}
