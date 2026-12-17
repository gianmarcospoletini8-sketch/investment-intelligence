"""Inflazione personale dal database (ADR 0079)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from iip.analysis.portfolio import _series
from iip.dal.adapters import ecb_hicp
from iip.db.repository import Repository
from iip.engines.goals import inflation

COUNTRY = "IT"
NOTE = (
    "Indici armonizzati dei prezzi al consumo dell'Italia (HICP, ISTAT/Eurostat, dalla BCE) "
    "per capitolo di spesa. I pesi sono la quota della tua spesa mensile in ogni capitolo: "
    "restano solo nel tuo browser. Un rendimento vale davvero solo oltre la tua inflazione."
)


def view(repo: Repository, weights: dict[str, float], as_of: datetime) -> dict[str, Any]:
    subject = ecb_hicp.SUBJECT.format(country=COUNTRY)
    total = _series(repo, subject, ecb_hicp.TOTAL, as_of)
    divisions = {k: _series(repo, subject, k, as_of) for k in ecb_hicp.DIVISIONS}
    out = inflation.personal(total, divisions, weights, ecb_hicp.DIVISIONS)
    return out | {"as_of": as_of.isoformat(), "nota": NOTE}
