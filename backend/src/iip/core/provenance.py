"""Tracciabilita' obbligatoria di ogni dato.

Ogni valore che entra nella piattaforma porta con se' una Provenance. Senza Provenance
un dato non puo' essere costruito: e' il primo livello di difesa contro i dati inventati
(il secondo sono i vincoli del database).
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, model_validator


class Nature(StrEnum):
    """Natura del dato. Distinzione obbligatoria richiesta dai principi del progetto."""

    OFFICIAL = "official"  # pubblicato da un'autorita' (SEC, BCE, Fed, Eurostat...)
    OBSERVED = "observed"  # dato di mercato o di fornitore non ufficiale (es. prezzi)
    ESTIMATE = "estimate"  # stima di terzi o della piattaforma su dati incompleti
    ASSUMPTION = "assumption"  # ipotesi dell'utente o di un modello (es. crescita)
    FORECAST = "forecast"  # previsione
    DERIVED = "derived"  # calcolato dalla piattaforma a partire da altri dati


class SourceTier(StrEnum):
    """Affidabilita' istituzionale della fonte."""

    OFFICIAL = "official"  # regolatori, banche centrali, istituti statistici
    THIRD_PARTY = "third_party"  # fornitori di dati con API documentata
    UNOFFICIAL = "unofficial"  # scraping o API non documentate (es. yfinance)


class License(StrEnum):
    """Cosa la licenza della fonte consente. Serve per l'eventuale uso commerciale."""

    PERSONAL = "personal"
    INTERNAL = "internal"
    REDISTRIBUTABLE = "redistributable"


class Provenance(BaseModel):
    """Da dove viene un dato e da quando era noto.

    - ``known_at``: primo istante in cui il dato era pubblicamente disponibile. E' la
      colonna su cui si basa la vista "as of" che impedisce il look-ahead bias.
    - ``known_at_is_estimated``: True se ``known_at`` non viene dalla fonte ma da una
      regola prudenziale (es. ritardo di 90 giorni per un bilancio senza data di deposito).
    - ``retrieved_at``: quando la piattaforma ha scaricato il dato.
    """

    model_config = ConfigDict(frozen=True)

    source_id: str
    source_ref: str | None = None
    nature: Nature
    known_at: datetime
    known_at_is_estimated: bool = False
    retrieved_at: datetime

    @model_validator(mode="after")
    def _check(self) -> Provenance:
        if not self.source_id.strip():
            raise ValueError("source_id obbligatorio")
        for name in ("known_at", "retrieved_at"):
            value: datetime = getattr(self, name)
            if value.tzinfo is None or value.utcoffset() is None:
                raise ValueError(f"{name} deve avere un fuso orario")
        if self.known_at > self.retrieved_at:
            raise ValueError("known_at non puo' essere successivo a retrieved_at")
        return self


def check_nature_against_tier(nature: Nature, tier: SourceTier) -> None:
    """Un dato e' 'ufficiale' solo se viene da una fonte ufficiale."""
    if nature is Nature.OFFICIAL and tier is not SourceTier.OFFICIAL:
        raise ValueError(f"natura 'official' non ammessa per una fonte di livello {tier}")
