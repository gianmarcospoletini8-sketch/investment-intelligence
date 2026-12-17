"""Stabilita' della redditivita' negli anni (ADR 0068).

Funzioni pure sugli indici annuali gia' calcolati: quanto oscillano ROIC e margini. Una
societa' con ROIC alto ma molto variabile vale meno di una con ROIC un po' piu' basso e
regolare. Nessuna soglia di "buono": solo dispersione e tendenza, con le regole scritte.
"""

from __future__ import annotations

import statistics
from dataclasses import dataclass
from datetime import date

from iip.engines.fundamentals.ratios import Ratio

MODEL_VERSION = "1.0"
METRICS = ("roic", "operating_margin", "gross_margin", "fcf_margin")
MAX_YEARS = 10
MIN_YEARS = 5
# Dispersione: scarto tipo in punti (0.03 = 3 punti) o rispetto al livello medio.
STABLE_ABS = 0.03
STABLE_REL = 0.25
VARIABLE_REL = 0.50


@dataclass(frozen=True)
class Stability:
    metric: str
    years: int
    first: date | None
    last: date | None
    values: tuple[float, ...]
    median: float | None
    mean: float | None
    stdev: float | None
    low: float | None
    high: float | None
    negative_years: int
    trend: float | None  # variazione per anno (minimi quadrati), in punti
    verdict: str  # stabile | variabile | instabile | pochi_anni
    reason: str


def _slope(ys: list[float]) -> float:
    n = len(ys)
    xm = (n - 1) / 2
    ym = sum(ys) / n
    den = sum((i - xm) ** 2 for i in range(n))
    return sum((i - xm) * (y - ym) for i, y in enumerate(ys)) / den


def judge(mean: float, stdev: float, negative_years: int) -> tuple[str, str]:
    rel = stdev / abs(mean) if mean else float("inf")
    if negative_years and mean <= 0:
        return "instabile", "in media negativo"
    if stdev <= STABLE_ABS or rel <= STABLE_REL:
        why = f"oscilla di {stdev * 100:.1f} punti ({rel:.0%} del livello medio)"
        return ("stabile", why) if not negative_years else ("variabile", why + ", anni negativi")
    if rel <= VARIABLE_REL and not negative_years:
        return "variabile", f"oscilla di {stdev * 100:.1f} punti ({rel:.0%} del livello medio)"
    extra = f", {negative_years} anni negativi" if negative_years else ""
    return "instabile", f"oscilla di {stdev * 100:.1f} punti ({rel:.0%} del livello medio){extra}"


def stability(ratios: list[Ratio], metric: str, max_years: int = MAX_YEARS) -> Stability:
    rows = sorted(
        (r for r in ratios if r.name == metric and r.value is not None),
        key=lambda r: r.fiscal_year_end,
    )[-max_years:]
    vals = [float(r.value) for r in rows if r.value is not None]
    first = rows[0].fiscal_year_end if rows else None
    last = rows[-1].fiscal_year_end if rows else None
    neg = sum(1 for v in vals if v < 0)
    if len(vals) < MIN_YEARS:
        return Stability(
            metric, len(vals), first, last, tuple(vals), None, None, None, None, None, neg,
            None, "pochi_anni", f"servono almeno {MIN_YEARS} esercizi, disponibili {len(vals)}",
        )  # fmt: skip
    mean = statistics.fmean(vals)
    sd = statistics.stdev(vals)
    verdict, why = judge(mean, sd, neg)
    return Stability(
        metric, len(vals), first, last, tuple(vals), statistics.median(vals), mean, sd,
        min(vals), max(vals), neg, _slope(vals), verdict, why,
    )  # fmt: skip


def overview(ratios: list[Ratio]) -> dict[str, object]:
    """Stabilita' di ROIC e margini; il giudizio complessivo e' quello del ROIC se
    valutabile, altrimenti del margine operativo."""
    rows = [stability(ratios, m) for m in METRICS]
    by = {s.metric: s for s in rows}
    lead = next(
        (by[m] for m in ("roic", "operating_margin") if by[m].verdict != "pochi_anni"), None
    )
    return {
        "model_version": MODEL_VERSION,
        "giudizio": lead.verdict if lead else "pochi_anni",
        "guida": lead.metric if lead else None,
        "indici": [
            {
                "indice": s.metric,
                "anni": s.years,
                "dal": s.first.isoformat() if s.first else None,
                "al": s.last.isoformat() if s.last else None,
                "valori": list(s.values),
                "mediana": s.median,
                "media": s.mean,
                "scarto_tipo": s.stdev,
                "minimo": s.low,
                "massimo": s.high,
                "anni_negativi": s.negative_years,
                "tendenza_annua": s.trend,
                "giudizio": s.verdict,
                "motivo": s.reason,
            }
            for s in rows
        ],
        "regole": (
            f"Ultimi {MAX_YEARS} esercizi al massimo, almeno {MIN_YEARS}. Stabile: scarto tipo "
            f"fino a {STABLE_ABS * 100:.0f} punti o fino al {STABLE_REL:.0%} del livello medio; "
            f"variabile: fino al {VARIABLE_REL:.0%}; oltre, o con anni negativi, instabile."
        ),
    }
