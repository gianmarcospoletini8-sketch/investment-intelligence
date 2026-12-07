"""Scenari di partenza costruiti dai dati storici: un punto di partenza, non una previsione.

Ogni scelta e' una regola fissa e scritta nella motivazione dello scenario, cosi' chi legge
sa da dove viene ogni ipotesi e puo' sostituirla. Le regole (ADR 0008):
- orizzonte di 10 anni (ADR 0012, aggiornamento);
- crescita dei ricavi di partenza: media tra la crescita composta degli ultimi esercizi e
  quella dell'ultimo anno (limitata a -5%/+25%); resta tale per i primi 3 anni, poi scende
  linearmente fino alla crescita terminale nel decimo anno;
- margine EBIT: media tra la mediana storica e l'ultimo esercizio, costante;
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

YEARS = 10
HIGH_GROWTH_YEARS = 3  # anni alla crescita di partenza, poi rallentamento lineare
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


def growth_path(start: float, terminal: float, years: int = YEARS) -> list[float]:
    """Crescita di partenza per HIGH_GROWTH_YEARS anni, poi lineare fino alla terminale."""
    hold = min(HIGH_GROWTH_YEARS, years - 1)
    return [start] * hold + linear_path(start, terminal, years - hold + 1)[1:]


def _blend(history: float, latest: float | None) -> float:
    return history if latest is None else (history + latest) / 2


def default_scenarios(
    ref: ReferenceMetrics, wacc: float, risk_free: float, tax_rate: float
) -> list[Scenario]:
    if ref.ebit_margin is None:
        raise ValueError("manca il margine operativo storico: servono ipotesi manuali")
    if ref.revenue_cagr is None:
        raise ValueError("serve almeno due esercizi per la crescita storica")
    g_term = min(risk_free, TERMINAL_CAP)
    g_ref = _blend(ref.revenue_cagr, ref.latest_revenue_growth)
    g0 = _clamp(g_ref, *GROWTH_BOUNDS)
    m_ref = _blend(ref.ebit_margin, ref.latest_ebit_margin)
    g_note = f"storica {ref.revenue_cagr:.1%}" + (
        f", ultimo anno {ref.latest_revenue_growth:.1%}"
        if ref.latest_revenue_growth is not None
        else ""
    )
    m_note = f"mediana storica {ref.ebit_margin:.1%}" + (
        f", ultimo esercizio {ref.latest_ebit_margin:.1%}"
        if ref.latest_ebit_margin is not None
        else ""
    )
    s2c_note = "mediana storica"
    if ref.sales_to_capital is None:
        s2c, s2c_note = DEFAULT_S2C, "ipotesi (storico non disponibile)"
    else:
        s2c = _clamp(ref.sales_to_capital, *S2C_BOUNDS)
    out = []
    for name, sh in SHIFTS.items():
        start = max(g0 + sh.growth, -0.5)
        margin = _clamp(m_ref * sh.margin_factor, -0.5, 0.6)
        w = wacc + sh.wacc
        roic_t = terminal_roic(ref.roic, w, sh.roic_edge_kept)
        roic_note = (
            f"mediano storico {ref.roic:.1%}, quota del vantaggio mantenuta {sh.roic_edge_kept:.0%}"
            if ref.roic is not None
            else "storico non disponibile: uguale al WACC"
        )
        rationale = (
            f"{name.value}: crescita {start:.1%} per {HIGH_GROWTH_YEARS} anni poi in calo "
            f"fino a {g_term:.1%} al decimo ({g_note}), margine EBIT {margin:.1%} "
            f"({m_note}), ricavi/capitale {s2c:.2f} ({s2c_note}), "
            f"WACC {w:.2%}, crescita terminale {g_term:.1%}, "
            f"ROIC terminale {roic_t:.1%} ({roic_note})"
        )
        out.append(
            Scenario(
                name=name,
                probability=PROBABILITIES[name],
                assumptions=DcfAssumptions(
                    revenue_growth=tuple(growth_path(start, g_term)),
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
