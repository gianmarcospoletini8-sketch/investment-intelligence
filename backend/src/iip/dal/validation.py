"""Controlli di qualita'. Un dato che non li supera va in quarantena, non viene scartato."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from iip.dal.models import CorporateAction, CorporateActionKind, PriceBar, Quarantined

# Variazione giornaliera oltre la quale un prezzo e' sospetto se non spiegata da uno split.
# Ipotesi documentata in docs/METHODOLOGY-dati.md.
MAX_DAILY_MOVE = Decimal("0.5")


@dataclass
class ValidationOutcome:
    accepted: list[PriceBar]
    quarantined: list[Quarantined]


def _q(bar: PriceBar, reason: str, now: datetime) -> Quarantined:
    return Quarantined(
        source_id=bar.provenance.source_id,
        entity=f"{bar.instrument}@{bar.trade_date.isoformat()}",
        reason=reason,
        payload=bar.model_dump(mode="json"),
        detected_at=now,
    )


def bar_problems(bar: PriceBar) -> list[str]:
    """Incoerenze interne di una singola barra."""
    problems = []
    prices = [p for p in (bar.open, bar.high, bar.low, bar.close) if p is not None]
    if any(p <= 0 for p in prices):
        problems.append("prezzo non positivo")
    if bar.volume is not None and bar.volume < 0:
        problems.append("volume negativo")
    if bar.high is not None and bar.low is not None:
        if bar.high < bar.low:
            problems.append("massimo inferiore al minimo")
        for name, v in (("apertura", bar.open), ("chiusura", bar.close)):
            if v is not None and not (bar.low <= v <= bar.high):
                problems.append(f"{name} fuori dall'intervallo minimo-massimo")
    return problems


def validate_price_series(
    bars: Iterable[PriceBar],
    actions: Iterable[CorporateAction],
    now: datetime,
) -> ValidationOutcome:
    """Controlla barre singole e salti tra giorni consecutivi.

    Un salto oltre MAX_DAILY_MOVE e' accettato solo se nello stesso giorno c'e' uno split.
    """
    split_days = {(a.instrument, a.ex_date) for a in actions if a.kind is CorporateActionKind.SPLIT}
    accepted: list[PriceBar] = []
    quarantined: list[Quarantined] = []
    previous: dict[str, PriceBar] = {}
    for bar in sorted(bars, key=lambda b: (b.instrument, b.trade_date)):
        problems = bar_problems(bar)
        prev = previous.get(bar.instrument)
        if not problems and prev is not None and prev.close > 0:
            move = abs(bar.close / prev.close - 1)
            if move > MAX_DAILY_MOVE and (bar.instrument, bar.trade_date) not in split_days:
                problems.append(f"variazione giornaliera {move:.0%} senza split")
        if problems:
            quarantined.append(_q(bar, "; ".join(problems), now))
            continue
        accepted.append(bar)
        previous[bar.instrument] = bar
    return ValidationOutcome(accepted=accepted, quarantined=quarantined)
