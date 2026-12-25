"""Taratura storica: le schede decisionali rigiocate a fine mese (ADR 0031).

Per ogni fine mese del periodo:
1. le schede si ricalcolano con ``run_decisions`` alla data, con i soli dati noti allora
   (valutazioni, bilanci, prezzi as-of), dentro un punto di salvataggio del database che
   poi si annulla: nessuna scheda, valutazione o calcolo del passato resta salvato;
2. dal piano (ADR 0030) si prende l'azione, con il prezzo di ingresso calcolato e senza
   portafoglio (quindi niente "vendi");
3. con i prezzi di oggi si misura cosa e' successo nei 12 mesi dopo: rendimento totale del
   titolo e differenza con il suo indice di riferimento (``benchmark`` della watchlist),
   ognuno nella propria valuta.

Alla fine si salva un solo calcolo (modello ``taratura``) con il riepilogo e le
osservazioni, mostrato da ``iip taratura`` e dalla pagina Taratura.
"""

from __future__ import annotations

import calendar
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

from iip.analysis.decision import run_decisions
from iip.analysis.masters import filings_for_strategy, with_masters
from iip.analysis.masters import load_data as load_masters
from iip.analysis.quant import RATE_MAX_LAG_DAYS
from iip.analysis.screener import default_universe
from iip.analysis.series import load_series
from iip.core.ucits_catalog import UcitsEtf, with_ucits
from iip.core.watchlist import Watchlist
from iip.dal.historical_universe import (
    HistoricalEtf,
    HistoricalPlan,
    excluded_at,
    extended_watchlist,
    load_etfs,
)
from iip.db.repository import Repository
from iip.engines.decision.calibration import (
    CALIBRATION_VERSION,
    SIGNALS,
    Observation,
    above_bull_flags,
    calibrate,
    exit_flags,
    signal_flags,
)
from iip.engines.decision.etf_allocation import (
    ALLOCATION_VERSION,
    VARIANT_LABELS,
    Variant,
    allocate,
)
from iip.engines.decision.plan import plan_from_card
from iip.engines.decision.simulation import (
    EXIT_LABELS,
    SIM_VERSION,
    CoreSpec,
    EurLevels,
    ExitRule,
    SimResult,
    simulate_buy_and_hold,
    simulate_signal,
)
from iip.engines.decision.strategies import (
    BAND,
    CORE_ETF,
    HOLD_RANK,
    STRATEGY_LABELS,
    STRATEGY_VERSION,
    Factors,
    MasterFilings,
    Weights,
    copy_masters,
    core_satellite,
    etf_rotation,
    from_start,
    multifactor,
    stock_momentum,
)
from iip.engines.decision.strategies_ext import (
    LEVERED,
    blend,
    conservative,
    dual_momentum,
    leveraged_trend,
    low_volatility,
    magic_formula,
    risk_parity,
    trend_following,
    trend_gate,
    volatilities,
    volatility_target,
)
from iip.engines.decision.trials import (
    distribution_keys,
    is_trial,
    out_of_sample,
    outcome_distribution,
    trial_report,
)
from iip.engines.market import RateConvention, annual_effective
from iip.engines.series.returns import ReturnKind

MODEL = "taratura"
HISTORICAL_MODEL = "universo_storico"
# Portafogli classici di confronto (ADR 0048): pesi fissi, ribilanciati quando un peso si
# sposta di oltre 5 punti (regola comune, poche operazioni e poche imposte); la
# parte senza ETF resta in liquidita' (rende il tasso BCE). Solo se ogni ETF ha prezzi
# dall'inizio del periodo.
CLASSICS: dict[str, tuple[str, dict[str, float]]] = {
    "60_40": (
        "60/40: 60% azioni (FTSE All-World) e 40% Treasury 7-10 anni",
        {"VWRL": 0.6, "IEF": 0.4},
    ),
    "permanente": (
        "Portafoglio permanente: 25% azioni USA, 25% Treasury, 25% oro, 25% liquidita'",
        {"SPY": 0.25, "IEF": 0.25, "GLD": 0.25},
    ),
    "tre_fondi": (
        "Tre fondi: 50% azioni USA, 30% azioni europee, 20% Treasury",
        {"SPY": 0.5, "EXSA": 0.3, "IEF": 0.2},
    ),
}
CLASSIC_BAND = 0.05
TRIAL_REFERENCE = "SPY"  # le prove si misurano come eccesso sull'S&P 500
TAX_NOTE = (
    "Imposte italiane (regime amministrato): 26% a ogni vendita in guadagno, minusvalenze "
    "dei titoli e perdite degli ETF nello zainetto per 4 anni, guadagni degli ETF senza "
    "compensazione; bollo 0,2% l'anno. Ogni curva vale quanto resterebbe vendendo tutto "
    "quel giorno. Gli ETF americani contano come ETF europei equivalenti; dividendi lordi."
)
HISTORICAL_ETF_FILE = "etf.json"
HORIZON_DAYS = 365
# indici di riferimento per la simulazione: ognuno comprato all'inizio e tenuto
REFERENCES = {"SPY": "S&P 500 (ETF SPY)", "VWRL": "FTSE All-World (ETF VWRL)"}
# ETF in cui restano i soldi non usati nella variante "con l'indice" (il primo con prezzi
# dall'inizio del periodo)
CORE_CHOICES = ("VWRL", "SPY")
# ETF usati solo dalle strategie a pesi, fuori dagli elenchi degli ETF (la leva 2x non deve
# diventare un candidato del modello ETF ne' della rotazione)
STRATEGY_ONLY_ETFS = (LEVERED,)
MODEL_KEY = "modello"
# ETF del modello per i soldi non usati (nell'ordine di preferenza a pari merito)
CORE_ETFS = {
    "VWRL": "FTSE All-World",
    "SPY": "S&P 500",
    "IWDA": "MSCI World",
    "EXSA": "Europa (Stoxx 600)",
    "QQQ": "Nasdaq-100",
    "EEM": "Mercati emergenti",
    "IWM": "Piccole societa' USA (Russell 2000)",
    "IEF": "Titoli di Stato USA 7-10 anni",
    "GLD": "Oro",
}
SOLO_KEYS = {
    Variant.FULL: ("solo_modello_etf", "Solo modello ETF"),
    Variant.NO_FILTER: ("solo_modello_senza_filtro", "Solo modello ETF senza filtro"),
    Variant.STRENGTH: ("solo_modello_forza", "Solo 2 ETF piu' forti"),
}
EXEC_LAG_DAYS = 3  # gli ordini decisi a fine mese si eseguono ai prezzi di qualche giorno dopo
MAX_YEARS = 10
# Con l'universo storico (ADR 0032) i bilanci XBRL della SEC coprono dal 2009-2010.
MAX_YEARS_HISTORICAL = 16
DISCLAIMER = (
    "La taratura rigioca regole meccaniche sul passato con l'universo di oggi: indica se le "
    "soglie sono sensate, non promette rendimenti futuri e non e' consulenza finanziaria."
)
DISCLAIMER_HISTORICAL = (
    "La taratura rigioca regole meccaniche sul passato con i titoli che a ogni data erano "
    "nell'S&P 500 (campione fisso, societa' uscite comprese dove le fonti gratuite hanno i "
    "dati): indica se le soglie sono sensate, non promette rendimenti futuri e non e' "
    "consulenza finanziaria."
)

Levels = list[tuple[date, float]]


def month_ends(end: date, years: int) -> list[datetime]:
    """Fine di ogni mese, dal piu' vecchio, fino al mese chiuso prima di ``end``."""
    out: list[datetime] = []
    y, m = end.year, end.month
    for _ in range(years * 12):
        m -= 1
        if m == 0:
            y, m = y - 1, 12
        day = calendar.monthrange(y, m)[1]
        out.append(datetime(y, m, day, 23, 59, 59, tzinfo=UTC))
    return sorted(out)


def level_on(levels: Levels, d: date) -> float | None:
    """Ultimo livello in data ``d`` o prima (None se la serie comincia dopo)."""
    lo, hi = 0, len(levels) - 1
    best = None
    while lo <= hi:
        mid = (lo + hi) // 2
        if levels[mid][0] <= d:
            best = levels[mid][1]
            lo = mid + 1
        else:
            hi = mid - 1
    return best


def forward_return(
    levels: Levels, d: date, days: int = HORIZON_DAYS, ended: bool = False
) -> float | None:
    """Rendimento totale nei ``days`` giorni dopo ``d``. Con ``ended`` (titolo non piu'
    quotato) una serie che finisce prima vale fino all'ultimo prezzo: e' quello che avrebbe
    incassato chi lo teneva (acquisizione) o perso (fallimento)."""
    if not levels or (not ended and d + timedelta(days=days) > levels[-1][0]):
        return None
    if d > levels[-1][0]:
        return None
    a, b = level_on(levels, d), level_on(levels, d + timedelta(days=days))
    if a is None or b is None or a <= 0:
        return None
    return b / a - 1


def _levels_ccy(
    repo: Repository,
    wl: Watchlist,
    iid: str | None,
    as_of: datetime,
    years: int = MAX_YEARS + 1,
) -> tuple[Levels, str | None]:
    if not iid:
        return [], None
    item = wl.instrument(iid)
    if item is None:
        return [], None
    try:
        series, _ = load_series(repo, iid, list(item.sources), as_of, years)
        return series.levels(ReturnKind.TOTAL), series.currency
    except ValueError:
        return [], None


def load_historical_plan(repo: Repository) -> HistoricalPlan | None:
    """Ultimo piano salvato da ``iip universo-storico`` (ADR 0032), se c'e'."""
    runs = repo.calc_runs(limit=1, model_name=HISTORICAL_MODEL)
    if not runs or not runs[0].output:
        return None
    return HistoricalPlan.model_validate(runs[0].output["piano"])


def load_historical(
    repo: Repository, config_dir: Path
) -> tuple[HistoricalPlan, list[HistoricalEtf]] | None:
    plan = load_historical_plan(repo)
    if plan is None:
        return None
    return plan, load_etfs(config_dir / HISTORICAL_ETF_FILE)


def _fx_levels(repo: Repository, currency: str, as_of: datetime) -> Levels:
    """Euro per unita' di valuta, cambio BCE di ogni giorno noto a ``as_of``."""
    facts = repo.subject_facts_as_of(f"FX:EUR/{currency}", ["ecb_reference_rate"], as_of)
    by_day = {f.period.end: 1 / float(f.value) for f in facts if float(f.value) > 0}
    return sorted(by_day.items())


def _eur_levels(
    levels: Levels, fx: Levels | None, dates: list[date], lag: int
) -> dict[date, float]:
    """Livello in euro a ``d + lag`` giorni per ogni data (solo dove prezzo e cambio ci
    sono e la serie copre davvero quel giorno)."""
    out: dict[date, float] = {}
    if not levels:
        return out
    for d in dates:
        when = d + timedelta(days=lag)
        if when > levels[-1][0] or d < levels[0][0]:
            continue
        lv = level_on(levels, when)
        rate = 1.0 if fx is None else level_on(fx, when)
        if lv is not None and rate is not None and lv > 0:
            out[d] = lv * rate
    return out


def _cash_rate(repo: Repository, dates: list[date], as_of: datetime) -> dict[date, float]:
    """Rendimento annuo della liquidita' in euro a ogni fine mese: tasso BCE AAA a 3 mesi
    pubblicato entro quella data (nessuno se manca o e' vecchio di oltre 10 giorni)."""
    facts = repo.subject_facts_as_of("ECB:YC_AAA", ["spot_3M"], as_of)
    rates = sorted((f.period.end, float(f.value)) for f in facts)
    out: dict[date, float] = {}
    for d in dates:
        past = [r for r in rates if r[0] <= d]
        if past and (d - past[-1][0]).days <= RATE_MAX_LAG_DAYS:
            out[d] = annual_effective(past[-1][1], RateConvention.CONTINUOUS)
    return out


def simulations(
    obs: list[Observation],
    dates: list[date],
    series: dict[str, tuple[Levels, str | None]],
    fx: dict[str, Levels],
    references: dict[str, str],
    capital: float,
    cash_rate: dict[date, float] | None = None,
    etf_names: dict[str, str] | None = None,
    equal_weight_ids: list[str] | None = None,
    strategies: dict[str, Weights] | None = None,
    taxes: bool = True,
    model_etfs: dict[str, str] | None = None,
) -> tuple[list[SimResult], dict[str, Any]]:
    """Portafoglio da ``capital`` euro per ogni segnale, ogni indice di riferimento e la
    watchlist a pesi uguali.

    ``etf_names``: ETF candidati del modello (di norma ``CORE_ETFS``; con l'universo storico
    anche gli ETF dell'elenco). ``equal_weight_ids``: titoli del portafoglio a pesi uguali
    (di norma tutti quelli osservati; con l'universo storico solo quelli presenti alla
    prima data, per non scegliere col senno di poi). ``taxes``: imposte italiane e bollo,
    curve al netto di quanto si pagherebbe vendendo tutto (ADR 0042). ``model_etfs``: se
    c'e', il modello ETF sceglie solo fra questi (ETF europei, ADR 0151)."""
    etf_names = CORE_ETFS if etf_names is None else etf_names
    model_names = etf_names if model_etfs is None else model_etfs
    etfs = (
        set(etf_names)
        | set(model_names)
        | set(references)
        | set(CORE_CHOICES)
        | set(STRATEGY_ONLY_ETFS)
    )
    tx: dict[str, Any] = {"taxes": taxes, "etfs": etfs}

    def conv(lag: int) -> EurLevels:
        out: dict[str, dict[date, float]] = {}
        for iid, (lv, ccy) in series.items():
            if ccy is None:
                continue
            rate = None if ccy == "EUR" else fx.get(ccy)
            if ccy != "EUR" and not rate:
                continue
            out[iid] = _eur_levels(lv, rate, dates, lag)
        return out

    exec_lv, mark_lv = conv(EXEC_LAG_DAYS), conv(0)
    # l'ultimo fine mese non ha ancora i prezzi di esecuzione: si valuta soltanto
    flags, offs, bull = signal_flags(obs), exit_flags(obs), above_bull_flags(obs)

    def by_date(values: list[bool | None]) -> dict[date, set[str]]:
        out: dict[date, set[str]] = {}
        for o, f in zip(obs, values, strict=True):
            if f:
                out.setdefault(o.as_of, set()).add(o.instrument)
        return out

    above_bull = by_date(bull)
    core = next((c for c in CORE_CHOICES if dates and exec_lv.get(c, {}).get(dates[0])), None)
    candidates = [c for c in model_names if mark_lv.get(c)]
    modes: dict[str, tuple[str, CoreSpec]] = {"liquidita": ("fermi in liquidita'", None)}
    if core:
        modes[core] = (f"sempre nell'ETF {core}", core)
    model_weights: dict[str, list[dict[str, Any]]] = {}
    if len(candidates) >= 2:
        for v in Variant:
            alloc = allocate(dates, mark_lv, candidates, v)
            modes[v.value] = (VARIANT_LABELS[v], {d: a.weights for d, a in alloc.items()})
            model_weights[v.value] = [
                {"data": d.isoformat(), "pesi": a.weights, "nota": a.note} for d, a in alloc.items()
            ]
    out: list[SimResult] = []
    for mode, (mode_label, idle) in modes.items():
        for key, (label, _rule) in SIGNALS.items():
            signals = by_date(flags[key])
            for rule in ExitRule:
                exits = by_date(offs[key]) if rule is ExitRule.SIGNAL_OFF else above_bull
                suffix = f"__{mode}" if idle else ""
                out.append(
                    simulate_signal(
                        f"{key}__{rule.value}{suffix}",
                        f"{label} · {EXIT_LABELS[rule].lower()}"
                        + (f" · soldi non usati {mode_label}" if idle else ""),
                        dates,
                        signals,
                        exec_lv,
                        mark_lv,
                        capital,
                        rule,
                        exits,
                        key,
                        idle,
                        mode if idle else None,
                        cash_rate,
                        **tx,
                    )
                )
    if MODEL_KEY in modes:  # ogni variante del modello ETF da sola, senza titoli
        for v, (solo_key, solo_label) in SOLO_KEYS.items():
            out.append(
                simulate_signal(
                    solo_key,
                    solo_label,
                    dates,
                    {},
                    exec_lv,
                    mark_lv,
                    capital,
                    core=modes[v.value][1],
                    core_name=v.value,
                    cash_rate=cash_rate,
                    **tx,
                )
            )
        eq_etf = simulate_buy_and_hold(
            "etf_pesi_uguali",
            f"{len(candidates)} ETF a pesi uguali",
            dates,
            dict.fromkeys(candidates, 1.0),
            exec_lv,
            mark_lv,
            capital,
            **tx,
        )
        if eq_etf is not None:
            out.append(eq_etf)
    for c in candidates:  # ogni ETF candidato comprato all'inizio e tenuto
        one = simulate_buy_and_hold(
            f"etf_{c}", f"{c} · {model_names[c]}", dates, {c: 1.0}, exec_lv, mark_lv, capital, **tx
        )
        if one is not None:
            out.append(one)
    for ref, label in references.items():
        idx = simulate_buy_and_hold(
            f"indice_{ref}", label, dates, {ref: 1.0}, exec_lv, mark_lv, capital, **tx
        )
        if idx is not None:
            out.append(idx)
    for k, w in (strategies or {}).items():  # strategie a pesi (ADR 0033)
        out.append(
            simulate_signal(
                f"strategia_{k}",
                STRATEGY_LABELS[k],
                dates,
                {},
                exec_lv,
                mark_lv,
                capital,
                core=w,
                core_name=k,
                cash_rate=cash_rate,
                band=BAND,
                **tx,
            )
        )
    for k, (label, fixed) in CLASSICS.items():  # portafogli classici (ADR 0048)
        if not dates or not all(exec_lv.get(e, {}).get(dates[0]) for e in fixed):
            continue
        start = {dates[0]: fixed}
        out.append(
            simulate_signal(
                f"classico_{k}",
                label,
                dates,
                {},
                exec_lv,
                mark_lv,
                capital,
                core=start,
                core_name=k,
                cash_rate=cash_rate,
                band=CLASSIC_BAND,
                **tx,
            )
        )
    stocks = set(equal_weight_ids) if equal_weight_ids is not None else {o.instrument for o in obs}
    eq = simulate_buy_and_hold(
        "pesi_uguali",
        "Watchlist a pesi uguali",
        dates,
        dict.fromkeys(sorted(stocks), 1.0),
        exec_lv,
        mark_lv,
        capital,
        **tx,
    )
    if eq is not None:
        out.append(eq)
    info: dict[str, Any] = {
        "modi_liquidita": {k: v[0] for k, v in modes.items()},
        "etf_candidati": {c: model_names[c] for c in candidates},
        "pesi_modello": model_weights.get(MODEL_KEY, []),
        "pesi_varianti": model_weights,
        "modello_versione": ALLOCATION_VERSION,
        "etf_base": core,
        "imposte": TAX_NOTE if taxes else None,
    }
    return out, info


def _grid(levels: Levels, ds: list[date]) -> dict[date, float]:
    """Livello a ogni fine mese, solo dentro la serie (niente prezzo fermo dopo la fine)."""
    if not levels:
        return {}
    out: dict[date, float] = {}
    for d in ds:
        if levels[0][0] <= d <= levels[-1][0] + timedelta(days=10):
            lv = level_on(levels, d)
            if lv is not None and lv > 0:
                out[d] = lv
    return out


def build_strategies(
    plan: HistoricalPlan,
    series: dict[str, tuple[Levels, str | None]],
    obs: list[Observation],
    today: date,
    years: int,
    etfs: list[str],
    masters: MasterFilings | None = None,
) -> dict[str, Weights]:
    """Pesi delle strategie alternative (ADR 0033) sulle date simulate. L'andamento si misura
    anche nei 12 mesi prima del periodo; i titoli sono solo quelli del campione che a ogni
    data erano nell'S&P 500 (la watchlist di oggi no: sarebbe scegliere col senno di poi)."""
    ext = [x.date() for x in month_ends(today, years + 1)]
    sim = ext[12:]
    grid = {iid: _grid(lv, ext) for iid, (lv, _) in series.items()}
    members = {
        d: [
            st.id
            for st in plan.stocks
            if st.usable and st.id in grid and any(p.contains(d) for p in st.periods)
        ]
        for d in ext
    }
    quality: dict[date, dict[str, float]] = {}
    factors: dict[date, dict[str, Factors]] = {}
    for o in obs:
        if o.quality_score is not None:
            quality.setdefault(o.as_of, {})[o.instrument] = o.quality_score
        factors.setdefault(o.as_of, {})[o.instrument] = Factors(o.quality_score, o.pe, o.fcf_yield)
    mom = from_start(stock_momentum(ext, members, grid), sim)
    qmom = from_start(stock_momentum(ext, members, grid, quality), sim)
    qmom_hold = from_start(stock_momentum(ext, members, grid, quality, hold=HOLD_RANK), sim)
    rot = from_start(etf_rotation(ext, grid, etfs), sim)
    multi = from_start(multifactor(ext, members, grid, factors), sim)
    extra: dict[str, Weights] = {}
    if masters:  # copia i maestri (ADR 0091)
        cm = from_start(copy_masters(ext, masters, grid), sim)
        extra = {"maestri": cm, "nucleo_maestri": core_satellite(cm)}
    extra |= library_strategies(ext, sim, members, grid, series, factors, multi, mom)
    return extra | {
        "momentum": mom,
        "qualita_momentum": qmom,
        "qualita_momentum_soglia": qmom_hold,
        "rotazione_etf": rot,
        "multifattore": multi,
        "nucleo_momentum": core_satellite(mom),
        "nucleo_qualita_momentum": core_satellite(qmom),
        "nucleo_rotazione_etf": core_satellite(rot),
        "nucleo_multifattore": core_satellite(multi),
    }


def library_strategies(
    ext: list[date],
    sim: list[date],
    members: dict[date, list[str]],
    grid: dict[str, dict[date, float]],
    series: dict[str, tuple[Levels, str | None]],
    factors: dict[date, dict[str, Factors]],
    multi: Weights,
    mom: Weights,
) -> dict[str, Weights]:
    """Strategie della libreria "Strategie d'investimento" (ADR 0100): repliche della
    letteratura e nuove combinazioni, con le regole fissate in ``strategies_ext``."""
    daily = {iid: lv for iid, (lv, _) in series.items()}
    vols = volatilities(ext, members, daily)
    low = from_start(low_volatility(ext, vols), sim)
    dual = from_start(dual_momentum(ext, grid), sim)
    return {
        "bassa_volatilita": low,
        "conservativa": from_start(conservative(ext, grid, vols, factors), sim),
        "formula_magica": from_start(magic_formula(ext, members, factors), sim),
        "tendenza_10_mesi": from_start(trend_following(ext, grid), sim),
        "momentum_doppio": dual,
        "volatilita_obiettivo": from_start(volatility_target(ext, daily, grid), sim),
        "parita_rischio": from_start(risk_parity(ext, daily, grid), sim),
        "fattori_con_tendenza": from_start(trend_gate(ext, multi, grid), sim),
        "difesa_attiva": blend([(low, 0.5), (dual, 0.5)]),
        "bilanciere": blend([(mom, 0.5), (low, 0.5)]),
        "leva_con_tendenza": from_start(leveraged_trend(ext, daily, grid), sim),
    }


COVERAGE_SLACK_DAYS = 40


def judged_references(references: dict[str, str]) -> dict[str, str]:
    """Gli indici con cui si giudicano le strategie (l'S&P 500): solo loro devono avere i
    prezzi dal primo mese perche' la taratura valga."""
    return {k: v for k, v in references.items() if k == CORE_ETF}


def coverage_gaps(
    dates: list[date],
    series: dict[str, tuple[Levels, str | None]],
    fx: dict[str, Levels],
    cash_rate: dict[date, float],
    references: dict[str, str],
) -> list[str]:
    """Cosa inizia troppo tardi rispetto al primo mese simulato: senza cambio, liquidita' o
    indice di confronto i primi anni restano fermi e il confronto con l'indice non vale.
    ``references``: solo gli indici con cui si giudica (l'S&P 500); un altro riferimento
    nato dopo (VWRL dal 2012) manca e basta, senza invalidare la taratura."""
    if not dates:
        return []
    first = dates[0]
    late = first + timedelta(days=COVERAGE_SLACK_DAYS)
    out: list[str] = []
    for ccy, lv in sorted(fx.items()):
        if not lv or lv[0][0] > late:
            since = lv[0][0].isoformat() if lv else "mai"
            out.append(f"cambio EUR/{ccy} della BCE disponibile solo dal {since}")
    for ref, label in references.items():
        lv = series.get(ref, ([], None))[0]
        if lv and lv[0][0] > late:
            out.append(f"{label}: prezzi solo dal {lv[0][0].isoformat()}")
    known = [d for d in dates if d in cash_rate]
    if known and known[0] > late:
        out.append(f"tasso BCE della liquidita' solo dal {known[0].isoformat()}")
    return out


def run_calibration(
    repo: Repository,
    wl: Watchlist,
    now: Callable[[], datetime],
    years: int = 10,
    equity_risk_premium: float = 0.05,
    progress: Callable[[int, int], None] | None = None,
    references: dict[str, str] | None = None,
    capital: float = 10_000.0,
    historical: tuple[HistoricalPlan, list[HistoricalEtf]] | None = None,
    taxes: bool = True,
    ucits: list[UcitsEtf] | None = None,
) -> dict[str, Any]:
    """Con ``historical`` (piano e ETF di ``iip universo-storico``, ADR 0032) a ogni fine
    mese entrano anche i titoli del campione che quel giorno erano nell'S&P 500, e gli ETF
    dell'elenco diventano candidati del modello ETF. Con ``ucits`` il modello ETF sceglie
    solo fra quegli ETF europei (ADR 0151); le altre strategie non cambiano."""
    started = now()
    years = max(1, min(years, MAX_YEARS_HISTORICAL if historical else MAX_YEARS))
    today = now()
    dates = month_ends(today.date(), years)
    wl_all = wl
    etf_names = dict(CORE_ETFS)
    ended: set[str] = set()
    if historical is not None:
        hplan, etf_list = historical
        wl_all = extended_watchlist(wl, hplan, etf_list)
        etf_names |= {e.id: e.nome for e in etf_list if e.id in hplan.etfs}
        ended = {st.id for st in hplan.stocks if st.listed is False}
    if ucits:
        wl_all = with_ucits(wl_all, ucits)
    model_etfs = {e.id: e.indice for e in ucits} if ucits else None
    masters_data = load_masters(repo) if historical is not None else None
    if masters_data is not None:
        wl_all = with_masters(wl_all, masters_data)
    ids = default_universe(wl_all)
    references = REFERENCES if references is None else references
    span = years + 1
    series = {iid: _levels_ccy(repo, wl_all, iid, today, span) for iid in ids}
    master_ids = (
        [t for t, st in masters_data.price_status.items() if st == "ok"] if masters_data else []
    )
    for bk in [*references, *etf_names, *(model_etfs or {}), *master_ids, *STRATEGY_ONLY_ETFS]:
        if bk not in series:
            series[bk] = _levels_ccy(repo, wl_all, bk, today, span)
    levels = {iid: series[iid][0] for iid in ids}
    bench: dict[str, Levels] = {}
    for iid in ids:
        item = wl_all.instrument(iid)
        b = item.benchmark if item is not None else None
        if b and b not in bench:
            bench[b] = series[b][0] if b in series else _levels_ccy(repo, wl_all, b, today, span)[0]
    obs: list[Observation] = []
    errors: list[str] = []
    coverage: list[dict[str, Any]] = []
    for i, as_of in enumerate(dates):
        if progress is not None:
            progress(i, len(dates))
        wl_date = wl
        if historical is not None:
            wl_date = extended_watchlist(wl, historical[0], [], on=as_of.date())
            missing = excluded_at(wl, historical[0], as_of.date())
            coverage.append(
                {
                    "data": as_of.date().isoformat(),
                    "titoli": len(default_universe(wl_date)),
                    "esclusi": len(missing),
                }
            )
        sp = repo.s.begin_nested()
        try:
            out = run_decisions(repo, wl_date, as_of, now, equity_risk_premium, save=False)
        except Exception as exc:  # una data che non si calcola non ferma le altre
            errors.append(f"{as_of.date()}: {exc}")
            continue
        finally:
            sp.rollback()
        d = as_of.date()
        for card in out["schede"]:
            plan = plan_from_card(card)
            facts = card.get("facts") or {}
            item = wl_all.instrument(card["id"])
            fwd = forward_return(levels.get(card["id"], []), d, ended=card["id"] in ended)
            b = item.benchmark if item is not None else None
            fb = forward_return(bench.get(b, []), d) if b else None
            obs.append(
                Observation(
                    as_of=d,
                    instrument=card["id"],
                    action=plan.action,
                    distance_to_entry=card.get("distance_to_entry"),
                    quality=(card.get("quality") or {}).get("level"),
                    confidence=card.get("confidence_level"),
                    judgment=card["judgment"],
                    fwd_return=fwd,
                    fwd_excess=fwd - fb if fwd is not None and fb is not None else None,
                    sector=card.get("sector"),
                    price=card.get("price"),
                    pe=facts.get("pe"),
                    fcf_yield=facts.get("rendimento_fcf"),
                    momentum=facts.get("momentum_12_1"),
                    above_sma200=facts.get("prezzo_su_sma200"),
                    quality_score=(card.get("quality") or {}).get("score"),
                    zone=card.get("zone"),
                )
            )
    if progress is not None:
        progress(len(dates), len(dates))
    cal = calibrate(obs)
    currencies = {c for _, c in series.values() if c and c != "EUR"}
    fx = {c: _fx_levels(repo, c, today) for c in sorted(currencies)}
    month_dates = [x.date() for x in dates]
    cash_rate = _cash_rate(repo, month_dates, today)
    gaps = coverage_gaps(month_dates, series, fx, cash_rate, judged_references(references))
    first_ids = sorted({o.instrument for o in obs if o.as_of == month_dates[0]})
    strategies = (
        build_strategies(
            historical[0],
            series,
            obs,
            today.date(),
            years,
            list(etf_names),
            filings_for_strategy(masters_data) if masters_data is not None else None,
        )
        if historical is not None
        else None
    )
    sims, sim_info = simulations(
        obs,
        month_dates,
        series,
        fx,
        references,
        capital,
        cash_rate,
        etf_names,
        first_ids if historical is not None else None,
        strategies,
        taxes,
        model_etfs,
    )
    # con un altro elenco di ETF sono prove diverse: contano a parte (ADR 0043)
    sim_version = f"{SIM_VERSION}-ucits" if ucits else SIM_VERSION
    if strategies:
        sim_info["strategie"] = {
            "versione": STRATEGY_VERSION,
            "etichette": {k: STRATEGY_LABELS[k] for k in strategies},
            "ultimi_pesi": {
                k: {"data": max(w).isoformat(), "pesi": w[max(w)]} for k, w in strategies.items()
            },
            # strategie che non hanno mai scelto da sole (solo l'S&P 500 della partenza)
            "senza_scelte": sorted(
                k for k, w in strategies.items() if all(set(x) <= {"SPY"} for x in w.values())
            ),
        }
    sim_info["tasso_liquidita"] = "curva BCE AAA 3 mesi" if cash_rate else None
    # contatore delle prove e Sharpe sgonfiato (ADR 0043)
    seen = {k for k in repo.calibration_trial_keys(MODEL) if is_trial(k.split(":", 1)[-1])}
    this_run = {f"{sim_version}:{r.key}" for r in sims if is_trial(r.key)}
    sim_info["prove"] = trial_report(sims, f"indice_{TRIAL_REFERENCE}", len(seen - this_run))
    sim_info["fuori_campione"] = out_of_sample(sims, f"indice_{TRIAL_REFERENCE}")
    sim_info["distribuzione"] = outcome_distribution(
        sims, f"indice_{TRIAL_REFERENCE}", distribution_keys(sims)
    )
    result: dict[str, Any] = {
        "creata": today.isoformat(),
        "anni": years,
        "erp": equity_risk_premium,
        "imposte": taxes,
        "riepilogo": cal.model_dump(mode="json"),
        "osservazioni": [o.model_dump(mode="json") for o in obs],
        "simulazione": {
            "capitale": capital,
            "versione": sim_version,
            "elenco_etf": "ucits" if ucits else "usa",
            "regole_vendita": {r.value: EXIT_LABELS[r] for r in ExitRule},
            **sim_info,
            "risultati": [r.model_dump(mode="json") for r in sims],
        },
        "errori": errors,
        # dati che iniziano dopo la prima data: la taratura non vale per le prove (ADR 0100)
        "dati_incompleti": gaps,
        "avvertenza": DISCLAIMER_HISTORICAL if historical is not None else DISCLAIMER,
        "versione": CALIBRATION_VERSION,
    }
    if historical is not None:
        states: dict[str, int] = {}
        for st in historical[0].stocks:
            states[st.status] = states.get(st.status, 0) + 1
        result["universo_storico"] = {
            "campione": len(historical[0].stocks),
            "stati": states,
            "etf": len(etf_names),
            "copertura": coverage,
        }
    run_id = repo.save_calc_run(
        MODEL,
        CALIBRATION_VERSION,
        {
            "anni": years,
            "erp": equity_risk_premium,
            "titoli": ids,
            "universo_storico": historical is not None,
            "imposte": taxes,
            "etf_ucits": bool(ucits),
        },
        {"date": [x.isoformat() for x in dates]},
        result,
        started,
        now(),
    )
    result["calc_run_id"] = run_id
    return result


def latest_calibration(repo: Repository) -> dict[str, Any] | None:
    runs = repo.calc_runs(limit=1, model_name=MODEL)
    if not runs:
        return None
    out = dict(runs[0].output or {})
    out["calc_run_id"] = runs[0].id
    return out


def format_calibration(out: dict[str, Any]) -> str:
    c = out["riepilogo"]
    lines = [
        f"Taratura {c['start']} - {c['end']}: {c['months']} fine mese, "
        f"{c['observations']} schede ({c['evaluable']} valutabili)",
        "",
        "Azioni: " + ", ".join(f"{k} {v}" for k, v in sorted(c["by_action"].items())),
        "",
    ]
    lines += [f"- {f}" for f in c["findings"]]
    lines += ["", "E se il prezzo di ingresso fosse piu' alto:"]
    for w in c["what_if"]:
        o = w["outcome"]
        exc = "n.d." if o["mean_excess"] is None else f"{o['mean_excess'] * 100:+.1f}%"
        lines.append(
            f"  +{w['entry_raised_by'] * 100:3.0f} punti: {w['buys']:4d} occasioni "
            f"({w['share'] * 100:4.1f}%), eccesso medio 12 mesi {exc} "
            f"(su {o['n_with_outcome']})"
        )
    trials = (out.get("simulazione") or {}).get("prove")
    if trials:
        best = trials["per_combinazione"][trials["migliore"]]
        lines += [
            "",
            f"Prove registrate: {trials['prove_totali']} "
            f"({trials['prove_in_questa_taratura']} in questa taratura). Migliore contro "
            f"l'S&P 500: {trials['migliore']}, probabilita' che batta l'indice per merito "
            f"{best['probabilita'] * 100:.0f}% (senza correzione "
            f"{best['probabilita_senza_correzione'] * 100:.0f}%).",
        ]
    oos = (out.get("simulazione") or {}).get("fuori_campione")
    if oos:
        lines.append(
            f"Prova su dati mai visti: scelta {oos['scelta']} sul periodo "
            f"{oos['periodo_scelta'][0]} - {oos['periodo_scelta'][1]}; dopo fa "
            f"{oos['scelta_seconda_meta'] * 100:+.1f}% l'anno contro "
            f"{oos['indice_seconda_meta'] * 100:+.1f}% dell'S&P 500 "
            f"(posto {oos['scelta_posto']} su {oos['combinazioni']})."
        )
    if out.get("errori"):
        lines += ["", f"Date non calcolate: {len(out['errori'])}"]
    lines += ["", out["avvertenza"]]
    return "\n".join(lines)
