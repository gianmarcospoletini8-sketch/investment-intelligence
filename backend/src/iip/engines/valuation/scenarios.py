"""Scenari Bear/Base/Bull, tabella di sensitivita' e DCF inverso.

Il risultato non e' un prezzo obiettivo: e' l'intervallo di valori coerente con ipotesi
esplicite. Le probabilita' degli scenari, se date, sono a loro volta ipotesi.
"""

from __future__ import annotations

from collections.abc import Sequence
from enum import StrEnum

from pydantic import BaseModel, ConfigDict

from iip.engines.valuation.dcf import (
    MIN_SPREAD,
    DcfAssumptions,
    DcfBase,
    DcfResult,
    run_dcf,
)
from iip.engines.valuation.inputs import Input


class ScenarioName(StrEnum):
    BEAR = "bear"
    BASE = "base"
    BULL = "bull"


class Scenario(BaseModel):
    model_config = ConfigDict(frozen=True)

    name: ScenarioName
    assumptions: DcfAssumptions
    probability: float | None = None


class ScenarioResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    results: dict[ScenarioName, DcfResult]
    price: Input | None
    upside: dict[ScenarioName, float]  # valore / prezzo - 1
    expected_value_per_share: float | None
    warnings: tuple[str, ...] = ()

    def per_share(self) -> dict[ScenarioName, float]:
        return {k: v.value_per_share for k, v in self.results.items()}


def run_scenarios(
    base: DcfBase, scenarios: Sequence[Scenario], price: Input | None = None
) -> ScenarioResult:
    names = [s.name for s in scenarios]
    if sorted(names) != sorted(ScenarioName):
        raise ValueError("servono esattamente gli scenari bear, base e bull")
    results = {s.name: run_dcf(base, s.assumptions) for s in scenarios}
    warnings: list[str] = []
    v = {k: r.value_per_share for k, r in results.items()}
    if not v[ScenarioName.BEAR] <= v[ScenarioName.BASE] <= v[ScenarioName.BULL]:
        warnings.append("valori non ordinati bear <= base <= bull: rivedere le ipotesi")
    probs = [s.probability for s in scenarios]
    expected = None
    if all(p is not None for p in probs):
        total = sum(p for p in probs if p is not None)
        if any(p is not None and p < 0 for p in probs) or abs(total - 1) > 1e-9:
            raise ValueError("le probabilita' devono essere non negative e sommare a 1")
        expected = sum((s.probability or 0.0) * results[s.name].value_per_share for s in scenarios)
    elif any(p is not None for p in probs):
        raise ValueError("indicare la probabilita' per tutti gli scenari o per nessuno")
    upside: dict[ScenarioName, float] = {}
    if price is not None:
        if price.value <= 0:
            raise ValueError("prezzo non positivo")
        upside = {k: val / price.value - 1 for k, val in v.items()}
    for r in results.values():
        warnings.extend(f"{r.assumptions.rationale or 'scenario'}: {w}" for w in r.warnings)
    return ScenarioResult(
        results=results,
        price=price,
        upside=upside,
        expected_value_per_share=expected,
        warnings=tuple(warnings),
    )


def sensitivity(
    base: DcfBase,
    a: DcfAssumptions,
    waccs: Sequence[float],
    growths: Sequence[float],
) -> list[list[float | None]]:
    """Valore per azione al variare di WACC (righe) e crescita terminale (colonne).

    Le combinazioni non ammissibili (crescita troppo vicina al WACC) restano vuote.
    """
    grid: list[list[float | None]] = []
    for w in waccs:
        row: list[float | None] = []
        for g in growths:
            if w - g < MIN_SPREAD:
                row.append(None)
                continue
            try:
                adj = a.model_copy(update={"wacc": w, "terminal_growth": g})
                DcfAssumptions.model_validate(adj.model_dump())
                row.append(run_dcf(base, adj).value_per_share)
            except ValueError:
                row.append(None)
        grid.append(row)
    return grid


def implied_growth(
    base: DcfBase,
    a: DcfAssumptions,
    price: float,
    lo: float = -0.5,
    hi: float = 1.0,
    tol: float = 1e-6,
) -> float | None:
    """DCF inverso: crescita annua costante dei ricavi nell'orizzonte esplicito che porta
    il valore per azione al prezzo di mercato, a parita' delle altre ipotesi.

    Restituisce None se nessuna crescita nell'intervallo [lo, hi] spiega il prezzo.
    """

    def gap(g: float) -> float:
        adj = a.model_copy(update={"revenue_growth": (g,) * a.years})
        return run_dcf(base, adj).value_per_share - price

    f_lo, f_hi = gap(lo), gap(hi)
    if f_lo * f_hi > 0:
        return None
    for _ in range(200):
        mid = (lo + hi) / 2
        f_mid = gap(mid)
        if abs(f_mid) < tol or hi - lo < tol:
            return mid
        if f_lo * f_mid <= 0:
            hi = mid
        else:
            lo, f_lo = mid, f_mid
    return (lo + hi) / 2
