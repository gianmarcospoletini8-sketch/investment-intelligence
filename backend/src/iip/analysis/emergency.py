"""Fondo di emergenza con il tasso della liquidita' di oggi (ADR 0064)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from iip.db.repository import Repository
from iip.engines.goals import emergency as em
from iip.engines.market import RateConvention, annual_effective

RATE_MAX_LAG_DAYS = 10
DISCLAIMER = (
    "Regola pratica, non una legge: adatta i mesi alla tua situazione. Strumento di ricerca, "
    "non consulenza finanziaria."
)


def emergency_view(repo: Repository, x: em.EmergencyInput, as_of: datetime) -> dict[str, Any]:
    p = em.plan(x)
    facts = repo.subject_facts_as_of("ECB:YC_AAA", ["spot_3M"], as_of)
    rates = sorted((f.period.end, float(f.value)) for f in facts)
    cash = None
    if rates and (as_of.date() - rates[-1][0]).days <= RATE_MAX_LAG_DAYS:
        r = annual_effective(rates[-1][1], RateConvention.CONTINUOUS)
        cash = {"rendimento_annuo": r, "del": rates[-1][0].isoformat(),
                "interessi_annui_eur": p.target_eur * r}  # fmt: skip
    return {
        "as_of": as_of.isoformat(),
        **p.model_dump(mode="json"),
        "liquidita": cash,
        "lavori": {w.value: em.WORK_LABELS[w] for w in em.Work},
        "versione_modello": em.MODEL_VERSION,
        "avvertenza": DISCLAIMER,
    }
