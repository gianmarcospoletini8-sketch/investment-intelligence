"""Ricavi e utile per segmento dai bilanci XBRL depositati alla SEC (ADR 0069).

I dati per segmento stanno nei "contesti con dimensione" del bilancio XBRL (es. l'asse
StatementBusinessSegmentsAxis con il membro AmericasSegmentMember), che l'API companyfacts
della SEC non restituisce: si leggono dal file XBRL di ogni 10-K o 20-F.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from iip.core.provenance import Provenance
from iip.dal.models import Quarantined


class SegmentFact(BaseModel):
    """Un valore di un segmento in un esercizio, come scritto nel deposito."""

    model_config = ConfigDict(frozen=True)

    subject: str  # 'CIK0000320193'
    accession: str
    axis: str  # 'us-gaap:StatementBusinessSegmentsAxis'
    member: str  # 'aapl:AmericasSegmentMember'
    concept: str  # 'us-gaap:Revenues'
    period_start: date
    period_end: date
    value: Decimal
    currency: str
    provenance: Provenance


class SegmentFiling(BaseModel):
    """Un bilancio annuale letto (anche senza segmenti: cosi' non si rilegge ogni notte)."""

    model_config = ConfigDict(frozen=True)

    subject: str
    accession: str
    form: str
    report_date: date | None
    facts: int
    note: str = ""
    provenance: Provenance


class SegmentResult(BaseModel):
    facts: list[SegmentFact] = Field(default_factory=list)
    filings: list[SegmentFiling] = Field(default_factory=list)
    quarantined: list[Quarantined] = Field(default_factory=list)
