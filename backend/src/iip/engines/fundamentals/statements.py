"""Bilanci annuali normalizzati a partire dai Fact (SEC companyfacts o ESEF).

Regole:
- si lavora solo su cio' che era noto a ``as_of`` (vista as-of, ADR 0002);
- un esercizio e' un periodo di tipo YEAR (350-380 giorni, copre gli anni di 52/53
  settimane); lo stato patrimoniale e' letto alla data di chiusura dell'esercizio;
- si usa una sola valuta di bilancio: i fatti in altre valute non vengono convertiti
  ma esclusi e segnalati;
- le voci derivate (EBITDA, free cash flow, debito netto...) hanno natura 'derived' e
  indicano le voci da cui vengono;
- nessun valore mancante viene stimato: resta assente, e gli indici che ne dipendono
  restano vuoti con il motivo. Unica eccezione dichiarata: chi non riporta l'utile
  operativo (es. le petrolifere USA, che non hanno quella riga nel conto economico)
  riceve una stima = utile ante imposte + interessi passivi, con natura 'estimate'.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from iip.core.periods import PeriodType
from iip.core.provenance import Nature
from iip.core.units import UnitKind
from iip.dal.asof import facts_as_of
from iip.dal.models import Fact
from iip.engines.fundamentals.concepts import (
    ALL_CONCEPTS,
    BY_ITEM,
    EXTENSIONS,
    NON_NEGATIVE,
    REPORTED,
    Item,
    ItemDef,
    Timing,
)

# Voci il cui periodo annuale individua un esercizio.
_ANCHORS = (
    BY_ITEM[Item.REVENUE].candidates
    + BY_ITEM[Item.NET_INCOME].candidates
    + BY_ITEM[Item.PROFIT_TOTAL].candidates
)
_ANCHOR_CONCEPTS = frozenset(c for cand in _ANCHORS for c in cand)
BALANCE_TOLERANCE = Decimal("0.01")


class LineValue(BaseModel):
    """Una voce di bilancio con la sua origine."""

    model_config = ConfigDict(frozen=True)

    item: Item
    value: Decimal
    unit: UnitKind
    currency: str | None
    nature: Nature
    concepts: tuple[str, ...]  # concetti XBRL usati (per le derivate: voci canoniche)
    source_refs: tuple[str, ...]  # depositi (es. '10-K 0000320193-24-000123')
    known_at: datetime  # il piu' recente tra i dati usati
    note: str | None = None


class AnnualStatement(BaseModel):
    model_config = ConfigDict(frozen=True)

    subject: str
    fiscal_year_end: date
    period_start: date | None
    currency: str
    values: dict[Item, LineValue]
    warnings: tuple[str, ...] = ()

    def get(self, item: Item) -> Decimal | None:
        lv = self.values.get(item)
        return lv.value if lv is not None else None


class FinancialHistory(BaseModel):
    model_config = ConfigDict(frozen=True)

    subject: str
    as_of: datetime
    currency: str | None
    years: tuple[AnnualStatement, ...] = Field(default_factory=tuple)  # dal piu' vecchio
    warnings: tuple[str, ...] = ()


def _scaled(f: Fact) -> Decimal:
    return f.value * Decimal(str(f.unit.scale)) if f.unit.scale != 1.0 else f.value


def _reporting_currency(facts: list[Fact]) -> tuple[str | None, list[str]]:
    anchors = Counter(
        f.unit.currency
        for f in facts
        if f.metric in _ANCHOR_CONCEPTS and f.unit.kind is UnitKind.MONEY and f.unit.currency
    )
    if not anchors:
        anchors = Counter(
            f.unit.currency for f in facts if f.unit.kind is UnitKind.MONEY and f.unit.currency
        )
    if not anchors:
        return None, []
    currency = anchors.most_common(1)[0][0]
    every = {
        f.unit.currency
        for f in facts
        if f.unit.kind in (UnitKind.MONEY, UnitKind.MONEY_PER_SHARE) and f.unit.currency
    }
    others = sorted(every - {currency})
    warnings = [f"valute diverse da {currency} escluse: {', '.join(others)}"] if others else []
    return currency, warnings


def _unit_ok(f: Fact, d: ItemDef, currency: str) -> bool:
    if f.unit.kind is not d.unit:
        return False
    if d.unit in (UnitKind.MONEY, UnitKind.MONEY_PER_SHARE):
        return f.unit.currency == currency
    return True


class _Index:
    """Fatti per (concetto, fine periodo, tipo), scelti in modo deterministico."""

    def __init__(self, facts: list[Fact]) -> None:
        self._by: dict[tuple[str, date, Timing], list[Fact]] = {}
        for f in facts:
            if f.period.type is PeriodType.YEAR:
                timing = Timing.DURATION
            elif f.period.type is PeriodType.INSTANT:
                timing = Timing.INSTANT
            else:
                continue
            self._by.setdefault((f.metric, f.period.end, timing), []).append(f)

    def pick(
        self, concept: str, end: date, d: ItemDef, currency: str, warnings: list[str]
    ) -> Fact | None:
        found = [f for f in self._by.get((concept, end, d.timing), []) if _unit_ok(f, d, currency)]
        if not found:
            return None
        found.sort(key=lambda f: (f.provenance.known_at, f.provenance.source_id), reverse=True)
        values = {_scaled(f) for f in found}
        if len(values) > 1:
            sources = sorted({f.provenance.source_id for f in found})
            warnings.append(
                f"{concept} al {end}: valori diversi tra le versioni note "
                f"({', '.join(sources)}); uso il piu' recente"
            )
        return found[0]


def _reported(
    d: ItemDef, end: date, idx: _Index, currency: str, warnings: list[str]
) -> LineValue | None:
    for cand in d.candidates:
        parts = [(c, idx.pick(c, end, d, currency, warnings)) for c in cand]
        used = [(c, f) for c, f in parts if f is not None]
        if not used:
            continue
        missing = [c for c, f in parts if f is None]
        single = len(cand) == 1
        notes = []
        if missing:
            notes.append("componenti assenti nel deposito, non sommate: " + ", ".join(missing))
        notes += [
            f"voce propria della societa' ({c}): {EXTENSIONS[c]}"
            for c, _ in used
            if c in EXTENSIONS
        ]
        note = "; ".join(notes) or None
        return LineValue(
            item=d.item,
            value=sum((_scaled(f) for _, f in used), Decimal(0)),
            unit=d.unit,
            currency=currency if d.unit is not UnitKind.SHARES else None,
            nature=used[0][1].provenance.nature if single else Nature.DERIVED,
            concepts=tuple(c for c, _ in used),
            source_refs=tuple(sorted({f.provenance.source_ref or "?" for _, f in used})),
            known_at=max(f.provenance.known_at for _, f in used),
            note=note,
        )
    return None


def _derive(
    item: Item,
    inputs: list[LineValue],
    value: Decimal,
    currency: str,
    note: str | None = None,
    nature: Nature = Nature.DERIVED,
) -> LineValue:
    return LineValue(
        item=item,
        value=value,
        unit=UnitKind.MONEY,
        currency=currency,
        nature=nature,
        concepts=tuple(lv.item.value for lv in inputs),
        source_refs=tuple(sorted({r for lv in inputs for r in lv.source_refs})),
        known_at=max(lv.known_at for lv in inputs),
        note=note,
    )


OPERATING_INCOME_ESTIMATE_NOTE = (
    "utile operativo non riportato nel deposito: stimato come utile ante imposte + "
    "interessi passivi (include i proventi da partecipazioni e gli altri proventi non "
    "operativi)"
)


PRETAX_IDENTITY_NOTE = (
    "utile ante imposte non riportato nel deposito: calcolato come utile netto (incluse le "
    "minoranze) + imposte sul reddito (identita' contabile IAS 1)"
)


def _add_derived(v: dict[Item, LineValue], currency: str) -> None:
    g = v.get
    profit, tax = g(Item.PROFIT_TOTAL), g(Item.INCOME_TAX)
    if Item.NET_INCOME not in v and profit:
        v[Item.NET_INCOME] = profit.model_copy(
            update={
                "item": Item.NET_INCOME,
                "note": "quota della capogruppo non riportata: utile consolidato, "
                "incluse le minoranze",
            }
        )
    if Item.PRETAX_INCOME not in v and profit and tax:
        v[Item.PRETAX_INCOME] = _derive(
            Item.PRETAX_INCOME,
            [profit, tax],
            profit.value + tax.value,
            currency,
            PRETAX_IDENTITY_NOTE,
        )
    pretax, interest = g(Item.PRETAX_INCOME), g(Item.INTEREST_EXPENSE)
    if Item.OPERATING_INCOME not in v and pretax and interest:
        v[Item.OPERATING_INCOME] = _derive(
            Item.OPERATING_INCOME,
            [pretax, interest],
            pretax.value + interest.value,
            currency,
            OPERATING_INCOME_ESTIMATE_NOTE,
            Nature.ESTIMATE,
        )
    rev, cogs = g(Item.REVENUE), g(Item.COST_OF_REVENUE)
    if Item.GROSS_PROFIT not in v and rev and cogs:
        v[Item.GROSS_PROFIT] = _derive(
            Item.GROSS_PROFIT, [rev, cogs], rev.value - cogs.value, currency
        )
    op, da = g(Item.OPERATING_INCOME), g(Item.DEPRECIATION_AMORTIZATION)
    if op and da:
        v[Item.EBITDA] = _derive(Item.EBITDA, [op, da], op.value + da.value, currency)
    ocf, capex = g(Item.OPERATING_CASH_FLOW), g(Item.CAPEX)
    if ocf and capex:
        v[Item.FREE_CASH_FLOW] = _derive(
            Item.FREE_CASH_FLOW, [ocf, capex], ocf.value - capex.value, currency
        )
    fcf, sbc = g(Item.FREE_CASH_FLOW), g(Item.SHARE_BASED_COMP)
    if fcf and sbc:
        v[Item.FCF_AFTER_SBC] = _derive(
            Item.FCF_AFTER_SBC, [fcf, sbc], fcf.value - sbc.value, currency,
            "stock option e azioni ai dipendenti trattate come costo in denaro (ADR 0066)",
        )  # fmt: skip
    debt_parts = [x for x in (g(Item.DEBT_CURRENT), g(Item.DEBT_NONCURRENT)) if x]
    if debt_parts:
        note = None
        if len(debt_parts) == 1:
            absent = (
                Item.DEBT_NONCURRENT
                if debt_parts[0].item is Item.DEBT_CURRENT
                else Item.DEBT_CURRENT
            )
            note = f"{absent.value} non presente nel deposito: non sommato"
        v[Item.TOTAL_DEBT] = _derive(
            Item.TOTAL_DEBT,
            debt_parts,
            sum((x.value for x in debt_parts), Decimal(0)),
            currency,
            note,
        )
    debt, cash = g(Item.TOTAL_DEBT), g(Item.CASH)
    if debt and cash:
        v[Item.NET_DEBT] = _derive(
            Item.NET_DEBT,
            [debt, cash],
            debt.value - cash.value,
            currency,
            "esclusi i debiti per leasing (vedi lease_liabilities)",
        )
    parent, mino = g(Item.EQUITY_PARENT), g(Item.MINORITY_INTEREST)
    if Item.EQUITY_TOTAL not in v and parent and mino:
        v[Item.EQUITY_TOTAL] = _derive(
            Item.EQUITY_TOTAL, [parent, mino], parent.value + mino.value, currency
        )


def _checks(v: dict[Item, LineValue]) -> list[str]:
    out = [
        f"{item.value} negativo ({lv.value}): segno anomalo, verificare il deposito"
        for item, lv in v.items()
        if item in NON_NEGATIVE and lv.value < 0
    ]
    assets, liab = v.get(Item.TOTAL_ASSETS), v.get(Item.TOTAL_LIABILITIES)
    eq = v.get(Item.EQUITY_TOTAL) or v.get(Item.EQUITY_PARENT)
    if assets and liab and eq and assets.value != 0:
        gap = abs(assets.value - liab.value - eq.value) / abs(assets.value)
        if gap > BALANCE_TOLERANCE:
            out.append(f"attivo diverso da passivo + patrimonio netto ({gap:.2%})")
    return out


def build_history(facts: Iterable[Fact], subject: str, as_of: datetime) -> FinancialHistory:
    """Costruisce i bilanci annuali di ``subject`` con i soli dati noti a ``as_of``."""
    known = [
        f for f in facts_as_of(facts, as_of) if f.subject == subject and f.metric in ALL_CONCEPTS
    ]
    currency, warnings = _reporting_currency(known)
    if currency is None:
        return FinancialHistory(
            subject=subject, as_of=as_of, currency=None, warnings=("nessun dato di bilancio",)
        )
    idx = _Index(known)
    year_spans: dict[date, date | None] = {}
    for f in known:
        if (
            f.metric in _ANCHOR_CONCEPTS
            and f.period.type is PeriodType.YEAR
            and f.unit.currency == currency
        ):
            year_spans.setdefault(f.period.end, f.period.start)
    years = []
    for end in sorted(year_spans):
        year_warnings: list[str] = []
        values: dict[Item, LineValue] = {}
        for d in REPORTED:
            lv = _reported(d, end, idx, currency, year_warnings)
            if lv is not None:
                values[d.item] = lv
        _add_derived(values, currency)
        year_warnings.extend(_checks(values))
        years.append(
            AnnualStatement(
                subject=subject,
                fiscal_year_end=end,
                period_start=year_spans[end],
                currency=currency,
                values=values,
                warnings=tuple(year_warnings),
            )
        )
    return FinancialHistory(
        subject=subject,
        as_of=as_of,
        currency=currency,
        years=tuple(years),
        warnings=tuple(warnings),
    )
