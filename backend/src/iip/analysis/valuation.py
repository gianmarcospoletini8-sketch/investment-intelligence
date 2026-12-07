"""Valutazione completa di un titolo con i soli dati noti a una data (ADR 0008).

Raccoglie dal database bilancio, prezzo, cambio, tasso privo di rischio e prezzi
dell'indice di riferimento; ogni valore diventa un Input con natura e fonte. Dove un
dato manca si usa un'ipotesi dichiarata e un avviso, mai un valore silenzioso.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime, timedelta
from statistics import median

from pydantic import BaseModel, ConfigDict

from iip.core.provenance import Nature
from iip.dal.models import CorporateActionKind, Fact, PriceBar
from iip.db.repository import Repository
from iip.engines.fundamentals.concepts import ALL_CONCEPTS, Item
from iip.engines.fundamentals.ratios import compute_ratios
from iip.engines.fundamentals.statements import FinancialHistory, build_history
from iip.engines.market import (
    RateConvention,
    aligned_weekly_returns,
    annual_effective,
    convert,
    split_adjusted_closes,
)
from iip.engines.valuation.bridge import base_from_statement, reference_metrics
from iip.engines.valuation.ddm import DdmResult, sustainable_growth, two_stage
from iip.engines.valuation.defaults import default_scenarios
from iip.engines.valuation.inputs import Input, assumption
from iip.engines.valuation.scenarios import (
    MarketImplied,
    ScenarioName,
    ScenarioResult,
    market_implied,
    run_scenarios,
    sensitivity,
)
from iip.engines.valuation.wacc import WaccInputs, WaccResult, beta_from_returns, compute_wacc

MODEL_NAME = "dcf_fcff"
MODEL_VERSION = "2"  # 2: 10 anni, pesi sugli anni recenti, ROIC terminale (ADR 0012)
DISCLAIMER = (
    "Strumento di ricerca. I valori derivano da ipotesi esplicite: non sono prezzi obiettivo "
    "ne' consulenza finanziaria."
)
# Fonte del tasso privo di rischio per valuta: (soggetto, grandezza, convenzione).
RISK_FREE = {
    "USD": ("FRED:DGS10", "DGS10", RateConvention.SEMIANNUAL_BOND_EQUIVALENT),
    "EUR": ("ECB:YC_AAA", "spot_10Y", RateConvention.CONTINUOUS),
}
PRICE_STALE_DAYS = 7
RATE_STALE_DAYS = 10
BETA_YEARS = 2
DEFAULT_BETA = 1.0
DEFAULT_TAX = 0.25
DEFAULT_SPREAD = 0.02
MAX_SPREAD = 0.15
DDM_YEARS = 5
DDM_GROWTH_CAP = 0.15


class ValuationRequest(BaseModel):
    model_config = ConfigDict(frozen=True)

    subject: str  # CIK o LEI dell'emittente
    instrument: str  # id del titolo nei prezzi
    benchmark: str | None = None  # id dell'indice (o ETF) per il beta
    as_of: datetime
    equity_risk_premium: float = 0.05
    price_sources: tuple[str, ...] = ()  # ordine di preferenza; vuoto = qualsiasi


class Sensitivity(BaseModel):
    model_config = ConfigDict(frozen=True)

    waccs: tuple[float, ...]
    growths: tuple[float, ...]
    grid: list[list[float | None]]


class ValuationReport(BaseModel):
    model_config = ConfigDict(frozen=True)

    request: ValuationRequest
    currency: str
    fiscal_year_end: str
    inputs: dict[str, Input]
    wacc: WaccResult
    scenarios: ScenarioResult
    implied_revenue_growth: float | None
    market_implied: MarketImplied | None = None
    sensitivity: Sensitivity
    ddm: DdmResult | None = None
    ddm_reason: str | None = None  # perche' il DDM non e' stato calcolato
    warnings: tuple[str, ...]
    disclaimer: str = DISCLAIMER
    calc_run_id: int | None = None


def _latest(facts: list[Fact]) -> Fact | None:
    return max(facts, key=lambda f: (f.period.end, f.provenance.known_at), default=None)


def _pick_source(bars: dict[str, list[PriceBar]], prefs: tuple[str, ...]) -> list[PriceBar]:
    for s in prefs:
        if bars.get(s):
            return bars[s]
    return bars[sorted(bars)[0]] if bars else []


class MarketContext:
    """Lettura as-of dei dati di mercato con avvisi e input etichettati raccolti."""

    def __init__(self, repo: Repository, req: ValuationRequest) -> None:
        self.repo, self.req = repo, req
        self.warnings: list[str] = []
        self.inputs: dict[str, Input] = {}

    def fx_rates(self, currencies: set[str]) -> dict[str, float]:
        out = {}
        for c in currencies - {"EUR"}:
            f = _latest(
                self.repo.subject_facts_as_of(f"FX:EUR/{c}", ["ecb_reference_rate"], self.req.as_of)
            )
            if f is None:
                raise ValueError(f"manca il cambio BCE EUR/{c} alla data")
            out[c] = float(f.value)
            self.inputs[f"cambio_EUR_{c}"] = Input(
                value=float(f.value),
                nature=f.provenance.nature,
                source=f"{f.provenance.source_id} {f.period.end}",
            )
        return out

    def price(
        self,
        currency: str,
        instrument: str | None = None,
        sources: tuple[str, ...] | None = None,
    ) -> tuple[Input, list[PriceBar]]:
        instrument = instrument or self.req.instrument
        d = self.req.as_of.date()
        bars = self.repo.bars_as_of(
            instrument, d - timedelta(days=366 * BETA_YEARS + 14), d, self.req.as_of
        )
        series = _pick_source(bars, self.req.price_sources if sources is None else sources)
        if not series:
            raise ValueError(f"nessun prezzo validato per {instrument} alla data")
        last = series[-1]
        if (d - last.trade_date).days > PRICE_STALE_DAYS:
            self.warnings.append(
                f"{instrument}: ultimo prezzo del {last.trade_date}, dato non recente"
            )
        value = float(last.close)
        source = f"{last.provenance.source_id} chiusura {last.trade_date} ({last.currency})"
        nature = last.provenance.nature
        if last.currency != currency:
            value = convert(
                value, last.currency, currency, self.fx_rates({last.currency, currency})
            )
            nature = Nature.DERIVED
            source += f" convertita in {currency} al cambio BCE"
        return Input(value=value, nature=nature, source=source), series

    def risk_free(self, currency: str) -> Input:
        if currency not in RISK_FREE:
            raise ValueError(f"nessuna fonte del tasso privo di rischio per {currency}")
        subject, metric, conv = RISK_FREE[currency]
        f = _latest(self.repo.subject_facts_as_of(subject, [metric], self.req.as_of))
        if f is None:
            raise ValueError(f"manca {subject} {metric} alla data: eseguire i job dei tassi")
        if (self.req.as_of.date() - f.period.end).days > RATE_STALE_DAYS:
            self.warnings.append(f"tasso privo di rischio del {f.period.end}: dato non recente")
        return Input(
            value=annual_effective(float(f.value), conv),
            nature=Nature.DERIVED,
            source=f"{f.provenance.source_ref or subject} del {f.period.end}",
            note=f"{f.value}% ({conv.value}) convertito in rendimento annuo effettivo",
        )

    def beta(self, stock: list[PriceBar]) -> Input:
        why = "indice di riferimento non indicato"
        if self.req.benchmark:
            d = self.req.as_of.date()
            start = d - timedelta(days=366 * BETA_YEARS)
            bench = _pick_source(
                self.repo.bars_as_of(self.req.benchmark, start, d, self.req.as_of),
                self.req.price_sources,
            )
            try:
                s = split_adjusted_closes(
                    [b for b in stock if b.trade_date >= start],
                    self.repo.actions_as_of(self.req.instrument, self.req.as_of),
                )
                m = split_adjusted_closes(
                    bench, self.repo.actions_as_of(self.req.benchmark, self.req.as_of)
                )
                est = beta_from_returns(*aligned_weekly_returns(s, m))
                return Input(
                    value=est.adjusted,
                    nature=Nature.DERIVED,
                    source=f"regressione settimanale {BETA_YEARS} anni su {self.req.benchmark}",
                    note=(
                        f"beta grezzo {est.raw:.3f}, rettificato Blume; R2 {est.r_squared:.2f}, "
                        f"{est.observations} settimane; rendimenti di prezzo senza dividendi"
                    ),
                )
            except ValueError as exc:
                why = str(exc)
        self.warnings.append(f"beta non stimato ({why}): usato {DEFAULT_BETA} come ipotesi")
        return assumption(DEFAULT_BETA, f"beta di mercato, perche' {why}")

    def dividends_ttm(self, currency: str, price_currency: str) -> Input | None:
        """Dividendi per azione con data di stacco negli ultimi 12 mesi (uno per data)."""
        d = self.req.as_of.date()
        by_date: dict[date, tuple[float, str]] = {}
        for a in self.repo.actions_as_of(self.req.instrument, self.req.as_of):
            if (
                a.kind is CorporateActionKind.CASH_DIVIDEND
                and d - timedelta(days=365) < a.ex_date <= d
            ):
                by_date.setdefault(a.ex_date, (float(a.value), a.currency or price_currency))
        if not by_date:
            return None
        total = 0.0
        for value, ccy in by_date.values():
            total += convert(
                value, ccy, currency, self.fx_rates({ccy, currency}) if ccy != currency else {}
            )
        return Input(
            value=total,
            nature=Nature.OBSERVED,
            source=f"dividendi con stacco negli ultimi 12 mesi ({len(by_date)} pagamenti)",
            note=f"in {currency}",
        )

    def cost_of_debt(self, history: FinancialHistory, rf: float) -> Input:
        y = history.years
        cur, prev = y[-1], (y[-2] if len(y) > 1 else None)
        interest, debt = cur.get(Item.INTEREST_EXPENSE), cur.get(Item.TOTAL_DEBT)
        prev_debt = prev.get(Item.TOTAL_DEBT) if prev else None
        if interest is not None and debt is not None and prev_debt is not None:
            avg = (debt + prev_debt) / 2
            if avg > 0:
                rate = float(interest / avg)
                if rf <= rate <= rf + MAX_SPREAD:
                    return Input(
                        value=rate,
                        nature=Nature.DERIVED,
                        source=f"bilancio FY{cur.fiscal_year_end}",
                        note="oneri finanziari / debito medio",
                    )
                self.warnings.append(
                    f"costo del debito implicito {rate:.2%} fuori da [rf, rf+15%]: non usato"
                )
        return assumption(rf + DEFAULT_SPREAD, f"tasso privo di rischio + {DEFAULT_SPREAD:.0%}")


def _ddm(
    ctx: MarketContext,
    history: FinancialHistory,
    currency: str,
    price_currency: str,
    ke: float,
    g_long: float,
) -> tuple[DdmResult | None, str | None]:
    """DDM a due stadi: primo stadio alla crescita sostenibile, poi crescita terminale."""
    stmt = history.years[-1]
    d0 = ctx.dividends_ttm(currency, price_currency)
    if d0 is None:
        paid, shares = stmt.get(Item.DIVIDENDS_PAID), stmt.get(Item.SHARES_DILUTED)
        if paid is not None and paid > 0 and shares:
            d0 = Input(
                value=float(paid / shares),
                nature=Nature.DERIVED,
                source=f"bilancio FY{stmt.fiscal_year_end}: dividendi pagati / azioni diluite",
            )
    if d0 is None:
        return None, "nessun dividendo negli ultimi 12 mesi ne' nell'ultimo bilancio"
    ratios = [r for r in compute_ratios(history) if r.value is not None]
    roes = [float(r.value) for r in ratios if r.name == "roe" and r.value is not None][-3:]
    pays = [float(r.value) for r in ratios if r.name == "payout_ratio" and r.value is not None][-3:]
    g_input: Input
    try:
        if not roes or not pays:
            raise ValueError("mancano ROE o payout storici")
        g = sustainable_growth(median(roes), median(pays))
        g_input = Input(
            value=max(0.0, min(DDM_GROWTH_CAP, g)),
            nature=Nature.DERIVED,
            source="crescita sostenibile: ROE mediano x (1 - payout mediano), ultimi 3 esercizi",
            note=f"valore grezzo {g:.2%}, limitato a 0-{DDM_GROWTH_CAP:.0%}",
        )
    except ValueError as exc:
        g_input = assumption(g_long, f"crescita sostenibile non calcolabile ({exc})")
    ctx.inputs["dividendo_per_azione"] = d0
    ctx.inputs["crescita_dividendi_primo_stadio"] = g_input
    try:
        return two_stage(d0.value, ke, g_input.value, DDM_YEARS, g_long), None
    except ValueError as exc:
        return None, str(exc)


def run_valuation(
    repo: Repository, req: ValuationRequest, now: Callable[[], datetime]
) -> ValuationReport:
    started = now()
    ctx = MarketContext(repo, req)
    facts = repo.subject_facts_as_of(req.subject, ALL_CONCEPTS, req.as_of)
    history = build_history(facts, req.subject, req.as_of)
    if not history.years or history.currency is None:
        raise ValueError(f"nessun bilancio noto per {req.subject} alla data")
    stmt = history.years[-1]
    ccy = history.currency
    ctx.warnings += list(history.warnings) + list(stmt.warnings)
    base = base_from_statement(stmt)
    price, series = ctx.price(ccy)
    rf = ctx.risk_free(ccy)
    beta = ctx.beta(series)
    ref = reference_metrics(history)
    tax = (
        Input(value=ref.tax_rate, nature=Nature.DERIVED, source="mediana storica dei bilanci")
        if ref.tax_rate is not None
        else assumption(DEFAULT_TAX, "aliquota storica non disponibile")
    )
    debt_lv = stmt.values.get(Item.TOTAL_DEBT)
    debt = (
        Input(
            value=float(debt_lv.value),
            nature=Nature.DERIVED,
            source=f"bilancio FY{stmt.fiscal_year_end}",
        )
        if debt_lv
        else assumption(0.0, "debito non presente nel bilancio")
    )
    market_cap = Input(
        value=price.value * base.shares.value,
        nature=Nature.DERIVED,
        source="prezzo x azioni diluite dell'ultimo bilancio",
    )
    inp = WaccInputs(
        risk_free=rf,
        equity_risk_premium=assumption(
            req.equity_risk_premium,
            "premio per il rischio azionario (ipotesi modificabile; riferimento: premio "
            "implicito mensile di A. Damodaran, NYU Stern)",
        ),
        beta=beta,
        pre_tax_cost_of_debt=ctx.cost_of_debt(history, rf.value),
        tax_rate=tax,
        market_cap=market_cap,
        debt=debt,
    )
    wacc = compute_wacc(inp)
    scen = default_scenarios(ref, wacc.wacc, rf.value, tax.value)
    result = run_scenarios(base, scen, price=price)
    base_a = next(s for s in scen if s.name is ScenarioName.BASE).assumptions
    w, g = base_a.wacc, base_a.terminal_growth
    waccs = tuple(round(w + d, 6) for d in (-0.01, -0.005, 0.0, 0.005, 0.01))
    growths = tuple(round(g + d, 6) for d in (-0.01, -0.005, 0.0, 0.005))
    ctx.inputs |= {
        "prezzo": price,
        "ricavi": base.revenue,
        "debito_netto": base.net_debt,
        "azioni": base.shares,
        "tasso_privo_di_rischio": rf,
        "beta": beta,
        "aliquota": tax,
        "capitalizzazione": market_cap,
    }
    ddm, ddm_reason = _ddm(ctx, history, ccy, series[-1].currency, wacc.cost_of_equity, g)
    mkt = market_implied(base, base_a, price.value)
    implied = mkt.revenue_growth
    if implied is None:
        ctx.warnings.append(
            "DCF inverso: nessuna crescita costante tra -50% e +100% spiega il prezzo "
            "con le altre ipotesi dello scenario base"
        )
    report = ValuationReport(
        request=req,
        currency=ccy,
        fiscal_year_end=stmt.fiscal_year_end.isoformat(),
        inputs=ctx.inputs,
        wacc=wacc,
        scenarios=result,
        implied_revenue_growth=implied,
        market_implied=mkt,
        ddm=ddm,
        ddm_reason=ddm_reason,
        sensitivity=Sensitivity(
            waccs=waccs, growths=growths, grid=sensitivity(base, base_a, waccs, growths)
        ),
        warnings=tuple(dict.fromkeys(ctx.warnings + list(wacc.warnings) + list(result.warnings))),
    )
    run_id = repo.save_calc_run(
        MODEL_NAME,
        MODEL_VERSION,
        params=req.model_dump(mode="json"),
        inputs={k: v.model_dump(mode="json") for k, v in ctx.inputs.items()},
        output=report.model_dump(mode="json"),
        started_at=started,
        finished_at=now(),
    )
    return report.model_copy(update={"calc_run_id": run_id})
