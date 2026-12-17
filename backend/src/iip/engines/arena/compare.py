"""Confronto alla pari fra modalita', indici e gestori professionali (ADR 0090). Motore puro.

Ogni concorrente arriva come livelli di fine mese in euro. Sullo **stesso periodo** (i mesi
in cui esistono tutti, o gli ultimi ``years`` anni) si investono 10.000 EUR all'inizio e si
applicano a tutti le stesse regole italiane: bollo 0,2% l'anno sul valore e, alla fine,
imposta del 26% sul guadagno come se si vendesse tutto. I prezzi dei fondi sono gia' al netto
delle loro commissioni annue; i dividendi sono reinvestiti.

Le curve gia' al netto (strategie della Taratura, ADR 0042) non si tassano di nuovo:
si riportano solo a 10.000 EUR all'inizio del periodo.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from datetime import date

from pydantic import BaseModel, ConfigDict

ARENA_VERSION = "1.0"
CAPITAL = 10_000.0
TAX_RATE = 0.26
STAMP_DUTY = 0.002


class Contender(BaseModel):
    model_config = ConfigDict(frozen=True)

    key: str
    nome: str
    gruppo: str  # modalita / indice / professionista / strategia
    levels: list[tuple[date, float]]  # fine mese, in euro
    net: bool = False  # True = curva gia' al netto di bollo e imposte
    nota: str | None = None


class Row(BaseModel):
    model_config = ConfigDict(frozen=True)

    key: str
    nome: str
    gruppo: str
    finale_eur: float  # dopo bollo e imposta finale
    rendimento_annuo: float  # netto
    calo_massimo: float
    meta: list[float | None]  # rendimento annuo (prima dell'imposta finale) delle due meta'
    vs_riferimento: float | None  # rendimento annuo netto meno quello del riferimento
    batte_riferimento_in_entrambe: bool | None
    posto: int
    nota: str | None = None


class ArenaResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    dal: date | None
    al: date | None
    anni: float
    riferimento: str
    righe: list[Row]
    esclusi: dict[str, str]  # chiave -> motivo
    versione: str = ARENA_VERSION


def _month(d: date) -> tuple[int, int]:
    return (d.year, d.month)


def _cagr(a: float, b: float, years: float) -> float | None:
    if a <= 0 or b <= 0 or years <= 0:
        return None
    return float((b / a) ** (1 / years) - 1)


def _curve(c: Contender, months: Sequence[tuple[int, int]]) -> list[float]:
    """Valore (prima dell'imposta finale, dopo il bollo) a ogni mese, partendo da 10.000."""
    by = {_month(d): v for d, v in c.levels}
    base = by[months[0]]
    out = []
    for i, m in enumerate(months):
        v = CAPITAL * by[m] / base
        if not c.net:
            v *= (1 - STAMP_DUTY) ** (i / 12)
        out.append(v)
    return out


def _after_tax(c: Contender, v: float) -> float:
    return v if c.net else v - max(v - CAPITAL, 0.0) * TAX_RATE


def compare(
    contenders: Sequence[Contender],
    reference: str,
    years: int | None = None,
    min_months: int = 36,
) -> ArenaResult:
    excluded: dict[str, str] = {}
    usable = []
    for c in contenders:
        if len({_month(d) for d, _ in c.levels}) < min_months:
            excluded[c.key] = f"meno di {min_months} mesi di prezzi"
        else:
            usable.append(c)
    ref = next((c for c in usable if c.key == reference), None)
    if ref is None:
        return ArenaResult(
            dal=None,
            al=None,
            anni=0,
            riferimento=reference,
            righe=[],
            esclusi=excluded | {reference: "riferimento senza dati"},
        )
    ref_months = sorted({_month(d) for d, _ in ref.levels})
    if years is not None:
        last = ref_months[-1]
        first = (last[0] - years, last[1])
        ref_months = [m for m in ref_months if m >= first]
    # concorrenti che coprono tutto il periodo del riferimento; gli altri si escludono, per
    # non accorciare il periodo di tutti
    common = set(ref_months)
    keep = []
    for c in usable:
        have = {_month(d) for d, _ in c.levels}
        missing = common - have
        if missing:
            start = min(have)
            excluded[c.key] = (
                f"prezzi solo dal {start[0]}-{start[1]:02d}: non copre tutto il periodo"
            )
        else:
            keep.append(c)
    months = sorted(common)
    if len(months) < min_months:
        return ArenaResult(
            dal=None,
            al=None,
            anni=0,
            riferimento=reference,
            righe=[],
            esclusi=excluded | {reference: "periodo troppo corto"},
        )
    yrs = (len(months) - 1) / 12
    mid = len(months) // 2
    stats = []
    ref_annual: float | None = None
    ref_halves: list[float | None] = []
    for c in keep:
        curve = _curve(c, months)
        final = _after_tax(c, curve[-1])
        annual = _cagr(CAPITAL, final, yrs) or -1.0
        peak, mdd = curve[0], 0.0
        for v in curve:
            peak = max(peak, v)
            mdd = min(mdd, v / peak - 1)
        halves = [
            _cagr(curve[0], curve[mid], mid / 12),
            _cagr(curve[mid], curve[-1], (len(months) - 1 - mid) / 12),
        ]
        stats.append((c, final, annual, mdd, halves))
        if c.key == reference:
            ref_annual, ref_halves = annual, halves
    rows = []
    for pos, (c, final, annual, mdd, halves) in enumerate(sorted(stats, key=lambda s: -s[2]), 1):
        both = None
        if c.key != reference and None not in halves and None not in ref_halves:
            both = all(h > r for h, r in zip(halves, ref_halves, strict=True))  # type: ignore[operator]
        rows.append(
            Row(
                key=c.key,
                nome=c.nome,
                gruppo=c.gruppo,
                finale_eur=final,
                rendimento_annuo=annual,
                calo_massimo=mdd,
                meta=halves,
                vs_riferimento=None
                if c.key == reference or ref_annual is None
                else annual - ref_annual,
                batte_riferimento_in_entrambe=both,
                posto=pos,
                nota=c.nota,
            )
        )
    first, last = months[0], months[-1]
    return ArenaResult(
        dal=date(first[0], first[1], 1),
        al=date(last[0], last[1], 1),
        anni=round(yrs, 1),
        riferimento=reference,
        righe=rows,
        esclusi=excluded,
    )


def blend(
    parts: Sequence[tuple[Sequence[tuple[date, float]], float]],
) -> list[tuple[date, float]]:
    """Portafoglio ribilanciato ogni mese: livelli dai rendimenti mensili pesati, sui mesi
    comuni a tutte le parti."""
    by = [{_month(d): (d, v) for d, v in lv} for lv, _ in parts]
    months = sorted(set.intersection(*(set(b) for b in by))) if by else []
    if len(months) < 2:
        return []
    total = sum(w for _, w in parts)
    level = 100.0
    out = [(by[0][months[0]][0], level)]
    for a, b in zip(months, months[1:], strict=False):
        r = sum(w / total * (bb[b][1] / bb[a][1] - 1) for bb, (_, w) in zip(by, parts, strict=True))
        level *= 1 + r
        out.append((by[0][b][0], level))
    return out


def mix_net(
    parts: Sequence[tuple[Sequence[tuple[date, float]], float]],
) -> list[tuple[date, float]]:
    """Somma di curve gia' al netto tenute separate (senza ribilanciare fra loro), ognuna
    riportata a 1 al primo mese comune e pesata."""
    by = [{_month(d): (d, v) for d, v in lv} for lv, _ in parts]
    months = sorted(set.intersection(*(set(b) for b in by))) if by else []
    if not months:
        return []
    bases = [bb[months[0]][1] for bb in by]
    return [
        (
            by[0][m][0],
            sum(w * bb[m][1] / base for bb, (_, w), base in zip(by, parts, bases, strict=True)),
        )
        for m in months
    ]


def month_end_levels(levels: Sequence[tuple[date, float]]) -> list[tuple[date, float]]:
    """Ultimo livello di ogni mese."""
    ends: dict[tuple[int, int], tuple[date, float]] = {}
    for d, v in levels:
        if v > 0 and not math.isnan(v):
            ends[_month(d)] = (d, v)
    return [ends[k] for k in sorted(ends)]
