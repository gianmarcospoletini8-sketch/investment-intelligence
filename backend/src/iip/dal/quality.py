"""Punteggio di qualita' del dato, da 0 a 1.

Formula (docs/METHODOLOGY-dati.md):

    q = peso_natura * peso_fonte * fattore_concordanza * fattore_eta * fattore_known_at

I pesi sono ipotesi di lavoro, modificabili, e non sostituiscono il giudizio: servono a far
scendere la confidenza delle analisi costruite su dati deboli.
"""

from __future__ import annotations

from iip.core.provenance import Nature, SourceTier

NATURE_WEIGHT = {
    Nature.OFFICIAL: 1.0,
    Nature.OBSERVED: 0.9,
    Nature.DERIVED: 0.9,
    Nature.ESTIMATE: 0.6,
    Nature.FORECAST: 0.4,
    Nature.ASSUMPTION: 0.3,
}
TIER_WEIGHT = {SourceTier.OFFICIAL: 1.0, SourceTier.THIRD_PARTY: 0.85, SourceTier.UNOFFICIAL: 0.6}
AGREEMENT_FACTOR = {0: 0.5, 1: 0.8}  # fonti concordanti oltre la prima: 0 = in disaccordo
ESTIMATED_KNOWN_AT_FACTOR = 0.9
HALF_LIFE_DAYS = 365.0  # dopo un anno senza aggiornamento il peso del dato si dimezza


def quality_score(
    nature: Nature,
    tier: SourceTier,
    agreeing_sources: int,
    age_days: float,
    known_at_is_estimated: bool,
) -> float:
    """``agreeing_sources``: quante fonti riportano lo stesso valore (1 = solo questa,
    0 = altre fonti lo contraddicono)."""
    if agreeing_sources < 0 or age_days < 0:
        raise ValueError("argomenti negativi")
    agreement = AGREEMENT_FACTOR.get(agreeing_sources, 1.0)
    staleness: float = 0.5 ** (age_days / HALF_LIFE_DAYS)
    estimated = ESTIMATED_KNOWN_AT_FACTOR if known_at_is_estimated else 1.0
    score: float = NATURE_WEIGHT[nature] * TIER_WEIGHT[tier] * agreement * staleness * estimated
    return round(min(max(score, 0.0), 1.0), 4)
