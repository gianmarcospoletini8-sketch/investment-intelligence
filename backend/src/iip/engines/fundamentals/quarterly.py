"""Trimestri (o semestri) e dati degli ultimi dodici mesi (TTM), con i soli dati noti.

Come i depositi riportano i periodi infrannuali:
- SEC 10-Q: il conto economico ha sia il trimestre (3 mesi) sia il progressivo da inizio
  esercizio; il rendiconto finanziario spesso solo il progressivo (6 o 9 mesi). Il quarto
  trimestre non e' mai depositato: si ricava come esercizio meno progressivo a 9 mesi.
- ESEF: molte societa' europee pubblicano solo la semestrale. Il periodo minimo e' allora
  il semestre, e il TTM si costruisce con due semestri (dichiarato in ``granularity``).

Regole:
- un sottoperiodo e' delimitato dalle date di fine dei periodi progressivi che iniziano
  con l'esercizio (e dai trimestri riportati da soli);
- voce di flusso: valore riportato per il sottoperiodo se c'e', altrimenti differenza tra
  due progressivi (natura 'derived', con la nota della differenza); mai stimato;
- voce di stato (istante): valore alla fine del sottoperiodo;
- utile per azione e azioni medie non sono sommabili: entrano solo se riportati per il
  sottoperiodo e non entrano nel TTM;
- TTM: sottoperiodi contigui all'indietro dall'ultimo fino a coprire 350-380 giorni; una
  voce entra nel TTM solo se presente in tutti; e' noto dal deposito piu' recente usato.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date, datetime, timedelta
from decimal import Decimal
from enum import StrEnum

from pydantic import BaseModel, ConfigDict

from iip.core.periods import PeriodType
from iip.core.provenance import Nature
from iip.core.units import UnitKind
from iip.dal.asof import facts_as_of
from iip.dal.models import Fact
from iip.engines.fundamentals.concepts import ALL_CONCEPTS, REPORTED, Item, ItemDef, Timing
from iip.engines.fundamentals.statements import (
    _ANCHOR_CONCEPTS,
    AnnualStatement,
    LineValue,
    _add_derived,
    _checks,
    _reporting_currency,
    _scaled,
    _unit_ok,
    build_history,
)

NOT_ADDITIVE = frozenset({Item.EPS_DILUTED, Item.SHARES_DILUTED})
TTM_MIN_DAYS, TTM_MAX_DAYS = 350, 380
# Durata minima e massima di un sottoperiodo (un trimestre di 13 settimane ha 91 giorni;
# un semestre puo' arrivare a 190).
SUB_MIN_DAYS, SUB_MAX_DAYS = 80, 190


class Granularity(StrEnum):
    YEAR = "year"  # nessun periodo infrannuale dopo l'ultimo esercizio: TTM = esercizio
    QUARTER = "quarter"
    HALF_YEAR = "half_year"
    MIXED = "mixed"


class SubPeriod(BaseModel):
    model_config = ConfigDict(frozen=True)

    start: date
    end: date
    fiscal_year_start: date
    type: PeriodType  # QUARTER o HALF_YEAR
    currency: str
    values: dict[Item, LineValue]
    warnings: tuple[str, ...] = ()

    @property
    def days(self) -> int:
        return (self.end - self.start).days + 1


class Ttm(BaseModel):
    model_config = ConfigDict(frozen=True)

    start: date
    end: date
    granularity: Granularity
    periods: tuple[tuple[date, date], ...]
    currency: str
    values: dict[Item, LineValue]
    missing: dict[Item, str]  # voci non calcolabili e perche'
    known_at: datetime


class QuarterlyHistory(BaseModel):
    model_config = ConfigDict(frozen=True)

    subject: str
    as_of: datetime
    currency: str | None
    periods: tuple[SubPeriod, ...] = ()  # dal piu' vecchio
    ttm: Ttm | None = None
    ttm_reason: str | None = None
    warnings: tuple[str, ...] = ()


def _dur(f: Fact) -> int:
    assert f.period.start is not None
    return (f.period.end - f.period.start).days + 1


class _Durations:
    """Fatti di durata e di istante per concetto, scelti in modo deterministico."""

    def __init__(self, facts: list[Fact]) -> None:
        self.dur: dict[tuple[str, date, date], list[Fact]] = {}
        self.inst: dict[tuple[str, date], list[Fact]] = {}
        for f in facts:
            if f.period.type is PeriodType.INSTANT:
                self.inst.setdefault((f.metric, f.period.end), []).append(f)
            elif f.period.start is not None:
                self.dur.setdefault((f.metric, f.period.start, f.period.end), []).append(f)

    @staticmethod
    def _best(found: list[Fact], d: ItemDef, currency: str) -> Fact | None:
        ok = [f for f in found if _unit_ok(f, d, currency)]
        if not ok:
            return None
        return max(ok, key=lambda f: (f.provenance.known_at, f.provenance.source_id))

    def duration(self, c: str, start: date, end: date, d: ItemDef, ccy: str) -> Fact | None:
        return self._best(self.dur.get((c, start, end), []), d, ccy)

    def instant(self, c: str, end: date, d: ItemDef, ccy: str) -> Fact | None:
        return self._best(self.inst.get((c, end), []), d, ccy)


def _line(
    d: ItemDef,
    used: list[Fact],
    value: Decimal,
    currency: str,
    derived: bool,
    concepts: tuple[str, ...],
    note: str | None,
) -> LineValue:
    return LineValue(
        item=d.item,
        value=value,
        unit=d.unit,
        currency=currency if d.unit is not UnitKind.SHARES else None,
        nature=Nature.DERIVED if derived else used[0].provenance.nature,
        concepts=concepts,
        source_refs=tuple(sorted({f.provenance.source_ref or "?" for f in used})),
        known_at=max(f.provenance.known_at for f in used),
        note=note,
    )


def _flow_value(
    d: ItemDef, fy_start: date, start: date, end: date, idx: _Durations, currency: str
) -> LineValue | None:
    """Valore di una voce di flusso nel sottoperiodo [start, end]."""
    for cand in d.candidates:
        total = Decimal(0)
        used: list[Fact] = []
        notes: list[str] = []
        derived = len(cand) > 1
        for c in cand:
            direct = idx.duration(c, start, end, d, currency)
            if direct is not None:
                total += _scaled(direct)
                used.append(direct)
                continue
            if d.item in NOT_ADDITIVE:
                break
            ytd_end = idx.duration(c, fy_start, end, d, currency)
            if ytd_end is None:
                break
            if start == fy_start:
                total += _scaled(ytd_end)
                used.append(ytd_end)
                continue
            ytd_prev = idx.duration(c, fy_start, start - timedelta(days=1), d, currency)
            if ytd_prev is None:
                break
            total += _scaled(ytd_end) - _scaled(ytd_prev)
            used += [ytd_end, ytd_prev]
            derived = True
            notes.append(
                f"{c}: progressivo al {end} meno progressivo al {start - timedelta(days=1)}"
            )
        else:
            if used:
                note = "ricavato come differenza: " + "; ".join(notes) if notes else None
                return _line(d, used, total, currency, derived, cand, note)
    return None


def _instant_value(d: ItemDef, end: date, idx: _Durations, currency: str) -> LineValue | None:
    for cand in d.candidates:
        found = [idx.instant(c, end, d, currency) for c in cand]
        used = [f for f in found if f is not None]
        if not used:
            continue
        missing = [c for c, f in zip(cand, found, strict=True) if f is None]
        note = "componenti assenti, non sommate: " + ", ".join(missing) if missing else None
        value = sum((_scaled(f) for f in used), Decimal(0))
        concepts = tuple(c for c, f in zip(cand, found, strict=True) if f is not None)
        return _line(d, used, value, currency, len(cand) > 1, concepts, note)
    return None


def _fiscal_years(known: list[Fact], currency: str) -> list[tuple[date, date | None]]:
    """(inizio, fine) degli esercizi: chiusi (periodo annuale) e quello in corso (fine None)."""
    years: dict[date, date] = {}
    for f in known:
        if (
            f.metric in _ANCHOR_CONCEPTS
            and f.period.type is PeriodType.YEAR
            and f.period.start is not None
            and f.unit.currency == currency
        ):
            years.setdefault(f.period.start, f.period.end)
    out: list[tuple[date, date | None]] = [(s, years[s]) for s in sorted(years)]
    if out:
        last_end = out[-1][1]
        assert last_end is not None
        out.append((last_end + timedelta(days=1), None))
        return out
    # Nessun esercizio chiuso noto: l'esercizio in corso inizia con il progressivo piu' vecchio.
    starts = [
        f.period.start
        for f in known
        if f.metric in _ANCHOR_CONCEPTS
        and f.period.start is not None
        and f.period.type is not PeriodType.INSTANT
        and f.unit.currency == currency
    ]
    return [(min(starts), None)] if starts else []


def _boundaries(
    known: list[Fact], currency: str, fy_start: date, fy_end: date | None
) -> list[tuple[date, date]]:
    """Sottoperiodi contigui dell'esercizio dedotti dai periodi delle voci principali."""
    ends: set[date] = set()
    singles: set[tuple[date, date]] = set()
    for f in known:
        if f.metric not in _ANCHOR_CONCEPTS or f.period.start is None:
            continue
        if f.unit.currency != currency or f.period.type is PeriodType.INSTANT:
            continue
        if f.period.start < fy_start or (fy_end is not None and f.period.end > fy_end):
            continue
        days = _dur(f)
        if f.period.start == fy_start and days < 350:
            ends.add(f.period.end)
        elif SUB_MIN_DAYS <= days <= SUB_MAX_DAYS:
            singles.add((f.period.start, f.period.end))
    for s, e in singles:
        ends.add(e)
        if s > fy_start:
            ends.add(s - timedelta(days=1))
    if fy_end is not None and ends:
        ends.add(fy_end)
    out = []
    start = fy_start
    for e in sorted(ends):
        out.append((start, e))
        start = e + timedelta(days=1)
    return [(s, e) for s, e in out if SUB_MIN_DAYS <= (e - s).days + 1 <= SUB_MAX_DAYS]


def build_quarters(facts: Iterable[Fact], subject: str, as_of: datetime) -> QuarterlyHistory:
    """Sottoperiodi infrannuali e TTM di ``subject`` con i soli dati noti a ``as_of``."""
    known = [
        f for f in facts_as_of(facts, as_of) if f.subject == subject and f.metric in ALL_CONCEPTS
    ]
    currency, warnings = _reporting_currency(known)
    if currency is None:
        return QuarterlyHistory(
            subject=subject, as_of=as_of, currency=None, ttm_reason="nessun dato di bilancio"
        )
    idx = _Durations(known)
    periods: list[SubPeriod] = []
    for fy_start, fy_end in _fiscal_years(known, currency):
        for start, end in _boundaries(known, currency, fy_start, fy_end):
            values: dict[Item, LineValue] = {}
            for d in REPORTED:
                lv = (
                    _flow_value(d, fy_start, start, end, idx, currency)
                    if d.timing is Timing.DURATION
                    else _instant_value(d, end, idx, currency)
                )
                if lv is not None:
                    values[d.item] = lv
            if Item.REVENUE not in values and Item.NET_INCOME not in values:
                continue
            _add_derived(values, currency)
            days = (end - start).days + 1
            periods.append(
                SubPeriod(
                    start=start,
                    end=end,
                    fiscal_year_start=fy_start,
                    type=PeriodType.QUARTER if days <= 98 else PeriodType.HALF_YEAR,
                    currency=currency,
                    values=values,
                    warnings=tuple(_checks(values)),
                )
            )
    annual = build_history(known, subject, as_of)
    last_year = annual.years[-1] if annual.currency == currency and annual.years else None
    ttm: Ttm | None
    reason: str | None
    if last_year is not None and (not periods or periods[-1].end <= last_year.fiscal_year_end):
        ttm, reason = _annual_ttm(last_year), None
    else:
        ttm, reason = _ttm(periods, currency)
    return QuarterlyHistory(
        subject=subject,
        as_of=as_of,
        currency=currency,
        periods=tuple(periods),
        ttm=ttm,
        ttm_reason=reason,
        warnings=tuple(warnings),
    )


def _annual_ttm(year: AnnualStatement) -> Ttm:
    start = year.period_start or (year.fiscal_year_end - timedelta(days=364))
    values = dict(year.values)
    missing = {i: "non sommabile tra periodi" for i in NOT_ADDITIVE if i in values}
    for i in NOT_ADDITIVE:
        values.pop(i, None)
    return Ttm(
        start=start,
        end=year.fiscal_year_end,
        granularity=Granularity.YEAR,
        periods=((start, year.fiscal_year_end),),
        currency=year.currency,
        values=values,
        missing=missing,
        known_at=max(lv.known_at for lv in values.values()),
    )


def _ttm(periods: list[SubPeriod], currency: str) -> tuple[Ttm | None, str | None]:
    if not periods:
        return None, "nessun trimestre o semestre nei depositi noti"
    chain = [periods[-1]]
    span = periods[-1].days
    for p in reversed(periods[:-1]):
        if span >= TTM_MIN_DAYS:
            break
        if p.end + timedelta(days=1) != chain[0].start:
            return None, f"periodi non contigui prima del {chain[0].start}: TTM non calcolabile"
        chain.insert(0, p)
        span += p.days
    if not TTM_MIN_DAYS <= span <= TTM_MAX_DAYS:
        return None, f"i periodi disponibili coprono {span} giorni, servono {TTM_MIN_DAYS}-380"
    kinds = {p.type for p in chain}
    gran = (
        Granularity.MIXED
        if len(kinds) > 1
        else Granularity.QUARTER
        if PeriodType.QUARTER in kinds
        else Granularity.HALF_YEAR
    )
    values: dict[Item, LineValue] = {}
    missing: dict[Item, str] = {}
    last = chain[-1]
    for d in REPORTED:
        if d.timing is Timing.INSTANT:
            if d.item in last.values:
                values[d.item] = last.values[d.item]
            continue
        if d.item in NOT_ADDITIVE:
            missing[d.item] = "non sommabile tra periodi"
            continue
        parts = [p.values.get(d.item) for p in chain]
        if any(x is None for x in parts):
            absent = [f"{p.start}..{p.end}" for p, x in zip(chain, parts, strict=True) if x is None]
            if len(absent) < len(chain):
                missing[d.item] = "assente in " + ", ".join(absent)
            continue
        lvs = [x for x in parts if x is not None]
        values[d.item] = LineValue(
            item=d.item,
            value=sum((x.value for x in lvs), Decimal(0)),
            unit=d.unit,
            currency=currency,
            nature=Nature.DERIVED,
            concepts=tuple(dict.fromkeys(c for x in lvs for c in x.concepts)),
            source_refs=tuple(sorted({r for x in lvs for r in x.source_refs})),
            known_at=max(x.known_at for x in lvs),
            note=f"somma di {len(lvs)} periodi",
        )
    _add_derived(values, currency)
    return (
        Ttm(
            start=chain[0].start,
            end=last.end,
            granularity=gran,
            periods=tuple((p.start, p.end) for p in chain),
            currency=currency,
            values=values,
            missing=missing,
            known_at=max(lv.known_at for lv in values.values()),
        ),
        None,
    )
