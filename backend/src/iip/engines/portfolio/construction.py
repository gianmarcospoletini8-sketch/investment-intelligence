"""Proposte di pesi per i titoli del portafoglio (Fase 4.4, ADR 0023).

Per gli stessi titoli del portafoglio si calcolano i pesi di ogni metodo
(``engines.construction.optimize``) con la covarianza Ledoit-Wolf dei rendimenti
giornalieri in euro delle ultime ``finestra_sedute`` sedute (stessa matrice dell'ADR 0021).
Per ogni proposta, accanto al portafoglio attuale:

- volatilita' annua attesa (covarianza ridotta), VaR ed ES storici a 1 giorno sulla
  stessa finestra, numero effettivo di titoli, quota di rischio del titolo piu' rischioso;
- **incertezza dei pesi**: intervallo 5-95% ricalcolando i pesi su ``campioni``
  ricampionamenti a blocchi della finestra (bootstrap stazionario, blocchi medi di
  ``blocco`` sedute): un peso con un intervallo largo dipende dal caso;
- **costo del passaggio** dai pesi attuali: rotazione (meta' della somma degli scarti,
  liquidita' compresa), costi di negoziazione stimati con il modello del portafoglio e, se
  attiva l'imposta sulle plusvalenze, l'imposta sulle vendite in guadagno.

Mai un ordine: sono proposte da confrontare. Rendimenti attesi solo se scritti dall'utente
(``rendimenti_attesi``), e allora si aggiunge il massimo Sharpe.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from datetime import date

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, field_validator

from iip.engines.backtest.costs import CostModel, trade_cost
from iip.engines.backtest.data import BacktestData, MarketView
from iip.engines.construction.covariance import ledoit_wolf
from iip.engines.construction.optimize import (
    Arr,
    Constraints,
    equal_weight,
    herfindahl,
    inverse_volatility,
    max_sharpe,
    min_variance,
    risk_parity,
    risk_shares,
)
from iip.engines.portfolio.risk import TRADING_DAYS, return_matrix
from iip.engines.quant.stats import stationary_bootstrap_indices
from iip.engines.risk.measures import historical_var_es

METHODS: dict[str, str] = {
    "pesi_uguali": "Pesi uguali",
    "inverso_volatilita": "Inverso della volatilita'",
    "varianza_minima": "Varianza minima",
    "parita_rischio": "Parita' di rischio",
    "massimo_sharpe": "Massimo Sharpe (rendimenti dichiarati)",
}
MIN_DAYS = 250
RECENT_DAYS = 7  # un titolo senza prezzi da piu' giorni non e' negoziabile
SEED = 20261208  # ricampionamenti riproducibili


class ConstructionSpec(BaseModel):
    """Blocco ``costruzione`` del file del portafoglio (tutto facoltativo)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    metodi: list[str] = Field(
        default_factory=lambda: [
            "pesi_uguali",
            "inverso_volatilita",
            "varianza_minima",
            "parita_rischio",
        ]
    )
    limite_titolo: float = Field(0.10, gt=0, le=1)
    limite_settore: float = Field(0.30, gt=0, le=1)
    finestra_sedute: int = Field(504, ge=MIN_DAYS, le=2520)
    # Rendimenti annui attesi in euro, per titolo: solo ipotesi scritte (es. dalla
    # valutazione). Se presenti per tutti i titoli si aggiunge il massimo Sharpe.
    rendimenti_attesi: dict[str, float] | None = None
    tasso_privo_di_rischio: float = Field(0.02, ge=-0.05, le=0.2)
    campioni: int = Field(100, ge=0, le=2000)
    blocco: int = Field(21, ge=1, le=252)

    @field_validator("metodi")
    @classmethod
    def _methods(cls, v: list[str]) -> list[str]:
        bad = [m for m in v if m not in METHODS]
        if bad:
            raise ValueError(f"metodi sconosciuti: {bad}; disponibili: {list(METHODS)}")
        return v

    @field_validator("rendimenti_attesi")
    @classmethod
    def _mu(cls, v: dict[str, float] | None) -> dict[str, float] | None:
        if v is not None and any(not -0.5 <= x <= 1 for x in v.values()):
            raise ValueError("rendimenti_attesi: valori annui tra -0.5 e 1 (es. 0.07 = 7%)")
        return v


class ProposedWeight(BaseModel):
    model_config = ConfigDict(frozen=True)

    instrument: str
    sector: str | None
    weight: float
    low: float | None  # 5% dei ricampionamenti
    high: float | None  # 95%
    current: float  # peso attuale sul patrimonio
    risk_share: float


class Proposal(BaseModel):
    model_config = ConfigDict(frozen=True)

    method: str  # "attuale" per il portafoglio di oggi
    label: str
    weights: list[ProposedWeight]
    cash: float
    volatility_annual: float
    var: float
    es: float
    effective_positions: float
    top_risk: tuple[str, float]
    turnover: float | None = None
    trading_cost_eur: float | None = None
    tax_eur: float | None = None
    expected_return: float | None = None
    sharpe: float | None = None


class ConstructionReport(BaseModel):
    model_config = ConfigDict(frozen=True)

    start: date
    end: date
    observations: int
    shrinkage: float  # intensita' Ledoit-Wolf (0 = campionaria, 1 = bersaglio)
    level: float
    title_limit: float
    sector_limit: float
    samples: int
    proposals: list[Proposal]
    failures: dict[str, str]
    notes: list[str]


def _pc(x: float) -> str:
    return f"{x:.1%}".replace(".", ",")


def _weights_for(method: str, cov: Arr, cons: Constraints, mu: Arr | None, rf: float) -> Arr:
    if method == "pesi_uguali":
        return equal_weight(cons)
    if method == "inverso_volatilita":
        return inverse_volatility(cov, cons)
    if method == "varianza_minima":
        return min_variance(cov, cons)
    if method == "parita_rischio":
        return risk_parity(cov, cons)
    if method == "massimo_sharpe":
        if mu is None:
            raise ValueError("servono 'rendimenti_attesi' per tutti i titoli")
        return max_sharpe(cov, mu, rf, cons)
    raise ValueError(f"metodo sconosciuto: {method}")


def _constraints(
    names: Sequence[str], sectors: Mapping[str, str | None], spec: ConstructionSpec
) -> tuple[Constraints, float, float, list[str]]:
    notes: list[str] = []
    n = len(names)
    title = spec.limite_titolo
    if title * n < 1 - 1e-9:
        title = 1 / n
        notes.append(
            f"con {n} titoli il limite per titolo del {spec.limite_titolo:.0%} non permette di "
            f"investire tutto: usato {_pc(title)}"
        )
    by_sector: dict[str, list[int]] = {}
    for i, k in enumerate(names):
        s = sectors.get(k)
        if s:
            by_sector.setdefault(s, [])
            by_sector[s].append(i)
    sector = spec.limite_settore
    unsectored = sum(1 for k in names if not sectors.get(k))
    if by_sector and not unsectored:
        need = 1 / len(by_sector)
        if sector < need - 1e-9:
            notes.append(
                f"con {len(by_sector)} settori il limite per settore del "
                f"{spec.limite_settore:.0%} non permette di investire tutto: usato {_pc(need)}"
            )
            sector = need
    if title * n < 1.5:
        notes.append(
            f"con {n} titoli e un massimo del {_pc(title)} ciascuno i limiti lasciano poco "
            "spazio: i metodi danno pesi simili (alzare 'limite_titolo' per confrontarli)"
        )
    groups = [(idx, sector) for idx in by_sector.values()]
    caps = np.full(n, title)
    cons = Constraints(caps=caps, groups=groups)
    try:
        cons.check()
    except ValueError:
        # settori con pochi titoli: si alza il limite per titolo fino a renderlo possibile
        for t in np.arange(title, 1.0001, 0.01):
            c2 = Constraints(caps=np.full(n, float(t)), groups=groups)
            try:
                c2.check()
            except ValueError:
                continue
            notes.append(
                "con questi titoli e settori il limite per titolo e' stato alzato al "
                f"{t:.0%} per poter investire tutto"
            )
            title, cons = float(t), c2
            break
        cons.check()
    return cons, title, sector, notes


def _recent(data: BacktestData, inst: str, end: date) -> bool:
    bars = data.instruments[inst].bars
    last = max((b.trade_date for b in bars if b.trade_date <= end), default=None)
    return last is not None and (end - last).days <= RECENT_DAYS


def _switch_cost(
    names: Sequence[str],
    w_new: Arr,
    current: Mapping[str, float],
    cash: float,
    nav: float,
    model: CostModel,
    view: MarketView | None,
    data: BacktestData,
    end: date,
    gains: Mapping[str, tuple[float, float]],
    tax_rate: float | None,
) -> tuple[float, float, float | None]:
    """(rotazione, costi di negoziazione, imposta sulle vendite in guadagno)."""
    diffs = [float(w_new[i]) - current.get(k, 0.0) for i, k in enumerate(names)]
    turnover = 0.5 * (sum(abs(d) for d in diffs) + abs(cash))  # cash = variazione liquidita'
    cost = 0.0
    tax = 0.0
    for k, d in zip(names, diffs, strict=True):
        amount = abs(d) * nav
        if amount < 1:
            continue
        adv = view.adv_eur(k, model.adv_days) if view is not None and k in view.universe else None
        country = data.instruments[k].isin_country
        cost += trade_cost(model, amount, d > 0, adv, country, end).total
        if d < 0 and tax_rate:
            value, unrealized = gains.get(k, (0.0, 0.0))
            if value > 0 and unrealized > 0:
                tax += tax_rate * unrealized * min(1.0, amount / value)
    return turnover, cost, (tax if tax_rate else None)


def compute_construction(
    data: BacktestData,
    current: Mapping[str, float],
    cash_weight: float,
    nav_eur: float,
    end: date,
    spec: ConstructionSpec,
    sectors: Mapping[str, str | None],
    cost_model: CostModel,
    level: float = 0.975,
    view: MarketView | None = None,
    gains: Mapping[str, tuple[float, float]] | None = None,
) -> tuple[ConstructionReport | None, str | None]:
    """``current``: pesi attuali sul patrimonio dei titoli del portafoglio (anche zero);
    ``gains``: per titolo (valore in euro, plusvalenza latente) per l'imposta."""
    names = sorted(current)
    stale = [k for k in names if not _recent(data, k, end)]
    names = [k for k in names if k not in stale]
    if len(names) < 2:
        return None, "servono almeno 2 titoli per confrontare metodi di pesatura"
    days, m, notes = return_matrix(data, names, end, spec.finestra_sedute)
    if len(days) < MIN_DAYS:
        return None, f"{len(days)} sedute comuni a tutti i titoli: ne servono almeno {MIN_DAYS}"
    cov, delta = ledoit_wolf(m)
    cons, title, sector, cnotes = _constraints(names, sectors, spec)
    notes += cnotes
    if stale:
        notes.append(
            f"esclusi perche' senza prezzi recenti (non negoziabili al {end}): {', '.join(stale)}"
        )
    mu: Arr | None = None
    rf = (1 + spec.tasso_privo_di_rischio) ** (1 / TRADING_DAYS) - 1
    methods = list(spec.metodi)
    if spec.rendimenti_attesi is not None:
        missing = [k for k in names if k not in spec.rendimenti_attesi]
        if missing:
            notes.append(f"massimo Sharpe escluso: mancano i rendimenti attesi di {missing}")
        else:
            mu = np.array(
                [(1 + spec.rendimenti_attesi[k]) ** (1 / TRADING_DAYS) - 1 for k in names]
            )
            if "massimo_sharpe" not in methods:
                methods.append("massimo_sharpe")
    tax_rate = cost_model.capital_gains_tax

    def describe(method: str, label: str, w: Arr, cash: float, switch: bool) -> Proposal:
        port = m @ w
        var, es = historical_var_es(port, level)
        shares = risk_shares(w, cov)
        top = int(np.argmax(shares))
        vol = math.sqrt(float(w @ cov @ w) * TRADING_DAYS)
        turnover = cost = tax = None
        if switch:
            turnover, cost, tax = _switch_cost(
                names,
                w,
                current,
                cash - cash_weight,
                nav_eur,
                cost_model,
                view,
                data,
                end,
                gains or {},
                tax_rate,
            )
        exp_ret = sharpe = None
        if mu is not None and spec.rendimenti_attesi is not None:
            exp_ret = float(sum(w[i] * spec.rendimenti_attesi[k] for i, k in enumerate(names)))
            exp_ret += cash * spec.tasso_privo_di_rischio
            sharpe = (exp_ret - spec.tasso_privo_di_rischio) / vol if vol > 0 else None
        return Proposal(
            method=method,
            label=label,
            weights=[
                ProposedWeight(
                    instrument=k,
                    sector=sectors.get(k),
                    weight=float(w[i]),
                    low=None,
                    high=None,
                    current=current.get(k, 0.0),
                    risk_share=float(shares[i]),
                )
                for i, k in enumerate(names)
            ],
            cash=cash,
            volatility_annual=vol,
            var=var,
            es=es,
            effective_positions=1 / herfindahl(w) if herfindahl(w) > 0 else 0.0,
            top_risk=(names[top], float(shares[top])),
            turnover=turnover,
            trading_cost_eur=cost,
            tax_eur=tax,
            expected_return=exp_ret,
            sharpe=sharpe,
        )

    proposals: list[Proposal] = []
    cur = np.array([current[k] for k in names])
    if cur.sum() > 0:
        proposals.append(describe("attuale", "Portafoglio attuale", cur, cash_weight, False))
    failures: dict[str, str] = {}
    found: dict[str, Arr] = {}
    for method in methods:
        try:
            found[method] = _weights_for(method, cov, cons, mu, rf)
        except ValueError as e:
            failures[method] = str(e)
    bands: dict[str, tuple[Arr, Arr]] = {}
    if spec.campioni and found:
        rng = np.random.default_rng(SEED)
        idx = stationary_bootstrap_indices(len(days), spec.blocco, spec.campioni, rng)
        # pesi uguali non dipendono dai dati: niente intervallo
        draws: dict[str, list[Arr]] = {k: [] for k in found if k != "pesi_uguali"}
        for row in idx:
            cov_b, _ = ledoit_wolf(m[row])
            for method in draws:
                try:
                    draws[method].append(_weights_for(method, cov_b, cons, mu, rf))
                except ValueError:
                    continue
        for method, ws in draws.items():
            if len(ws) >= max(10, spec.campioni // 2):
                arr = np.vstack(ws)
                bands[method] = (np.quantile(arr, 0.05, axis=0), np.quantile(arr, 0.95, axis=0))
    # Le proposte tengono la liquidita' di oggi: cambia solo come si divide l'investito,
    # cosi' volatilita', VaR e rotazione si confrontano alla pari con il portafoglio attuale.
    invested = 1 - cash_weight if cur.sum() > 0 else 1.0
    if cash_weight > 0:
        notes.append(
            f"le proposte tengono la liquidita' di oggi ({_pc(cash_weight)}) e dividono solo "
            f"la parte investita ({_pc(invested)}); limiti applicati alla parte investita"
        )
    for method, w in found.items():
        p = describe(method, METHODS[method], w * invested, cash_weight, True)
        if method in bands:
            lo, hi = (b * invested for b in bands[method])
            p = p.model_copy(
                update={
                    "weights": [
                        x.model_copy(update={"low": float(lo[i]), "high": float(hi[i])})
                        for i, x in enumerate(p.weights)
                    ]
                }
            )
        proposals.append(p)
    return (
        ConstructionReport(
            start=days[0],
            end=days[-1],
            observations=len(days),
            shrinkage=delta,
            level=level,
            title_limit=title,
            sector_limit=sector,
            samples=spec.campioni,
            proposals=proposals,
            failures=failures,
            notes=notes,
        ),
        None,
    )
