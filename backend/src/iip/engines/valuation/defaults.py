"""Scenari di partenza costruiti dai dati storici: un punto di partenza, non una previsione.

Ogni scelta e' una regola fissa e scritta nella motivazione dello scenario, cosi' chi legge
sa da dove viene ogni ipotesi e puo' sostituirla. Le regole (ADR 0008):
- crescita dei ricavi: parte dalla crescita composta storica (limitata a -5%/+25%) e
  converge linearmente alla crescita terminale nell'ultimo anno;
- margine EBIT: mediana storica, costante;
- ricavi su capitale: mediana storica (limitata a 0,5-5), altrimenti 1,5 come ipotesi;
- crescita terminale: il minore tra tasso privo di rischio e 2,5%;
- ROIC terminale (rendimento del capitale reinvestito dopo l'orizzonte, ADR 0012): parte
  dal WACC e conserva una quota del vantaggio storico (ROIC mediano - WACC): nulla nel
  Bear, meta' nel Base, tre quarti nel Bull, con un tetto del 50%. Senza ROIC storico, o
  se e' sotto il WACC, resta uguale al WACC (nessun valore creato dalla crescita);
- Bear: crescita -5 punti, margine x0,8, WACC +1 punto; Bull: crescita +5 punti,
  margine x1,15, WACC -0,5 punti. Probabilita' 25/50/25.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict

from iip.engines.valuation.bridge import ReferenceMetrics
from iip.engines.valuation.dcf import DcfAssumptions, linear_path
from iip.engines.valuation.scenarios import Scenario, ScenarioName

YEARS = 5
GROWTH_BOUNDS = (-0.05, 0.25)
S2C_BOUNDS = (0.5, 5.0)
DEFAULT_S2C = 1.5
TERMINAL_CAP = 0.025
PROBABILITIES = {ScenarioName.BEAR: 0.25, ScenarioName.BASE: 0.5, ScenarioName.BULL: 0.25}


TERMINAL_ROIC_CAP = 0.50


class ScenarioShift(BaseModel):
    model_config = ConfigDict(frozen=True)

    growth: float
    margin_factor: float
    wacc: float
    roic_edge_kept: float  # quota del vantaggio storico ROIC - WACC mantenuta per sempre


SHIFTS = {
    ScenarioName.BEAR: ScenarioShift(growth=-0.05, margin_factor=0.8, wacc=0.01, roic_edge_kept=0),
    ScenarioName.BASE: ScenarioShift(growth=0.0, margin_factor=1.0, wacc=0.0, roic_edge_kept=0.5),
    ScenarioName.BULL: ScenarioShift(
        growth=0.05, margin_factor=1.15, wacc=-0.005, roic_edge_kept=0.75
    ),
}


def terminal_roic(historical: float | None, wacc: float, edge_kept: float) -> float:
    """ROIC terminale: WACC piu' la quota mantenuta del vantaggio storico, con un tetto."""
    if historical is None or historical <= wacc:
        return wacc
    return max(wacc, min(TERMINAL_ROIC_CAP, wacc + edge_kept * (historical - wacc)))


def _clamp(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def default_scenarios(
    ref: ReferenceMetrics, wacc: float, risk_free: float, tax_rate: float
) -> list[Scenario]:
    if ref.ebit_margin is None:
        raise ValueError("manca il margine operativo storico: servono ipotesi manuali")
    if ref.revenue_cagr is None:
        raise ValueError("serve almeno due esercizi per la crescita storica")
    g_term = min(risk_free, TERMINAL_CAP)
    g0 = _clamp(ref.revenue_cagr, *GROWTH_BOUNDS)
    s2c_note = "mediana storica"
    if ref.sales_to_capital is None:
        s2c, s2c_note = DEFAULT_S2C, "ipotesi (storico non disponibile)"
    else:
        s2c = _clamp(ref.sales_to_capital, *S2C_BOUNDS)
    out = []
    for name, sh in SHIFTS.items():
        start = max(g0 + sh.growth, -0.5)
        margin = _clamp(ref.ebit_margin * sh.margin_factor, -0.5, 0.6)
        w = wacc + sh.wacc
        roic_t = terminal_roic(ref.roic, w, sh.roic_edge_kept)
        roic_note = (
            f"mediano storico {ref.roic:.1%}, quota del vantaggio mantenuta {sh.roic_edge_kept:.0%}"
            if ref.roic is not None
            else "storico non disponibile: uguale al WACC"
        )
        rationale = (
            f"{name.value}: crescita da {start:.1%} a {g_term:.1%} "
            f"(storica {ref.revenue_cagr:.1%}), margine EBIT {margin:.1%} "
            f"(mediana storica {ref.ebit_margin:.1%}), ricavi/capitale {s2c:.2f} ({s2c_note}), "
            f"WACC {w:.2%}, crescita terminale {g_term:.1%}, "
            f"ROIC terminale {roic_t:.1%} ({roic_note})"
        )
        out.append(
            Scenario(
                name=name,
                probability=PROBABILITIES[name],
                assumptions=DcfAssumptions(
                    revenue_growth=tuple(linear_path(start, g_term, YEARS)),
                    ebit_margin=(margin,) * YEARS,
                    tax_rate=tax_rate,
                    sales_to_capital=s2c,
                    wacc=w,
                    terminal_growth=g_term,
                    terminal_roic=roic_t,
                    rationale=rationale,
                ),
            )
        )
    return out
