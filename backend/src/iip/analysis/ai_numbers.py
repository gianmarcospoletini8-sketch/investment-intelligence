"""Verifica dei numeri dell'AI dal database (ADR 0081)."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from iip.db.repository import Repository
from iip.engines import ai_numbers

DAYS = 90
NOTE = (
    "Ogni frase con numeri scritta da Claude viene confrontata con i dati calcolati da "
    "Python che cita: i numeri devono comparire uguali, con lo stesso segno. Le frasi che "
    "non tornano vengono tolte prima che tu le veda; qui c'e' il conto, sugli ultimi 90 "
    "giorni, contato sul primo tentativo."
)


def view(repo: Repository, as_of: datetime) -> dict[str, Any]:
    rows = repo.ai_comments_since(tuple(ai_numbers.LABELS), as_of - timedelta(days=DAYS))
    out = ai_numbers.summary(r for r in rows if r.created_at <= as_of)
    return out | {"giorni": DAYS, "as_of": as_of.isoformat(), "nota": NOTE}
