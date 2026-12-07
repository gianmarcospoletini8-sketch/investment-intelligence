"""Scenari Bear/Base/Bull, tabella di sensitivita' e DCF inverso.

Il risultato non e' un prezzo obiettivo: e' l'intervallo di valori coerente con ipotesi
esplicite. Le probabilita' degli scenari, se date, sono a loro volta ipotesi.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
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
    for name, r in results.items():
        warnings.extend(f"{name.value}: {w}" for w in r.warnings)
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


def _solve(gap: Callable[[float], float], lo: float, hi: float, tol: float) -> float | None:
    """Bisezione: radice di ``gap`` in [lo, hi], None se il segno non cambia agli estremi."""
    try:
        f_lo, f_hi = gap(lo), gap(hi)
    except ValueError:
        return None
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

    return _solve(gap, lo, hi, tol)


def implied_margin(
    base: DcfBase, a: DcfAssumptions, price: float, tol: float = 1e-6
) -> float | None:
    """Margine EBIT costante che, con le altre ipotesi dello scenario, spiega il prezzo."""

    def gap(m: float) -> float:
        adj = a.model_copy(update={"ebit_margin": (m,) * a.years})
        return run_dcf(base, adj).value_per_share - price

    return _solve(gap, 0.0, 0.95, tol)


def implied_wacc(base: DcfBase, a: DcfAssumptions, price: float, tol: float = 1e-6) -> float | None:
    """WACC che, con le altre ipotesi dello scenario, spiega il prezzo (rendimento atteso
    implicito). Il ROIC terminale resta quello dello scenario, ma non sotto il nuovo WACC."""
    roic = a.roic

    def gap(w: float) -> float:
        adj = DcfAssumptions.model_validate(
            a.model_dump() | {"wacc": w, "terminal_roic": max(roic, w)}
        )
        return run_dcf(base, adj).value_per_share - price

    return _solve(gap, a.terminal_growth + MIN_SPREAD, 0.30, tol)


class MarketImplied(BaseModel):
    """Cosa deve valere, una ipotesi alla volta, perche' il DCF dia il prezzo di mercato."""

    model_config = ConfigDict(frozen=True)

    revenue_growth: float | None  # costante su tutto l'orizzonte
    ebit_margin: float | None  # costante
    wacc: float | None
    base_revenue_growth_avg: float  # media dello scenario Base, per confronto
    base_ebit_margin: float
    base_wacc: float


def market_implied(base: DcfBase, a: DcfAssumptions, price: float) -> MarketImplied:
    return MarketImplied(
        revenue_growth=implied_growth(base, a, price),
        ebit_margin=implied_margin(base, a, price),
        wacc=implied_wacc(base, a, price),
        base_revenue_growth_avg=sum(a.revenue_growth) / a.years,
        base_ebit_margin=sum(a.ebit_margin) / a.years,
        base_wacc=a.wacc,
    )
