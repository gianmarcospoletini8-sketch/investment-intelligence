"""Crescita per segmento (ADR 0069): funzioni pure sui valori per segmento dei depositi.

Per ogni asse (segmenti operativi, prodotti, aree geografiche) e ogni membro: ricavi
dell'ultimo esercizio, peso sul totale dei membri, crescita dell'ultimo anno e media
annua fino a 5 anni, margine operativo dove la societa' lo riporta. Il valore di un
esercizio e' quello del deposito piu' recente noto (le riesposizioni contano).
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Protocol

MODEL_VERSION = "1.0"
MAX_YEARS = 6
CAGR_YEARS = 5
MIN_SHARE_HIGHLIGHT = 0.05

AXES = {
    "StatementBusinessSegmentsAxis": "segmenti",
    "SegmentsAxis": "segmenti",
    "ProductOrServiceAxis": "prodotti",
    "ProductsAndServicesAxis": "prodotti",
    "StatementGeographicalAxis": "aree",
    "GeographicalAreasAxis": "aree",
}
AXIS_ORDER = ("segmenti", "prodotti", "aree")
AXIS_LABEL = {
    "segmenti": "Segmenti operativi",
    "prodotti": "Prodotti e servizi",
    "aree": "Aree geografiche",
}
REVENUE = (
    "us-gaap:RevenueFromContractWithCustomerExcludingAssessedTax",
    "us-gaap:Revenues",
    "us-gaap:SalesRevenueNet",
    "us-gaap:RevenueFromContractWithCustomerIncludingAssessedTax",
    "ifrs-full:Revenue",
    "ifrs-full:RevenueFromContractsWithCustomers",
)
OPERATING = ("us-gaap:OperatingIncomeLoss", "ifrs-full:ProfitLossFromOperatingActivities")
# Membri che non sono un segmento ma una riconciliazione o un totale.
NOT_SEGMENT = re.compile(
    r"Elimination|Consolidat|ReconcilingItem|CorporateNonSegment|OperatingSegmentsMember$|"
    r"ReportableSegmentsAggregation|AllOtherSegments(?!Member$)|SegmentsTotal",
)


class Row(Protocol):
    axis: str
    member: str
    concept: str
    period_end: date
    value: Decimal
    currency: str
    known_at: datetime


@dataclass(frozen=True)
class MemberLine:
    member: str
    label: str
    revenue: dict[date, float]
    operating: dict[date, float]


def label_of(member: str) -> str:
    """'aapl:GreaterChinaSegmentMember' -> 'Greater China'."""
    local = member.rpartition(":")[2]
    for suffix in ("SegmentMember", "Member"):
        if local.endswith(suffix) and len(local) > len(suffix):
            local = local[: -len(suffix)]
            break
    words = re.sub(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", " ", local)
    return words.strip() or member


def _latest(rows: Sequence[Row]) -> dict[tuple[str, str, str, date], Row]:
    """Per asse, membro, concetto ed esercizio: il valore del deposito noto piu' recente."""
    out: dict[tuple[str, str, str, date], Row] = {}
    for r in sorted(rows, key=lambda r: r.known_at):
        group = AXES.get(r.axis.rpartition(":")[2])
        if group is None:
            continue
        out[(group, r.member, r.concept, r.period_end)] = r
    return out


def cagr(first: float, last: float, years: int) -> float | None:
    if years <= 0 or first <= 0 or last <= 0:
        return None
    return float((last / first) ** (1 / years) - 1)


def _pick(
    latest: dict[tuple[str, str, str, date], Row], group: str, candidates: tuple[str, ...]
) -> str | None:
    for c in candidates:
        if any(k[0] == group and k[2] == c for k in latest):
            return c
    return None


def _values(
    latest: dict[tuple[str, str, str, date], Row],
    group: str,
    member: str,
    concept: str | None,
    years: list[date],
) -> dict[date, float]:
    if concept is None:
        return {}
    keys = [(group, member, concept, y) for y in years]
    return {k[3]: float(latest[k].value) for k in keys if k in latest}


def analyse(rows: Sequence[Row]) -> dict[str, Any]:
    latest = _latest(rows)
    axes: list[dict[str, Any]] = []
    for group in AXIS_ORDER:
        rev = _pick(latest, group, REVENUE)
        if rev is None:
            continue
        op = _pick(latest, group, OPERATING)
        members = sorted({k[1] for k in latest if k[0] == group and k[2] == rev})
        members = [m for m in members if not NOT_SEGMENT.search(m.rpartition(":")[2])]
        years = sorted({k[3] for k in latest if k[0] == group and k[2] == rev})[-MAX_YEARS:]
        if not members or not years:
            continue
        currency = next(r.currency for k, r in latest.items() if k[0] == group and k[2] == rev)
        lines = [
            MemberLine(m, label_of(m), _values(latest, group, m, rev, years),
                       _values(latest, group, m, op, years))
            for m in members
        ]  # fmt: skip
        last = years[-1]
        total = sum(line.revenue.get(last, 0.0) for line in lines)
        totals = {y.isoformat(): sum(ln.revenue.get(y, 0.0) for ln in lines) for y in years}
        out_lines: list[dict[str, Any]] = []
        for ln in lines:
            ys = sorted(ln.revenue)
            cur = ln.revenue.get(last)
            prev_year = [y for y in ys if y < last]
            prev = ln.revenue.get(prev_year[-1]) if prev_year else None
            span = [y for y in ys if (last.year - y.year) <= CAGR_YEARS]
            first = span[0] if span else None
            n = (last.year - first.year) if first else 0
            out_lines.append(
                {
                    "membro": ln.member,
                    "nome": ln.label,
                    "ricavi": {y.isoformat(): v for y, v in sorted(ln.revenue.items())},
                    "utile_operativo": {y.isoformat(): v for y, v in sorted(ln.operating.items())},
                    "ultimo": cur,
                    "peso": (cur / total) if cur is not None and total > 0 else None,
                    "crescita_ultimo_anno": (cur / prev - 1)
                    if cur is not None and prev and prev > 0
                    else None,
                    "crescita_media_annua": cagr(ln.revenue[first], cur, n)
                    if cur is not None and first is not None and n >= 2
                    else None,
                    "anni_media": n if n >= 2 else None,
                    "margine_operativo": (ln.operating[last] / cur)
                    if cur and last in ln.operating
                    else None,
                    "attivo_ultimo_anno": cur is not None,
                }
            )
        out_lines.sort(key=lambda x: -(x["ultimo"] or 0.0))
        growth: list[tuple[float, str]] = [
            (x["crescita_media_annua"], x["nome"])
            for x in out_lines
            if (x["peso"] or 0) >= MIN_SHARE_HIGHLIGHT and x["crescita_media_annua"] is not None
        ]
        fastest = max(growth, default=None)
        shrinking = [name for g, name in growth if g < 0]
        axes.append(
            {
                "asse": group,
                "nome": AXIS_LABEL[group],
                "concetto_ricavi": rev,
                "concetto_utile": op,
                "valuta": currency,
                "esercizi": [y.isoformat() for y in years],
                "totale_membri": totals,
                "membri": out_lines,
                "piu_veloce": fastest[1] if fastest else None,
                "in_calo": shrinking,
            }
        )
    return {"model_version": MODEL_VERSION, "assi": axes}
