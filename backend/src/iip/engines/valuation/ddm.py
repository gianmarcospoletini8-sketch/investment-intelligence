"""Modelli dei dividendi (DDM): Gordon, due stadi e modello H.

Adatti a societa' con dividendi stabili (banche, assicurazioni, utility). Valore per azione
= dividendi futuri scontati al costo del capitale proprio. La crescita di lungo periodo deve
restare almeno 0,5 punti sotto il costo del capitale; la crescita sostenibile
(ROE x quota di utili trattenuti) e' il riferimento per la crescita del primo stadio.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict

MIN_SPREAD = 0.005


class DdmResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    model: str
    d0: float
    cost_of_equity: float
    value_per_share: float
    pv_explicit: float
    pv_terminal: float
    assumptions: dict[str, float]
    warnings: tuple[str, ...] = ()


def _check(d0: float, ke: float, g: float) -> None:
    if d0 <= 0:
        raise ValueError("dividendo non positivo: il DDM non e' applicabile")
    if ke - g < MIN_SPREAD:
        raise ValueError("la crescita di lungo periodo deve essere inferiore al costo del capitale")


def sustainable_growth(roe: float, payout: float) -> float:
    """g = ROE x (1 - payout). Payout fuori da [0, 1] non da' una crescita significativa."""
    if not 0 <= payout <= 1:
        raise ValueError("payout fuori da [0, 1]")
    return roe * (1 - payout)


def gordon(d0: float, ke: float, g: float) -> DdmResult:
    _check(d0, ke, g)
    v = d0 * (1 + g) / (ke - g)
    return DdmResult(
        model="gordon",
        d0=d0,
        cost_of_equity=ke,
        value_per_share=v,
        pv_explicit=0.0,
        pv_terminal=v,
        assumptions={"g": g},
        warnings=_warn(g),
    )


def two_stage(d0: float, ke: float, g_high: float, years: int, g_long: float) -> DdmResult:
    _check(d0, ke, g_long)
    if not 1 <= years <= 20:
        raise ValueError("il primo stadio deve durare tra 1 e 20 anni")
    pv, d = 0.0, d0
    for t in range(1, years + 1):
        d *= 1 + g_high
        pv += d / (1 + ke) ** t
    tv = d * (1 + g_long) / (ke - g_long)
    pv_tv = tv / (1 + ke) ** years
    warnings = list(_warn(g_long))
    if g_high > 0.20:
        warnings.append(f"crescita del primo stadio {g_high:.1%} molto elevata")
    return DdmResult(
        model="two_stage",
        d0=d0,
        cost_of_equity=ke,
        value_per_share=pv + pv_tv,
        pv_explicit=pv,
        pv_terminal=pv_tv,
        assumptions={"g_high": g_high, "years": years, "g_long": g_long},
        warnings=tuple(warnings),
    )


def h_model(d0: float, ke: float, g_short: float, g_long: float, half_life: float) -> DdmResult:
    """Crescita che scende linearmente da g_short a g_long in 2H anni (Fuller e Hsia)."""
    _check(d0, ke, g_long)
    if half_life <= 0:
        raise ValueError("half_life deve essere positivo")
    v = d0 * ((1 + g_long) + half_life * (g_short - g_long)) / (ke - g_long)
    return DdmResult(
        model="h_model",
        d0=d0,
        cost_of_equity=ke,
        value_per_share=v,
        pv_explicit=0.0,
        pv_terminal=v,
        assumptions={"g_short": g_short, "g_long": g_long, "half_life": half_life},
        warnings=_warn(g_long),
    )


def _warn(g: float) -> tuple[str, ...]:
    return (f"crescita di lungo periodo {g:.1%} oltre il 4%",) if g > 0.04 else ()
