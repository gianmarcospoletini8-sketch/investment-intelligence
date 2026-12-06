"""DCF sui flussi di cassa operativi (FCFF), con valore terminale coerente con la crescita.

- Ricavi: crescono secondo il percorso ipotizzato anno per anno.
- EBIT = ricavi * margine; NOPAT = EBIT * (1 - aliquota).
- Reinvestimento = aumento dei ricavi / rapporto ricavi su capitale investito.
- FCFF = NOPAT - reinvestimento, scontato al WACC (convenzione di meta' anno opzionale).
- Valore terminale: FCFF dell'anno n+1 = NOPAT(n+1) * (1 - g / ROIC terminale), diviso per
  (WACC - g). Con ROIC terminale = WACC (predefinito) la crescita oltre l'orizzonte non
  crea valore: e' l'ipotesi prudente.
- Valore del capitale = valore d'impresa - debito netto - minoranze - eventuali altri debiti
  (es. leasing, se si sceglie di includerli).
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, model_validator

from iip.engines.valuation.inputs import Input

MIN_SPREAD = 0.005  # WACC - g minimo: sotto, il valore terminale esplode
LONG_RUN_GROWTH_CAP = 0.04
TERMINAL_SHARE_WARNING = 0.75


def linear_path(start: float, end: float, years: int) -> list[float]:
    """Percorso lineare da ``start`` (anno 1) a ``end`` (ultimo anno)."""
    if years < 1:
        raise ValueError("years deve essere almeno 1")
    if years == 1:
        return [end]
    step = (end - start) / (years - 1)
    return [start + step * i for i in range(years)]


class DcfBase(BaseModel):
    """Punto di partenza, dall'ultimo bilancio e dal mercato."""

    model_config = ConfigDict(frozen=True)

    currency: str
    revenue: Input  # ultimo esercizio
    net_debt: Input
    shares: Input  # azioni diluite
    minority_interest: Input | None = None
    other_claims: Input | None = None  # es. leasing, fondi pensione

    @model_validator(mode="after")
    def _check(self) -> DcfBase:
        if self.revenue.value <= 0:
            raise ValueError("ricavi non positivi: il DCF sui ricavi non e' applicabile")
        if self.shares.value <= 0:
            raise ValueError("numero di azioni non positivo")
        return self


class DcfAssumptions(BaseModel):
    model_config = ConfigDict(frozen=True)

    revenue_growth: tuple[float, ...]  # un valore per anno di previsione
    ebit_margin: tuple[float, ...]
    tax_rate: float
    sales_to_capital: float
    wacc: float
    terminal_growth: float
    terminal_roic: float | None = None  # predefinito: uguale al WACC
    mid_year: bool = True
    rationale: str = ""  # perche' queste ipotesi (resta nei risultati)

    @model_validator(mode="after")
    def _check(self) -> DcfAssumptions:
        n = len(self.revenue_growth)
        if not 1 <= n <= 15:
            raise ValueError("l'orizzonte esplicito deve essere tra 1 e 15 anni")
        if len(self.ebit_margin) != n:
            raise ValueError("revenue_growth ed ebit_margin devono avere la stessa lunghezza")
        if any(g <= -1 for g in self.revenue_growth):
            raise ValueError("crescita dei ricavi inferiore o uguale a -100%")
        if any(not -1 < m < 1 for m in self.ebit_margin):
            raise ValueError("margine EBIT fuori da (-100%, 100%)")
        if not 0 <= self.tax_rate < 1:
            raise ValueError("aliquota fuori da [0, 1)")
        if self.sales_to_capital <= 0:
            raise ValueError("sales_to_capital deve essere positivo")
        if self.wacc <= 0:
            raise ValueError("WACC non positivo")
        if self.wacc - self.terminal_growth < MIN_SPREAD:
            raise ValueError(
                "la crescita terminale deve essere inferiore al WACC di almeno 0,5 punti"
            )
        roic = self.roic
        if roic <= 0 or self.terminal_growth / roic >= 1:
            raise ValueError("ROIC terminale incompatibile con la crescita terminale")
        return self

    @property
    def years(self) -> int:
        return len(self.revenue_growth)

    @property
    def roic(self) -> float:
        return self.terminal_roic if self.terminal_roic is not None else self.wacc


class YearProjection(BaseModel):
    model_config = ConfigDict(frozen=True)

    year: int
    revenue: float
    growth: float
    ebit: float
    nopat: float
    reinvestment: float
    fcff: float
    discount_factor: float
    present_value: float


class DcfResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    currency: str
    projections: tuple[YearProjection, ...]
    pv_explicit: float
    terminal_value: float
    pv_terminal: float
    enterprise_value: float
    equity_value: float
    value_per_share: float
    terminal_share: float  # quota del valore d'impresa dovuta al valore terminale
    base: DcfBase
    assumptions: DcfAssumptions
    warnings: tuple[str, ...] = ()


def run_dcf(base: DcfBase, a: DcfAssumptions) -> DcfResult:
    rows: list[YearProjection] = []
    revenue = base.revenue.value
    for i, (g, m) in enumerate(zip(a.revenue_growth, a.ebit_margin, strict=True), start=1):
        new_rev = revenue * (1 + g)
        ebit = new_rev * m
        nopat = ebit * (1 - a.tax_rate) if ebit > 0 else ebit  # nessuno scudo su perdite
        reinvest = (new_rev - revenue) / a.sales_to_capital
        fcff = nopat - reinvest
        t = i - 0.5 if a.mid_year else float(i)
        df = (1 + a.wacc) ** -t
        rows.append(
            YearProjection(
                year=i,
                revenue=new_rev,
                growth=g,
                ebit=ebit,
                nopat=nopat,
                reinvestment=reinvest,
                fcff=fcff,
                discount_factor=df,
                present_value=fcff * df,
            )
        )
        revenue = new_rev
    last = rows[-1]
    g = a.terminal_growth
    nopat_next = revenue * (1 + g) * a.ebit_margin[-1] * (1 - a.tax_rate)
    fcff_next = nopat_next * (1 - g / a.roic)
    tv = fcff_next / (a.wacc - g)
    pv_tv = tv * (1 + a.wacc) ** -a.years
    pv_explicit = sum(r.present_value for r in rows)
    ev = pv_explicit + pv_tv
    claims = base.net_debt.value
    claims += base.minority_interest.value if base.minority_interest else 0.0
    claims += base.other_claims.value if base.other_claims else 0.0
    equity = ev - claims
    warnings = []
    share = pv_tv / ev if ev > 0 else float("nan")
    if ev <= 0:
        warnings.append("valore d'impresa non positivo con queste ipotesi")
    elif share > TERMINAL_SHARE_WARNING:
        warnings.append(f"il valore terminale pesa il {share:.0%} del valore d'impresa")
    if g > LONG_RUN_GROWTH_CAP:
        warnings.append(
            f"crescita terminale {g:.1%} oltre il {LONG_RUN_GROWTH_CAP:.0%} di lungo periodo"
        )
    if last.ebit <= 0:
        warnings.append("margine EBIT finale non positivo: valore terminale negativo")
    if equity <= 0:
        warnings.append("valore del capitale non positivo: debiti superiori al valore d'impresa")
    return DcfResult(
        currency=base.currency,
        projections=tuple(rows),
        pv_explicit=pv_explicit,
        terminal_value=tv,
        pv_terminal=pv_tv,
        enterprise_value=ev,
        equity_value=equity,
        value_per_share=equity / base.shares.value,
        terminal_share=share if ev > 0 else 0.0,
        base=base,
        assumptions=a,
        warnings=tuple(warnings),
    )
