"""Prove di stress, sensibilita' ed esposizioni del portafoglio di oggi (Fase 4.3, ADR 0022).

Tutte le misure usano i **pesi di fine periodo** (quelli del portafoglio di oggi) e i
rendimenti totali in euro dei titoli (ADR 0013 e 0021). Tre famiglie:

1. **Crisi storiche**: rendimento in euro di ogni titolo tra la chiusura del giorno di
   picco e quella del giorno di minimo di una crisi passata (date del S&P 500), pesato con
   i pesi di oggi. Non e' il portafoglio di allora: e' "cosa farebbe oggi questo
   portafoglio se si ripetesse quel periodo". Un titolo senza prezzi in quel periodo resta
   fuori e la copertura si dichiara; senza alcun titolo coperto lo scenario non si calcola.
2. **Scenari ipotetici**, ognuno con l'ipotesi scritta:
   - *mercato*: il benchmark del portafoglio perde ``mercato`` (es. -20%); ogni titolo si
     muove di beta x shock, con beta stimato su rendimenti settimanali in euro;
   - *cambio*: l'euro si apprezza (o deprezza) di ``cambio`` contro tutte le altre valute;
     i titoli in valuta estera perdono (guadagnano) solo per la conversione, a prezzi
     locali invariati: 1 / (1 + x) - 1;
   - *tassi*: i rendimenti decennali salgono di ``tassi_pb`` punti base (Treasury 10 anni
     per i titoli in dollari, curva BCE AAA 10 anni per quelli in euro); la sensibilita'
     di ogni titolo e' la pendenza della regressione dei suoi rendimenti settimanali sulle
     variazioni settimanali del tasso. Relazione instabile: si riportano gli errori
     standard e il risultato e' segnato come stima di bassa affidabilita'.
3. **Esposizioni**: beta ai fattori Fama-French 5 + momentum del portafoglio di oggi
   (rendimenti mensili convertiti in dollari, come per i titoli nella Fase 3.3) e
   concentrazione (indice di Herfindahl, numero effettivo di titoli, quota dei primi).

Le stime "di oggi" non sono previsioni: descrivono il passato recente. Nessun consiglio.
"""

from __future__ import annotations

from bisect import bisect_right
from collections.abc import Mapping, Sequence
from datetime import date

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, model_validator

from iip.engines.backtest.data import BacktestData
from iip.engines.portfolio.risk import eur_levels, return_matrix
from iip.engines.quant.factors import FactorRegression, factor_regression, ols_newey_west

# Picco e minimo del S&P 500 (chiusure) nelle crisi principali.
HISTORICAL_SCENARIOS: tuple[tuple[str, date, date], ...] = (
    ("Crisi finanziaria 2008", date(2007, 10, 9), date(2009, 3, 9)),
    ("Pandemia 2020", date(2020, 2, 19), date(2020, 3, 23)),
    ("Inflazione e rialzo dei tassi 2022", date(2022, 1, 3), date(2022, 10, 12)),
    ("Annuncio dei dazi USA 2025", date(2025, 4, 2), date(2025, 4, 8)),
)
EDGE_MAX_LAG_DAYS = 7  # il prezzo usato per il picco/minimo puo' essere al massimo cosi' vecchio
BETA_WINDOW_DAYS = 504  # 2 anni di sedute per beta e sensibilita' ai tassi
MIN_WEEKS = 52
YIELD_MAX_LAG_DAYS = 10
FACTOR_WINDOW_DAYS = 2520  # fino a 10 anni di rendimenti mensili
MONTH_END_MAX_GAP = 6
LOW_T = 2.0


class ScenarioDef(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    nome: str = Field(min_length=1, max_length=80)
    dal: date
    al: date

    @model_validator(mode="after")
    def _order(self) -> ScenarioDef:
        if self.al <= self.dal:
            raise ValueError(f"scenario {self.nome!r}: 'al' deve essere dopo 'dal'")
        return self


class StressSpec(BaseModel):
    """Blocco ``stress`` del file del portafoglio (tutto facoltativo)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    mercato: float = Field(-0.20, ge=-0.9, le=0.5)
    cambio: float = Field(0.10, gt=0, le=0.5)
    tassi_pb: float = Field(100, ge=-500, le=500)
    # Crisi aggiuntive oltre a quelle predefinite (HISTORICAL_SCENARIOS).
    scenari: list[ScenarioDef] = Field(default_factory=list, max_length=20)
    # Regione dei fattori Fama-French; vuoto = quella con il peso maggiore (USA se i
    # titoli in dollari pesano almeno la meta' dell'investito).
    regione_fattori: str | None = Field(None, pattern="^(US|Europe)$")
    # Soglie indicative di concentrazione (le stesse della costruzione, Fase 4.4).
    limite_titolo: float = Field(0.10, gt=0, le=1)
    limite_settore: float = Field(0.30, gt=0, le=1)

    def historical(self) -> list[tuple[str, date, date]]:
        return list(HISTORICAL_SCENARIOS) + [(s.nome, s.dal, s.al) for s in self.scenari]


class Impact(BaseModel):
    model_config = ConfigDict(frozen=True)

    instrument: str
    weight: float
    move: float | None  # movimento del titolo nello scenario (None = non coperto)
    contribution: float  # peso x movimento, in frazione del patrimonio
    sensitivity: float | None = None  # beta o sensibilita' stimata
    std_error: float | None = None


class Scenario(BaseModel):
    model_config = ConfigDict(frozen=True)

    kind: str  # storico | mercato | cambio | tassi
    name: str
    assumption: str
    start: date | None = None
    end: date | None = None
    impact: float | None  # frazione del patrimonio (negativa = perdita)
    impact_eur: float | None
    coverage: float | None  # quota dell'investito con dati nello scenario
    benchmark_move: float | None = None
    rows: list[Impact]
    reason: str | None = None  # perche' non e' calcolabile
    notes: list[str] = Field(default_factory=list)


class Concentration(BaseModel):
    model_config = ConfigDict(frozen=True)

    positions: int
    herfindahl: float  # sui pesi dell'investito (liquidita' esclusa)
    effective_positions: float  # 1 / Herfindahl
    largest: tuple[str, float]  # peso sul patrimonio
    top3_share: float  # sul patrimonio
    over_limit: list[tuple[str, float]]  # titoli oltre ``limite_titolo``


class FactorExposure(BaseModel):
    model_config = ConfigDict(frozen=True)

    region: str
    start: date
    end: date
    regression: FactorRegression


class StressReport(BaseModel):
    model_config = ConfigDict(frozen=True)

    end: date
    nav_eur: float
    scenarios: list[Scenario]
    concentration: Concentration
    factors: FactorExposure | None
    factors_reason: str | None
    notes: list[str]


# --- strumenti -------------------------------------------------------------------------------


def _it(x: float, sign: bool = True) -> str:
    """Numero con due decimali e virgola decimale, come nel resto delle pagine."""
    return (f"{x:+.2f}" if sign else f"{x:.2f}").replace(".", ",")


def _level_at(days: Sequence[date], values: Sequence[float], d: date) -> tuple[date, float] | None:
    j = bisect_right(days, d)
    if not j or (d - days[j - 1]).days > EDGE_MAX_LAG_DAYS:
        return None
    return days[j - 1], values[j - 1]


def _week_key(d: date) -> tuple[int, int]:
    iso = d.isocalendar()
    return iso[0], iso[1]


def weekly_returns(days: Sequence[date], daily: np.ndarray) -> tuple[list[date], np.ndarray]:
    """Rendimenti settimanali composti (settimana ISO) da rendimenti giornalieri allineati
    (righe = sedute). Ritorna l'ultimo giorno di ogni settimana e la matrice settimanale."""
    keys: list[tuple[int, int]] = []
    last: list[date] = []
    rows: list[np.ndarray] = []
    for d, r in zip(days, daily, strict=True):
        k = _week_key(d)
        if keys and keys[-1] == k:
            rows[-1] = (1 + rows[-1]) * (1 + r) - 1
            last[-1] = d
        else:
            keys.append(k)
            last.append(d)
            rows.append(np.array(r, dtype=np.float64))
    if not rows:
        return [], np.zeros((0, daily.shape[1] if daily.ndim == 2 else 0))
    return last, np.vstack(rows)


def _slope(y: np.ndarray, x: np.ndarray) -> tuple[float, float]:
    beta, se, _ = ols_newey_west(y, x.reshape(-1, 1), lags=0)
    return float(beta[1]), float(se[1])


def _yield_changes(
    week_ends: Sequence[date], yields: Sequence[tuple[date, float]]
) -> list[float | None]:
    """Variazione settimanale del tasso (punti percentuali) tra fine settimana consecutive."""
    days = [d for d, _ in yields]
    vals = [v for _, v in yields]

    def at(d: date) -> float | None:
        j = bisect_right(days, d)
        if not j or (d - days[j - 1]).days > YIELD_MAX_LAG_DAYS:
            return None
        return vals[j - 1]

    out: list[float | None] = []
    prev: float | None = None
    for i, d in enumerate(week_ends):
        cur = at(d)
        out.append(cur - prev if i and cur is not None and prev is not None else None)
        prev = cur
    return out


# --- crisi storiche --------------------------------------------------------------------------


def historical_scenario(
    weights: Mapping[str, float],
    levels: Mapping[str, tuple[list[date], list[float]]],
    bench_levels: Mapping[str, tuple[list[date], list[float]]],
    bench_weights: Mapping[str, float],
    name: str,
    start: date,
    end: date,
    nav: float,
) -> Scenario:
    rows: list[Impact] = []
    missing: list[str] = []
    invested = sum(weights.values())
    covered = 0.0
    for inst, w in sorted(weights.items(), key=lambda kv: -kv[1]):
        days, vals = levels[inst]
        a, b = _level_at(days, vals, start), _level_at(days, vals, end)
        if a is None or b is None:
            missing.append(f"{inst} (prezzi dal {days[0]})" if days else inst)
            rows.append(Impact(instrument=inst, weight=w, move=None, contribution=0.0))
            continue
        move = b[1] / a[1] - 1
        covered += w
        rows.append(Impact(instrument=inst, weight=w, move=move, contribution=w * move))
    assumption = (
        f"pesi di oggi applicati ai rendimenti in euro dal {start} al {end} "
        "(chiusure di picco e minimo del S&P 500)"
    )
    bmove = None
    if bench_weights:
        parts = []
        for inst, w in bench_weights.items():
            days, vals = bench_levels.get(inst, ([], []))
            a, b = _level_at(days, vals, start), _level_at(days, vals, end)
            parts.append(None if a is None or b is None else w * (b[1] / a[1] - 1))
        if all(p is not None for p in parts):
            bmove = float(sum(p for p in parts if p is not None))
    if covered <= 0:
        return Scenario(
            kind="storico",
            name=name,
            assumption=assumption,
            start=start,
            end=end,
            impact=None,
            impact_eur=None,
            coverage=0.0,
            benchmark_move=bmove,
            rows=rows,
            reason="nessun titolo ha prezzi in quel periodo: " + ", ".join(missing),
        )
    impact = sum(r.contribution for r in rows)
    notes = []
    coverage = covered / invested if invested > 0 else 0.0
    if missing:
        notes.append(
            f"calcolo parziale: coperto il {coverage:.0%} dell'investito; esclusi "
            + ", ".join(missing)
        )
    return Scenario(
        kind="storico",
        name=name,
        assumption=assumption,
        start=start,
        end=end,
        impact=impact,
        impact_eur=impact * nav,
        coverage=coverage,
        benchmark_move=bmove,
        rows=rows,
        notes=notes,
    )


# --- scenari ipotetici -----------------------------------------------------------------------


def fx_scenario(
    weights: Mapping[str, float], currencies: Mapping[str, str], shock: float, nav: float
) -> Scenario:
    move = 1 / (1 + shock) - 1
    rows = [
        Impact(
            instrument=inst,
            weight=w,
            move=0.0 if currencies[inst] == "EUR" else move,
            contribution=0.0 if currencies[inst] == "EUR" else w * move,
        )
        for inst, w in sorted(weights.items(), key=lambda kv: -kv[1])
    ]
    impact = sum(r.contribution for r in rows)
    verb = "si apprezza" if shock > 0 else "si deprezza"
    foreign = sorted({c for c in currencies.values() if c != "EUR"})
    notes = [] if foreign else ["nessun titolo in valuta estera: il cambio non incide"]
    return Scenario(
        kind="cambio",
        name=f"Euro {shock:+.0%} contro le altre valute",
        assumption=(
            f"l'euro {verb} del {abs(shock):.0%} contro tutte le valute; prezzi locali "
            f"invariati, i titoli in valuta estera valgono {_it(move * 100)}% in euro"
        ),
        impact=impact,
        impact_eur=impact * nav,
        coverage=1.0,
        rows=rows,
        notes=notes,
    )


def market_scenario(
    weights: Mapping[str, float],
    week_ends: Sequence[date],
    weekly: Mapping[str, np.ndarray],
    bench_weekly: np.ndarray | None,
    shock: float,
    nav: float,
    bench_label: str | None,
) -> Scenario:
    name = f"Mercato {shock:+.0%}"
    if bench_weekly is None or bench_label is None:
        return Scenario(
            kind="mercato",
            name=name,
            assumption="serve un benchmark nel file del portafoglio",
            impact=None,
            impact_eur=None,
            coverage=None,
            rows=[],
            reason="nessun benchmark indicato o senza prezzi comuni ai titoli",
        )
    if len(week_ends) < MIN_WEEKS:
        return Scenario(
            kind="mercato",
            name=name,
            assumption="",
            impact=None,
            impact_eur=None,
            coverage=None,
            rows=[],
            reason=f"{len(week_ends)} settimane comuni: ne servono almeno {MIN_WEEKS}",
        )
    if float(np.var(bench_weekly)) < 1e-12:
        return Scenario(
            kind="mercato",
            name=name,
            assumption="",
            impact=None,
            impact_eur=None,
            coverage=None,
            rows=[],
            reason="il benchmark non si e' mosso nel periodo: beta non stimabile",
        )
    rows = []
    for inst, w in sorted(weights.items(), key=lambda kv: -kv[1]):
        b, se = _slope(weekly[inst], bench_weekly)
        rows.append(
            Impact(
                instrument=inst,
                weight=w,
                move=b * shock,
                contribution=w * b * shock,
                sensitivity=b,
                std_error=se,
            )
        )
    impact = sum(r.contribution for r in rows)
    beta_p = sum(r.weight * (r.sensitivity or 0.0) for r in rows)
    return Scenario(
        kind="mercato",
        name=name,
        assumption=(
            f"il benchmark ({bench_label}) perde il {abs(shock):.0%} in euro; ogni titolo si "
            f"muove di beta x {shock:+.0%}, beta su {len(week_ends)} rendimenti settimanali "
            f"in euro dal {week_ends[0]} al {week_ends[-1]}"
        ),
        impact=impact,
        impact_eur=impact * nav,
        coverage=1.0,
        rows=rows,
        notes=[f"beta del portafoglio verso il benchmark: {_it(beta_p, sign=False)}"],
    )


def rates_scenario(
    weights: Mapping[str, float],
    currencies: Mapping[str, str],
    week_ends: Sequence[date],
    weekly: Mapping[str, np.ndarray],
    yields: Mapping[str, Sequence[tuple[date, float]]],
    yield_labels: Mapping[str, str],
    shock_bp: float,
    nav: float,
) -> Scenario:
    shock_pp = shock_bp / 100
    name = f"Tassi a 10 anni {shock_bp:+.0f} punti base"
    rows: list[Impact] = []
    notes: list[str] = []
    missing: list[str] = []
    covered = 0.0
    changes = {c: _yield_changes(week_ends, y) for c, y in yields.items()}
    for inst, w in sorted(weights.items(), key=lambda kv: -kv[1]):
        ch = changes.get(currencies[inst])
        if ch is None:
            missing.append(f"{inst} (nessun tasso per {currencies[inst]})")
            rows.append(Impact(instrument=inst, weight=w, move=None, contribution=0.0))
            continue
        idx = [i for i, c in enumerate(ch) if c is not None]
        if len(idx) < MIN_WEEKS:
            missing.append(f"{inst} ({len(idx)} settimane con il tasso)")
            rows.append(Impact(instrument=inst, weight=w, move=None, contribution=0.0))
            continue
        x = np.array([ch[i] for i in idx], dtype=np.float64)
        if float(np.var(x)) < 1e-12:
            missing.append(f"{inst} (tasso senza variazioni nel periodo)")
            rows.append(Impact(instrument=inst, weight=w, move=None, contribution=0.0))
            continue
        y = weekly[inst][idx]
        b, se = _slope(y, x)
        covered += w
        rows.append(
            Impact(
                instrument=inst,
                weight=w,
                move=b * shock_pp,
                contribution=w * b * shock_pp,
                sensitivity=b,
                std_error=se,
            )
        )
    invested = sum(weights.values())
    weak = [
        r.instrument
        for r in rows
        if r.sensitivity is not None and r.std_error and abs(r.sensitivity / r.std_error) < LOW_T
    ]
    if weak:
        notes.append(
            f"sensibilita' statisticamente deboli (|t| < {LOW_T:.0f}): {', '.join(weak)}; "
            "il legame tra azioni e tassi cambia nel tempo"
        )
    if missing:
        notes.append("esclusi: " + ", ".join(missing))
    labels = ", ".join(f"{c}: {yield_labels[c]}" for c in sorted(yields))
    assumption = (
        f"i rendimenti a 10 anni salgono di {shock_bp:.0f} punti base ({labels}); effetto = "
        "sensibilita' settimanale stimata sugli ultimi 2 anni x shock (stima di bassa "
        "affidabilita')"
    )
    if covered <= 0:
        return Scenario(
            kind="tassi",
            name=name,
            assumption=assumption,
            impact=None,
            impact_eur=None,
            coverage=0.0,
            rows=rows,
            reason="nessun titolo con abbastanza dati sui tassi",
            notes=notes,
        )
    impact = sum(r.contribution for r in rows)
    return Scenario(
        kind="tassi",
        name=name,
        assumption=assumption,
        impact=impact,
        impact_eur=impact * nav,
        coverage=covered / invested if invested > 0 else 0.0,
        rows=rows,
        notes=notes,
    )


# --- esposizioni -----------------------------------------------------------------------------


def concentration(weights: Mapping[str, float], limit: float) -> Concentration:
    held = {k: v for k, v in weights.items() if v > 0}
    total = sum(held.values())
    shares = [v / total for v in held.values()] if total > 0 else []
    hhi = float(sum(s * s for s in shares))
    ordered = sorted(held.items(), key=lambda kv: -kv[1])
    return Concentration(
        positions=len(held),
        herfindahl=hhi,
        effective_positions=1 / hhi if hhi > 0 else 0.0,
        largest=ordered[0] if ordered else ("", 0.0),
        top3_share=float(sum(v for _, v in ordered[:3])),
        over_limit=[(k, v) for k, v in ordered if v > limit + 1e-9],
    )


def monthly_from_daily(
    days: Sequence[date], daily: Sequence[float], end: date
) -> list[tuple[date, float]]:
    """Rendimenti mensili composti; solo mesi completi (ultima seduta entro 6 giorni dalla
    fine del mese, mese concluso entro ``end``)."""
    out: list[tuple[date, float]] = []
    cur: tuple[int, int] | None = None
    acc = 1.0
    last_day: date | None = None
    first = True

    def close() -> None:
        if cur is None or last_day is None:
            return
        y, m = cur
        nxt = date(y + m // 12, m % 12 + 1, 1)
        month_end = date.fromordinal(nxt.toordinal() - 1)
        if not first and month_end <= end and (month_end - last_day).days <= MONTH_END_MAX_GAP:
            out.append((month_end, acc - 1))

    for d, r in zip(days, daily, strict=True):
        k = (d.year, d.month)
        if k != cur:
            if cur is not None:
                close()
                first = False
            cur, acc = k, 1.0
        acc *= 1 + r
        last_day = d
    close()
    return out


def factor_exposure(
    days: Sequence[date],
    port_daily: Sequence[float],
    end: date,
    usd_per_eur: Sequence[tuple[date, float]],
    factors: Mapping[date, Mapping[str, float]],
    region: str,
) -> tuple[FactorExposure | None, str | None]:
    """Regressione FF5 + momentum dei rendimenti mensili del portafoglio di oggi, convertiti
    in dollari con il cambio BCE di fine mese (i fattori di French sono in dollari)."""
    monthly = monthly_from_daily(days, port_daily, end)
    fx_days = [d for d, _ in usd_per_eur]
    fx_vals = [v for _, v in usd_per_eur]

    def fx_at(d: date) -> float | None:
        j = bisect_right(fx_days, d)
        if not j or (d - fx_days[j - 1]).days > EDGE_MAX_LAG_DAYS:
            return None
        return fx_vals[j - 1]

    rows: list[tuple[date, float, Mapping[str, float]]] = []
    for d, r in monthly:
        prev_end = date(d.year, d.month, 1).toordinal() - 1
        x0, x1 = fx_at(date.fromordinal(prev_end)), fx_at(d)
        f = factors.get(d)
        if x0 is None or x1 is None or f is None or "RF" not in f:
            continue
        rows.append((d, (1 + r) * x1 / x0 - 1, f))
    names = ("Mkt-RF", "SMB", "HML", "RMW", "CMA", "Mom")
    rows = [x for x in rows if all(n in x[2] for n in names)]
    if not rows:
        return None, "nessun mese con rendimenti del portafoglio e fattori Fama-French insieme"
    try:
        reg = factor_regression(
            [r - f["RF"] for _, r, f in rows],
            {n: [f[n] for _, _, f in rows] for n in names},
            "ff5_mom",
        )
    except ValueError as e:
        return None, str(e)
    return FactorExposure(region=region, start=rows[0][0], end=rows[-1][0], regression=reg), None


# --- insieme ---------------------------------------------------------------------------------


def _levels(data: BacktestData, inst: str, end: date) -> tuple[list[date], list[float]]:
    lv, _ = eur_levels(data, inst, end)
    days = sorted(lv)
    return days, [lv[d] for d in days]


def compute_stress(
    data: BacktestData,
    weights: Mapping[str, float],
    nav_eur: float,
    end: date,
    spec: StressSpec,
    bench_weights: Mapping[str, float] | None = None,
    yields: Mapping[str, Sequence[tuple[date, float]]] | None = None,
    yield_labels: Mapping[str, str] | None = None,
    usd_per_eur: Sequence[tuple[date, float]] = (),
    factors: Mapping[str, Mapping[date, Mapping[str, float]]] | None = None,
) -> tuple[StressReport | None, str | None]:
    """``weights``: pesi investiti a fine periodo; ``yields``: tasso a 10 anni in punti
    percentuali per valuta; ``factors``: fattori mensili (decimali) per regione."""
    held = {k: v for k, v in weights.items() if v > 0}
    if not held:
        return None, "nessuna posizione aperta: solo liquidita'"
    bench_weights = dict(bench_weights or {})
    notes: list[str] = []
    currencies = {k: data.instruments[k].currency for k in held}
    levels = {k: _levels(data, k, end) for k in held}
    bench_levels = {k: _levels(data, k, end) for k in bench_weights if k in data.instruments}

    scenarios = [
        historical_scenario(held, levels, bench_levels, bench_weights, name, start, stop, nav_eur)
        for name, start, stop in spec.historical()
        if stop <= end
    ]

    # beta e tassi su rendimenti settimanali comuni (ultimi 2 anni)
    names = sorted(held)
    bench_ok = bool(bench_weights) and set(bench_weights) <= set(data.instruments)
    cols = names + ([b for b in sorted(bench_weights) if b not in held] if bench_ok else [])
    week_ends: list[date] = []
    weekly: dict[str, np.ndarray] = {}
    bench_weekly = None
    try:
        days, m, _ = return_matrix(data, cols, end, BETA_WINDOW_DAYS)
        week_ends, wm = weekly_returns(days, m)
        weekly = {k: wm[:, i] for i, k in enumerate(cols)}
        if bench_ok:
            bw = np.zeros(len(days))
            for b, w in bench_weights.items():
                bw += w * m[:, cols.index(b)]
            _, bwm = weekly_returns(days, bw.reshape(-1, 1))
            bench_weekly = bwm[:, 0]
    except ValueError as e:
        notes.append(f"beta e tassi non stimabili: {e}")
    label = (
        " + ".join(f"{w:.0%} {k}" for k, w in sorted(bench_weights.items(), key=lambda x: -x[1]))
        if bench_ok
        else None
    )
    if weekly:
        scenarios.append(
            market_scenario(held, week_ends, weekly, bench_weekly, spec.mercato, nav_eur, label)
        )
    for shock in (spec.cambio, -spec.cambio):
        scenarios.append(fx_scenario(held, currencies, shock, nav_eur))
    if not yields:
        scenarios.append(
            Scenario(
                kind="tassi",
                name=f"Tassi a 10 anni {spec.tassi_pb:+.0f} punti base",
                assumption="",
                impact=None,
                impact_eur=None,
                coverage=None,
                rows=[],
                reason="nessuna serie dei tassi a 10 anni (la scaricano i job notturni)",
            )
        )
    elif weekly:
        scenarios.append(
            rates_scenario(
                held,
                currencies,
                week_ends,
                weekly,
                yields,
                yield_labels or {c: c for c in yields},
                spec.tassi_pb,
                nav_eur,
            )
        )

    conc = concentration(held, spec.limite_titolo)

    # fattori: portafoglio di oggi su fino a 10 anni comuni
    fx_reason: str | None = None
    exposure: FactorExposure | None = None
    usd_w = sum(w for k, w in held.items() if currencies[k] == "USD")
    region = spec.regione_fattori or ("US" if usd_w >= sum(held.values()) / 2 else "Europe")
    table = (factors or {}).get(region)
    if not table:
        fx_reason = f"fattori Fama-French ({region}) non disponibili: li scarica il job notturno"
    elif not usd_per_eur:
        fx_reason = "manca il cambio EUR/USD per convertire i rendimenti in dollari"
    else:
        try:
            days, m, _ = return_matrix(data, names, end, FACTOR_WINDOW_DAYS)
            wv = np.array([held[k] for k in names])
            exposure, fx_reason = factor_exposure(
                days, [float(x) for x in m @ wv], end, usd_per_eur, table, region
            )
        except ValueError as e:
            fx_reason = str(e)
    if exposure is not None and exposure.regression.months < FACTOR_WINDOW_DAYS // 21:
        notes.append(
            f"fattori su {exposure.regression.months} mesi: limitati dal titolo con lo "
            "storico piu' corto"
        )
    return (
        StressReport(
            end=end,
            nav_eur=nav_eur,
            scenarios=scenarios,
            concentration=conc,
            factors=exposure,
            factors_reason=fx_reason,
            notes=notes,
        ),
        None,
    )
