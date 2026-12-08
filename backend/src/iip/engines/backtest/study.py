"""Uno studio di backtest completo: prove, walk-forward, cassaforte, significativita'.

Il periodo si divide in due parti per numero di sedute:

- sviluppo (i primi ``1 - cassaforte``): tutte le configurazioni della griglia sono
  simulate qui. Il walk-forward sceglie a ogni finestra la configurazione migliore sul
  passato (finestra di stima crescente) e la prova sul periodo successivo, dopo una pausa
  (embargo) pari a un periodo di ribilanciamento, cioe' l'orizzonte di detenzione: i
  rendimenti di stima e di prova non si sovrappongono. I rendimenti di prova concatenati
  sono il risultato fuori campione dello sviluppo.
- cassaforte (l'ultimo ``cassaforte``): resta chiusa finche' non la si chiede
  esplicitamente; si apre con la sola configurazione finale (la migliore sull'intero
  sviluppo), con un portafoglio nuovo. Il registro delle aperture e' tenuto da chi chiama
  (``analysis.backtest`` in ``calc_run``).

La configurazione finale riporta lo Sharpe deflazionato per il numero di prove e, con
almeno due configurazioni, la probabilita' di sovradattamento (CSCV).
"""

from __future__ import annotations

import itertools
import math
import re
from collections.abc import Sequence
from datetime import date, timedelta
from typing import Any

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from iip.engines.backtest.costs import CostModel
from iip.engines.backtest.data import OFFICIAL_EVENTS, BacktestData, ViewFactory
from iip.engines.backtest.engine import (
    Execution,
    Realized,
    Rebalance,
    SimConfig,
    SimResult,
    realized_moves,
    rebalance_dates,
    simulate,
)
from iip.engines.backtest.overfit import (
    CSCV_BLOCKS,
    DeflatedSharpe,
    Pbo,
    deflated_sharpe,
    pbo_cscv,
    per_period_sharpe,
)
from iip.engines.backtest.strategies import STRATEGIES
from iip.engines.quant.stats import MIN_OBS, TRADING_DAYS, ReturnStats, max_drawdown, return_stats

MAX_CONFIGS = 200
ITALIAN_CAPITAL_GAINS_TAX = 0.26
EXIT_SENSITIVITY = (0.0, -1.0)
EMBARGO_DAYS = {Rebalance.WEEKLY: 7, Rebalance.MONTHLY: 31, Rebalance.QUARTERLY: 92}


class WalkForward(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    mesi_stima: int = Field(36, ge=6, le=240)
    mesi_prova: int = Field(12, ge=1, le=60)


class StudySpec(BaseModel):
    """Il file ``strategia.json`` (esempio in config/backtest_esempio.json)."""

    model_config = ConfigDict(extra="forbid", frozen=True, populate_by_name=True)

    nota: str | None = Field(None, alias="_nota")  # commento libero nel file
    nome: str = Field(min_length=1, max_length=80)
    strategia: str
    parametri: dict[str, float] = Field(default_factory=dict)
    griglia: dict[str, list[float]] = Field(default_factory=dict)
    universo: list[str] | None = None
    benchmark: str | None = None
    dal: date
    al: date | None = None
    ribilanciamento: Rebalance = Rebalance.MONTHLY
    esecuzione: Execution = Execution.OPEN
    capitale_iniziale_eur: float = Field(10_000.0, ge=100)
    costi: CostModel = Field(default_factory=CostModel)
    tasse_plusvalenze: bool = False
    rendimento_uscita: float = Field(-0.30, ge=-1, le=0.5)
    walk_forward: WalkForward = Field(default_factory=WalkForward)
    cassaforte: float = Field(0.2, ge=0.0, le=0.5)
    soglia_minima_ordine: float = Field(0.01, ge=0, le=0.2)

    @field_validator("nome")
    @classmethod
    def _name(cls, v: str) -> str:
        if not re.fullmatch(r"[\w .\-]+", v):
            raise ValueError("nome: solo lettere, cifre, spazi, punto, trattino e trattino basso")
        return v

    @field_validator("strategia")
    @classmethod
    def _strategy(cls, v: str) -> str:
        if v not in STRATEGIES:
            raise ValueError(f"strategia sconosciuta: {v!r}; disponibili: {sorted(STRATEGIES)}")
        return v

    @model_validator(mode="after")
    def _dates(self) -> StudySpec:
        if self.ribilanciamento is Rebalance.NONE:
            raise ValueError(
                "ribilanciamento 'nessuno' non ammesso nel backtest: usare la strategia "
                "'compra_e_tieni'"
            )
        if self.al is not None and self.al <= self.dal:
            raise ValueError("'al' deve essere successiva a 'dal'")
        overlap = set(self.parametri) & set(self.griglia)
        if overlap:
            raise ValueError(f"parametri sia fissi sia in griglia: {sorted(overlap)}")
        configs(self)  # valida subito ogni combinazione
        return self

    def cost_model(self) -> CostModel:
        if self.tasse_plusvalenze and self.costi.capital_gains_tax is None:
            return self.costi.model_copy(update={"capital_gains_tax": ITALIAN_CAPITAL_GAINS_TAX})
        return self.costi


def configs(spec: StudySpec) -> list[dict[str, float]]:
    """Tutte le combinazioni della griglia, validate dalla strategia."""
    strat = STRATEGIES[spec.strategia]
    keys = sorted(spec.griglia)
    combos = list(itertools.product(*(spec.griglia[k] for k in keys))) if keys else [()]
    if len(combos) > MAX_CONFIGS:
        raise ValueError(f"{len(combos)} configurazioni: il massimo e' {MAX_CONFIGS}")
    out = []
    seen = set()
    for c in combos:
        p = strat.resolve({**spec.parametri, **dict(zip(keys, c, strict=True))})
        key = tuple(sorted(p.items()))
        if key not in seen:
            seen.add(key)
            out.append(p)
    return out


class RunSummary(BaseModel):
    model_config = ConfigDict(frozen=True)

    params: dict[str, float]
    start: date
    end: date
    annual_return: float | None
    annual_volatility: float | None
    sharpe_annual: float | None  # su rendimento assoluto (senza tasso privo di rischio)
    max_drawdown: float | None
    turnover_annual: float
    costs_eur: float
    taxes_eur: float
    final_value_eur: float
    rebalances: int


class Window(BaseModel):
    model_config = ConfigDict(frozen=True)

    train_start: date
    train_end: date
    test_start: date
    test_end: date
    chosen: dict[str, float]
    train_sharpe_annual: float
    test_return: float


class Coverage(BaseModel):
    model_config = ConfigDict(frozen=True)

    avg_universe: float
    avg_selected: float
    deduced_share: float  # quota dell'universo senza eventi di quotazione (dedotta dai prezzi)
    instruments_without_listing: list[str]
    listing_events_official: int
    listing_events_deduced: int
    exits: list[dict[str, object]]
    unfilled_orders: int
    executed_at_close: int  # ordini eseguiti alla chiusura per apertura mancante
    stale_fx_days: int


class Period(BaseModel):
    model_config = ConfigDict(frozen=True)

    summary: RunSummary
    stats: ReturnStats | None
    stats_reason: str | None = None
    nav: list[tuple[date, float]]
    benchmark: RunSummary | None = None
    benchmark_nav: list[tuple[date, float]] = Field(default_factory=list)


class StudyResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    name: str
    strategy: str
    configs: list[RunSummary]
    final_params: dict[str, float]
    development: Period  # configurazione finale sull'intero sviluppo
    walk_forward: list[Window]
    walk_forward_oos: Period | None
    deflated: DeflatedSharpe
    pbo: Pbo | None
    pbo_reason: str | None
    vault_start: date | None
    vault_end: date | None
    vault: Period | None
    exit_sensitivity: dict[str, float | None]
    coverage: Coverage
    warnings: list[str]


def calendar_years(start: date, end: date) -> float:
    """Anni di calendario tra due date (365,25 giorni). I rendimenti annui si annualizzano
    sul tempo trascorso, non sul numero di sedute: con titoli di piu' borse il calendario
    comune ha piu' di 252 sedute l'anno (festivi diversi)."""
    return (end - start).days / 365.25


def summarize(params: dict[str, float], sim: SimResult, freq: Rebalance) -> RunSummary:
    """Numeri principali di una simulazione (usato anche dai portafogli, Fase 4)."""
    rets = sim.returns()
    r = np.array([x for _, x in rets])
    ok = len(r) >= 2
    years = calendar_years(sim.dates[0], sim.dates[-1])
    total = float(np.prod(1 + r)) if ok else sim.nav[-1] / sim.nav[0]  # al netto dei versamenti
    sd = float(np.std(np.log1p(r), ddof=1)) if ok else 0.0
    return RunSummary(
        params={k: v for k, v in params.items() if not k.startswith("_")},
        start=sim.dates[0],
        end=sim.dates[-1],
        annual_return=total ** (1 / years) - 1 if ok and years > 0 and total > 0 else None,
        annual_volatility=sd * math.sqrt(TRADING_DAYS) if ok else None,
        sharpe_annual=per_period_sharpe(r) * math.sqrt(TRADING_DAYS) if ok else None,
        max_drawdown=max_drawdown([d for d, _ in rets], r).depth if ok else None,
        turnover_annual=sim.turnover_annual(freq),
        costs_eur=sim.commission + sim.spread + sim.ftt,
        taxes_eur=sim.taxes,
        final_value_eur=sim.nav[-1],
        rebalances=len(sim.rebalances),
    )


def _cash_rf(data: BacktestData, days: list[date]) -> list[float] | None:
    if not data.cash_rate:
        return None
    rates = sorted(data.cash_rate)
    out = []
    j = -1
    for d in days:
        while j + 1 < len(rates) and rates[j + 1][0] <= d:
            j += 1
        if j < 0 or (d - rates[j][0]).days > 10:
            return None
        out.append(rates[j][1])
    return out


def period_stats(
    data: BacktestData, rets: list[tuple[date, float]]
) -> tuple[ReturnStats | None, str | None]:
    if len(rets) < MIN_OBS:
        return None, f"{len(rets)} rendimenti giornalieri: ne servono almeno {MIN_OBS}"
    if float(np.std([x for _, x in rets])) == 0.0:
        return None, "rendimenti giornalieri tutti uguali: statistiche non definite"
    days = [d for d, _ in rets]
    rf = _cash_rf(data, days)
    label = "tasso a breve in euro (liquidita' del backtest)" if rf else ""
    return return_stats(days, [x for _, x in rets], rf, label), None


def nav_index(sim: SimResult) -> list[tuple[date, float]]:
    """Indice di valore ponderato nel tempo (base 1): senza versamenti coincide con
    patrimonio / patrimonio iniziale."""
    out = [(sim.dates[0], 1.0)]
    level = 1.0
    for d, r in sim.returns():
        level *= 1 + r
        out.append((d, level))
    return out


def _add_months(d: date, months: int) -> date:
    y, m = divmod(d.month - 1 + months, 12)
    year, month = d.year + y, m + 1
    for day in (d.day, 30, 29, 28):
        try:
            return date(year, month, day)
        except ValueError:
            continue
    raise ValueError("data non valida")


def _why_not_bought(
    factory: ViewFactory, inst: str, cfg: SimConfig, calendar: Sequence[date]
) -> str:
    """Motivo per cui il benchmark non e' mai stato comprato, alla prima data utile."""
    days = [d for d in calendar if cfg.start <= d <= cfg.end]
    dates = rebalance_dates(days, cfg.rebalance)
    if not dates:
        return "nessuna data di ribilanciamento"
    view = factory.view(dates[0])
    if inst not in view.universe:
        return f"non nell'universo al {dates[0]} (nessun prezzo noto o uscita dal listino)"
    if view.series(inst) is None:
        return f"serie dei prezzi non valida al {dates[0]}: {view.errors.get(inst, '?')}"
    ccy = view.currency(inst)
    if view.eur_per_unit(ccy) is None:
        return f"cambio EUR/{ccy} non noto al {dates[0]}"
    return f"nessun ordine eseguibile dal {dates[0]}"


def run_study(
    data: BacktestData,
    spec: StudySpec,
    universe: list[str],
    open_vault: bool = False,
    previous_trials: int = 0,
) -> StudyResult:
    """Esegue lo studio. ``previous_trials``: prove gia' registrate per lo stesso studio."""
    strat = STRATEGIES[spec.strategia]
    grid = configs(spec)
    end = spec.al or data.data_as_of.date()
    calendar = data.calendar(spec.dal, end)
    if len(calendar) < 2 * MIN_OBS:
        raise ValueError(f"{len(calendar)} sedute nel periodo: troppo poche per un backtest")
    cut = len(calendar) - int(round(len(calendar) * spec.cassaforte))
    dev_days, vault_days = calendar[:cut], calendar[cut:]
    window = max(strat.lookback_days(p) for p in grid) + 30
    missing = [u for u in universe if u not in data.instruments]
    if missing:
        raise ValueError(f"titoli senza dati di prezzo: {missing}")
    factory = ViewFactory(data, window, universe)
    needed = set(universe) | ({spec.benchmark} if spec.benchmark else set())
    realized: dict[str, Realized] = {k: realized_moves(data.instruments[k], data) for k in needed}
    base = SimConfig(
        start=dev_days[0],
        end=dev_days[-1],
        rebalance=spec.ribilanciamento,
        execution=spec.esecuzione,
        capital_eur=spec.capitale_iniziale_eur,
        costs=spec.cost_model(),
        exit_return=spec.rendimento_uscita,
        min_trade_share=spec.soglia_minima_ordine,
    )
    warnings: list[str] = []
    sims = [simulate(data, factory, realized, strat, p, base, calendar) for p in grid]
    summaries = [summarize(p, s, spec.ribilanciamento) for p, s in zip(grid, sims, strict=True)]
    matrix = np.array([[x for _, x in s.returns()] for s in sims]).T  # giorni x configurazioni
    dev_ret_days = [d for d, _ in sims[0].returns()]
    trial_sr = np.array([per_period_sharpe(matrix[:, j]) for j in range(matrix.shape[1])])
    best = int(np.argmax(trial_sr))
    final = grid[best]
    final_sim = sims[best]

    # benchmark comprato e tenuto, stessi costi
    bench_factory = ViewFactory(data, 30, [spec.benchmark]) if spec.benchmark else None

    bench_never: list[str] = []

    def bench(cfg: SimConfig) -> tuple[RunSummary | None, list[tuple[date, float]]]:
        if bench_factory is None or spec.benchmark is None:
            return None, []
        bs = simulate(
            data, bench_factory, realized, STRATEGIES["compra_e_tieni"], {}, cfg, calendar
        )
        if not any(r.turnover > 0 for r in bs.rebalances):
            bench_never.append(_why_not_bought(bench_factory, spec.benchmark, cfg, calendar))
            return None, []
        return summarize({}, bs, cfg.rebalance), nav_index(bs)

    b_sum, b_nav = bench(base)
    if bench_never:
        warnings.append(
            f"benchmark {spec.benchmark} mai comprato ({bench_never[0]}): confronto non disponibile"
        )
    if spec.benchmark:
        first_bar = min(b.trade_date for b in data.instruments[spec.benchmark].bars)
        if first_bar > dev_days[0]:
            warnings.append(
                f"benchmark {spec.benchmark} con prezzi solo dal {first_bar}: fino ad allora "
                "e' liquidita', il confronto e' falsato"
            )
    dev_stats, dev_reason = period_stats(data, final_sim.returns())
    development = Period(
        summary=summaries[best],
        stats=dev_stats,
        stats_reason=dev_reason,
        nav=nav_index(final_sim),
        benchmark=b_sum,
        benchmark_nav=b_nav,
    )

    # walk-forward
    windows: list[Window] = []
    oos: list[tuple[date, float]] = []
    embargo = timedelta(days=EMBARGO_DAYS[spec.ribilanciamento])
    wf = spec.walk_forward
    train_end = _add_months(dev_days[0], wf.mesi_stima)
    idx = {d: i for i, d in enumerate(dev_ret_days)}
    while True:
        test_start = train_end + embargo
        test_end = _add_months(test_start, wf.mesi_prova)
        if test_start > dev_days[-1]:
            break
        tr = [idx[d] for d in dev_ret_days if d <= train_end]
        te = [idx[d] for d in dev_ret_days if test_start <= d < test_end]
        if len(tr) < MIN_OBS or not te:
            break
        srs = [per_period_sharpe(matrix[tr, j]) for j in range(matrix.shape[1])]
        j = int(np.argmax(srs))
        seg = matrix[te, j]
        oos += [(dev_ret_days[i], float(matrix[i, j])) for i in te]
        windows.append(
            Window(
                train_start=dev_days[0],
                train_end=train_end,
                test_start=dev_ret_days[te[0]],
                test_end=dev_ret_days[te[-1]],
                chosen={k: v for k, v in grid[j].items()},
                train_sharpe_annual=srs[j] * math.sqrt(TRADING_DAYS),
                test_return=float(np.prod(1 + seg) - 1),
            )
        )
        train_end = _add_months(train_end, wf.mesi_prova)
    wf_period = None
    if windows:
        levels = np.cumprod([1 + x for _, x in oos])
        nav = [(d, float(v)) for (d, _), v in zip(oos, levels, strict=True)]
        st, reason = period_stats(data, oos)
        r = np.array([x for _, x in oos])
        # la base e' la seduta prima del primo rendimento: si aggiunge un intervallo medio
        years = calendar_years(oos[0][0], oos[-1][0]) * len(r) / max(len(r) - 1, 1)
        wf_period = Period(
            summary=RunSummary(
                params={},
                start=oos[0][0],
                end=oos[-1][0],
                annual_return=float(levels[-1]) ** (1 / years) - 1 if years > 0 else None,
                annual_volatility=float(np.std(np.log1p(r), ddof=1)) * math.sqrt(TRADING_DAYS),
                sharpe_annual=per_period_sharpe(r) * math.sqrt(TRADING_DAYS),
                max_drawdown=max_drawdown([d for d, _ in oos], r).depth,
                turnover_annual=0.0,
                costs_eur=0.0,
                taxes_eur=0.0,
                final_value_eur=float(levels[-1]) * spec.capitale_iniziale_eur,
                rebalances=0,
            ),
            stats=st,
            stats_reason=reason,
            nav=nav,
        )
        warnings.append(
            "walk-forward: rendimenti di prova delle configurazioni scelte concatenati; il "
            "costo di passare da una configurazione all'altra non e' simulato"
        )
    else:
        warnings.append(
            f"periodo di sviluppo troppo corto per il walk-forward ({wf.mesi_stima} mesi di "
            f"stima + {wf.mesi_prova} di prova)"
        )
    if len(grid) == 1:
        warnings.append("una sola configurazione: il walk-forward non sceglie nulla")

    deflated = deflated_sharpe(matrix[:, best], trial_sr, total_trials=previous_trials + len(grid))
    pbo, pbo_reason = None, None
    if len(grid) < 2:
        pbo_reason = "serve una griglia con almeno 2 configurazioni"
    elif matrix.shape[0] < 2 * CSCV_BLOCKS * 4:
        pbo_reason = "troppi pochi giorni per dividere il periodo in 16 blocchi"
    else:
        # configurazioni con rendimenti identici (es. 2 o 3 titoli con un universo di 2) sono
        # una sola prova per la PBO
        _, keep = np.unique(matrix, axis=1, return_index=True)
        distinct = matrix[:, sorted(keep)]
        if distinct.shape[1] < len(grid):
            warnings.append(
                f"{len(grid) - distinct.shape[1]} configurazioni con risultati identici ad "
                "altre: nella probabilita' di sovradattamento contano una volta sola"
            )
        if distinct.shape[1] < 2:
            pbo_reason = "tutte le configurazioni danno lo stesso risultato"
        else:
            pbo = pbo_cscv(distinct)

    # cassaforte
    vault = None
    v_start = vault_days[0] if vault_days else None
    v_end = vault_days[-1] if vault_days else None
    if open_vault:
        if len(vault_days) < 2:
            raise ValueError("cassaforte vuota: impostare 'cassaforte' > 0")
        vcfg = SimConfig(**{**base.__dict__, "start": vault_days[0], "end": vault_days[-1]})
        vs = simulate(data, factory, realized, strat, final, vcfg, calendar)
        st, reason = period_stats(data, vs.returns())
        vb, vb_nav = bench(vcfg)
        vault = Period(
            summary=summarize(final, vs, spec.ribilanciamento),
            stats=st,
            stats_reason=reason,
            nav=nav_index(vs),
            benchmark=vb,
            benchmark_nav=vb_nav,
        )

    # sensitivita' al rendimento di uscita
    sens: dict[str, float | None] = {}
    if final_sim.exits:
        for er in EXIT_SENSITIVITY:
            alt = SimConfig(**{**base.__dict__, "exit_return": er})
            s = simulate(data, factory, realized, strat, final, alt, calendar)
            sens[f"{er:+.0%}"] = summarize(final, s, spec.ribilanciamento).annual_return

    events = [e for k in universe for e in data.instruments[k].listing]
    reb = final_sim.rebalances
    avg_u = sum(r.universe for r in reb) / len(reb) if reb else 0.0
    coverage = Coverage(
        avg_universe=avg_u,
        avg_selected=sum(r.selected for r in reb) / len(reb) if reb else 0.0,
        deduced_share=(sum(r.deduced for r in reb) / sum(r.universe for r in reb))
        if reb and sum(r.universe for r in reb)
        else 0.0,
        instruments_without_listing=sorted(k for k in universe if not data.instruments[k].listing),
        listing_events_official=sum(1 for e in events if e.event_type in OFFICIAL_EVENTS),
        listing_events_deduced=sum(1 for e in events if e.event_type not in OFFICIAL_EVENTS),
        exits=final_sim.exits,
        unfilled_orders=final_sim.unfilled,
        executed_at_close=final_sim.exec_at_close,
        stale_fx_days=final_sim.stale_fx_days,
    )
    if coverage.exits:
        warnings.append(
            f"{len(coverage.exits)} uscite dal listino con rendimento di uscita ipotizzato "
            f"{spec.rendimento_uscita:+.0%} (Shumway 1997); sensitivita' riportata"
        )
    warnings += final_sim.warnings
    return StudyResult(
        name=spec.nome,
        strategy=spec.strategia,
        configs=summaries,
        final_params=final,
        development=development,
        walk_forward=windows,
        walk_forward_oos=wf_period,
        deflated=deflated,
        pbo=pbo,
        pbo_reason=pbo_reason,
        vault_start=v_start,
        vault_end=v_end,
        vault=vault,
        exit_sensitivity=sens,
        coverage=coverage,
        warnings=warnings,
    )


def spec_from_json(obj: dict[str, Any]) -> StudySpec:
    return StudySpec.model_validate(obj)
