"""Qualita' dei bilanci (ADR 0123): bilanci annuali dalla stessa costruzione delle altre
pagine, piu' tre voci lette a parte per il Beneish (crediti commerciali, spese generali,
immobilizzazioni materiali) dai fatti XBRL dello stesso esercizio."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from iip.core.periods import PeriodType
from iip.core.units import UnitKind
from iip.core.watchlist import Watchlist
from iip.dal.models import Fact
from iip.db.repository import Repository
from iip.engines.fundamentals import earnings_quality as eq
from iip.engines.fundamentals.concepts import ALL_CONCEPTS
from iip.engines.fundamentals.statements import build_history

# voce -> (concetti XBRL in ordine di preferenza, e' un valore di fine periodo?)
EXTRA: dict[str, tuple[tuple[str, ...], bool]] = {
    "crediti": (
        (
            "us-gaap:AccountsReceivableNetCurrent",
            "us-gaap:ReceivablesNetCurrent",
            "ifrs-full:TradeAndOtherCurrentReceivables",
            "ifrs-full:CurrentTradeReceivables",
        ),
        True,
    ),
    "spese_generali": (
        (
            "us-gaap:SellingGeneralAndAdministrativeExpense",
            "ifrs-full:SellingGeneralAndAdministrativeExpense",
        ),
        False,
    ),
    "immobilizzazioni": (
        ("us-gaap:PropertyPlantAndEquipmentNet", "ifrs-full:PropertyPlantAndEquipment"),
        True,
    ),
}
ALL_EXTRA = frozenset(c for cs, _ in EXTRA.values() for c in cs)
NOTE = (
    "Calcoli sui bilanci annuali ufficiali noti alla data. Piotroski: 9 segnali (8-9 solido, "
    "0-2 debole). Sloan: utile meno cassa operativa sull'attivo medio (oltre il 10% = utili "
    "poco coperti da cassa). Beneish: sopra -1,78 il profilo somiglia a quello di chi ha "
    "manipolato i conti; e' un motivo per leggere il bilancio, non una prova. Banche e "
    "assicurazioni hanno bilanci diversi: questi indicatori valgono poco per loro."
)


def _value(f: Fact) -> float:
    v = f.value * Decimal(str(f.unit.scale)) if f.unit.scale != 1.0 else f.value
    return float(v)


def extras(facts: list[Fact], year_ends: list[date], currency: str | None) -> dict[date, eq.Extras]:
    """Per ogni fine esercizio, le tre voci se il bilancio le riporta in quella valuta."""
    out: dict[date, eq.Extras] = {}
    for end in year_ends:
        row: eq.Extras = {}
        for key, (concepts, instant) in EXTRA.items():
            for c in concepts:
                hits = [
                    f
                    for f in facts
                    if f.metric == c
                    and f.unit.kind is UnitKind.MONEY
                    and f.unit.currency == currency
                    and f.period.end == end
                    and (
                        f.period.type is PeriodType.INSTANT
                        if instant
                        else f.period.start is not None
                        and 330 <= (f.period.end - f.period.start).days <= 400
                    )
                ]
                if hits:
                    best = max(hits, key=lambda f: f.provenance.known_at)
                    row[key] = _value(best)
                    break
        out[end] = row
    return out


def view(repo: Repository, wl: Watchlist, instrument: str, as_of: datetime) -> dict[str, Any]:
    item = wl.instrument(instrument)
    if item is None or not item.subject:
        raise LookupError(f"{instrument}: nessun emittente con bilanci")
    facts = repo.subject_facts_as_of(item.subject, ALL_CONCEPTS | ALL_EXTRA, as_of)
    history = build_history([f for f in facts if f.metric in ALL_CONCEPTS], item.subject, as_of)
    ends = [y.fiscal_year_end for y in history.years]
    out = eq.overview(history, extras(facts, ends, history.currency))
    return {"instrument": instrument, "as_of": as_of.isoformat(), **out, "nota": NOTE}
