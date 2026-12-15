"""Stime degli analisti salvate (ADR 0040), lette alla data: per la scheda del titolo.

Solo lettura e presentazione: nessun calcolo le usa. Si mostrano i periodi non ancora
chiusi alla data e l'ultima istantanea dei prezzi obiettivo.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from iip.core.periods import PeriodType
from iip.dal.adapters.yahoo_estimates import METRICS, SUBJECT_PREFIX
from iip.db.repository import Repository


def estimates(session: Session, instrument: str, as_of: datetime) -> dict[str, Any]:
    facts = Repository(session).subject_facts_as_of(SUBJECT_PREFIX + instrument, METRICS, as_of)
    periods: dict[tuple[str, str], dict[str, Any]] = {}
    target: dict[str, Any] = {}
    target_date = None
    updated = None
    for f in facts:
        p = f.provenance
        updated = max(updated, p.retrieved_at) if updated else p.retrieved_at
        if f.period.type is PeriodType.INSTANT:
            if target_date is None or f.period.end > target_date:
                target, target_date = {}, f.period.end
            if f.period.end == target_date:
                target[f.metric.removeprefix("consensus:target_")] = float(f.value)
                target["valuta"] = f.unit.currency
            continue
        if f.period.end < as_of.date():
            continue  # periodo gia' chiuso: conta il bilancio ufficiale
        kind = "trimestre" if f.period.type is PeriodType.QUARTER else "esercizio"
        row = periods.setdefault(
            (f.period.end.isoformat(), kind),
            {
                "periodo": kind,
                "inizio": f.period.start.isoformat() if f.period.start else None,
                "fine": f.period.end.isoformat(),
                "eps": {},
                "ricavi": {},
            },
        )
        name = f.metric.removeprefix("consensus:")
        block, stat = name.split("_", 1)
        dest = row["eps" if block == "eps" else "ricavi"]
        dest["analisti" if stat == "analysts" else stat] = float(f.value)
        if f.unit.currency:
            dest["valuta"] = f.unit.currency
    return {
        "titolo": instrument,
        "fonte": "Yahoo Finance tramite yfinance (non ufficiale)",
        "natura": "stima di terzi, non verificata: non entra in nessun calcolo",
        "aggiornato_al": updated.isoformat() if updated else None,
        "periodi": [periods[k] for k in sorted(periods, key=lambda k: (k[1] != "trimestre", k[0]))],
        "prezzo_obiettivo": ({**target, "data": target_date.isoformat()} if target_date else None),
    }
