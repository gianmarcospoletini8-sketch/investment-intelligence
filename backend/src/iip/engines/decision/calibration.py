"""Taratura storica delle regole di acquisto (ADR 0031).

La piattaforma rigioca le schede decisionali alla fine di ogni mese del passato, con i
soli dati noti allora, e ricava l'azione del piano (ADR 0030). Qui, con funzioni pure,
si misura:

- **frequenza**: quante volte ogni azione sarebbe uscita, per anno e per titolo;
- **distanza dall'ingresso**: di quanto il prezzo stava sopra (o sotto) il prezzo di
  ingresso. Se resta quasi sempre molto sopra, le regole non dicono mai "compra";
- **cosa e' successo dopo**: rendimento totale a 12 mesi del titolo e differenza con il
  suo indice di riferimento, per azione;
- **e se**: quante occasioni ci sarebbero state con un prezzo di ingresso piu' alto di
  10, 20, 30 o 40 punti, e con quale risultato medio. Serve a scegliere le soglie con i
  dati, non a occhio;
- **la distanza dice qualcosa?** correlazione di rango (Spearman) tra distanza
  dall'ingresso e rendimento in eccesso a 12 mesi: se e' negativa, piu' il titolo e'
  vicino o sotto l'ingresso, meglio e' andato dopo.

Limiti: universo di oggi (chi e' uscito dal mercato non c'e'), osservazioni mensili dello
stesso titolo sovrapposte (12 mesi in avanti), pochi titoli: i numeri sono indizi, non
prove statistiche.
"""

from __future__ import annotations

import math
import statistics
from collections import Counter, defaultdict
from collections.abc import Sequence
from datetime import date

from pydantic import BaseModel, ConfigDict
from scipy import stats as sps

from iip.engines.decision.plan import ACTION_LABELS, Action

CALIBRATION_VERSION = "1.1"  # 1.1: segnali alternativi a confronto
WHAT_IF_STEPS = (0.0, 0.10, 0.20, 0.30, 0.40)  # ingresso piu' alto di ... (quota)


class Observation(BaseModel):
    model_config = ConfigDict(frozen=True)

    as_of: date
    instrument: str
    action: Action
    distance_to_entry: float | None  # prezzo / ingresso - 1
    quality: str | None
    confidence: str | None
    judgment: str
    fwd_return: float | None  # rendimento totale a 12 mesi (None = non ancora noto)
    fwd_excess: float | None  # meno l'indice di riferimento del titolo
    # per i segnali alternativi (tutti noti alla data)
    sector: str | None = None
    price: float | None = None
    pe: float | None = None
    fcf_yield: float | None = None
    momentum: float | None = None  # andamento 12-1
    above_sma200: float | None = None  # prezzo / media a 200 giorni - 1
    quality_score: float | None = None  # pilastro qualita' 0-100
    zone: str | None = None  # zona della scheda (judge.Zone), per le regole di vendita


class Outcome(BaseModel):
    model_config = ConfigDict(frozen=True)

    n: int
    n_with_outcome: int
    mean_return: float | None
    median_return: float | None
    mean_excess: float | None
    hit_rate: float | None  # quota con rendimento in eccesso positivo


class WhatIf(BaseModel):
    model_config = ConfigDict(frozen=True)

    entry_raised_by: float  # 0.10 = ingresso piu' alto di 10 punti
    buys: int  # osservazioni che sarebbero state "compra"
    share: float  # quota delle osservazioni valutabili
    months_with_buy: int
    outcome: Outcome


class SignalResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    key: str
    label: str
    rule: str
    buys: int
    share: float
    months_with_buy: int
    instruments: int  # titoli diversi con almeno un segnale
    top_instruments: list[str]  # i titoli con piu' segnali
    outcome: Outcome
    first_half_excess: float | None
    second_half_excess: float | None
    stable: bool  # meglio di tutte le schede in entrambe le meta' del periodo
    usable: int  # schede su cui il segnale si poteva calcolare


class Calibration(BaseModel):
    model_config = ConfigDict(frozen=True)

    start: date | None
    end: date | None
    months: int
    observations: int
    evaluable: int
    by_action: dict[str, int]
    by_year: dict[str, dict[str, int]]
    by_instrument: dict[str, dict[str, float | int | None]]
    distance_quantiles: dict[str, float | None]
    outcome_by_action: dict[str, Outcome]
    outcome_all: Outcome
    what_if: list[WhatIf]
    spearman: float | None
    spearman_p: float | None
    spearman_n: int
    signals: list[SignalResult] = []
    best_signal: str | None = None
    findings: list[str]
    version: str = CALIBRATION_VERSION


def outcome(obs: Sequence[Observation]) -> Outcome:
    rets = [o.fwd_return for o in obs if o.fwd_return is not None]
    exc = [o.fwd_excess for o in obs if o.fwd_excess is not None]
    return Outcome(
        n=len(obs),
        n_with_outcome=len(rets),
        mean_return=statistics.fmean(rets) if rets else None,
        median_return=statistics.median(rets) if rets else None,
        mean_excess=statistics.fmean(exc) if exc else None,
        hit_rate=sum(1 for x in exc if x > 0) / len(exc) if exc else None,
    )


def _quantile(xs: Sequence[float], q: float) -> float | None:
    if not xs:
        return None
    s = sorted(xs)
    pos = q * (len(s) - 1)
    lo, hi = math.floor(pos), math.ceil(pos)
    return s[lo] + (s[hi] - s[lo]) * (pos - lo)


def _buy_eligible(o: Observation, raised: float) -> bool:
    """Sarebbe stato "compra" con un ingresso piu' alto di ``raised`` (stesse regole di
    qualita' e confidenza del piano)."""
    if o.distance_to_entry is None or o.action is Action.NA:
        return False
    if o.quality == "bassa" or o.confidence == "bassa":
        return False
    # prezzo <= ingresso x (1 + raised)  <=>  distanza <= raised
    return o.distance_to_entry <= raised + 1e-12


def _pct(x: float | None) -> str:
    return "n.d." if x is None else f"{x * 100:.0f}%".replace(".", ",")


def calibrate(obs: Sequence[Observation]) -> Calibration:
    dates = sorted({o.as_of for o in obs})
    evaluable = [o for o in obs if o.action is not Action.NA]
    by_action = Counter(ACTION_LABELS[o.action] for o in obs)
    by_year: dict[str, Counter[str]] = defaultdict(Counter)
    for o in obs:
        by_year[str(o.as_of.year)][ACTION_LABELS[o.action]] += 1
    by_inst: dict[str, dict[str, float | int | None]] = {}
    for iid in sorted({o.instrument for o in obs}):
        mine = [o for o in obs if o.instrument == iid]
        d = [o.distance_to_entry for o in mine if o.distance_to_entry is not None]
        by_inst[iid] = {
            "osservazioni": len(mine),
            "compra": sum(1 for o in mine if o.action is Action.BUY),
            "verifica": sum(1 for o in mine if o.action is Action.WATCH),
            "non_valutabile": sum(1 for o in mine if o.action is Action.NA),
            "distanza_mediana": statistics.median(d) if d else None,
            "distanza_minima": min(d) if d else None,
        }
    dist = [o.distance_to_entry for o in evaluable if o.distance_to_entry is not None]
    quant = {
        "min": min(dist) if dist else None,
        "p10": _quantile(dist, 0.10),
        "p25": _quantile(dist, 0.25),
        "mediana": _quantile(dist, 0.50),
        "p75": _quantile(dist, 0.75),
    }
    out_by_action = {
        ACTION_LABELS[a]: outcome([o for o in obs if o.action is a])
        for a in (Action.BUY, Action.WATCH, Action.NO)
    }
    what_if = []
    for raised in WHAT_IF_STEPS:
        hits = [o for o in evaluable if _buy_eligible(o, raised)]
        what_if.append(
            WhatIf(
                entry_raised_by=raised,
                buys=len(hits),
                share=len(hits) / len(evaluable) if evaluable else 0.0,
                months_with_buy=len({o.as_of for o in hits}),
                outcome=outcome(hits),
            )
        )
    pairs = [
        (o.distance_to_entry, o.fwd_excess)
        for o in evaluable
        if o.distance_to_entry is not None and o.fwd_excess is not None
    ]
    rho = p = None
    if len(pairs) >= 10 and len({a for a, _ in pairs}) > 1 and len({b for _, b in pairs}) > 1:
        res = sps.spearmanr([a for a, _ in pairs], [b for _, b in pairs])
        rho, p = float(res.statistic), float(res.pvalue)
        if math.isnan(rho):
            rho = p = None
    signals, best = compare_signals(obs, outcome(evaluable).mean_excess)
    cal = Calibration(
        start=dates[0] if dates else None,
        end=dates[-1] if dates else None,
        months=len(dates),
        observations=len(obs),
        evaluable=len(evaluable),
        by_action=dict(by_action),
        by_year={y: dict(c) for y, c in sorted(by_year.items())},
        by_instrument=by_inst,
        distance_quantiles=quant,
        outcome_by_action=out_by_action,
        outcome_all=outcome(evaluable),
        what_if=what_if,
        spearman=rho,
        spearman_p=p,
        spearman_n=len(pairs),
        signals=signals,
        best_signal=best,
        findings=[],
    )
    return cal.model_copy(update={"findings": findings(cal)})


# --- segnali alternativi -----------------------------------------------------------------

HISTORY_MIN = 24  # osservazioni precedenti per il percentile rispetto alla propria storia
CHEAP_PERCENTILE = 0.80  # rendimento degli utili nel 20% piu' alto della propria storia
CYCLE_MIN = 36  # mesi di utili per la media del ciclo
CYCLE_MAX = 84
CYCLE_YIELD = 0.06  # utili medi / prezzo da 6% (prezzo fino a circa 17 volte gli utili medi)
MOMENTUM_QUALITY = 60.0  # pilastro qualita' minimo per "qualita' e andamento"
MIN_OUTCOMES = 30  # esiti minimi per scegliere un segnale

SIGNALS = {
    "dcf": (
        "Regole di oggi (DCF)",
        "prezzo al prezzo di ingresso o sotto, qualita' e confidenza non basse",
    ),
    "storia": (
        "Economico rispetto alla sua storia",
        "rendimento degli utili e del flusso di cassa nel 20% piu' alto dei suoi ultimi anni "
        "(almeno 24 mesi), qualita' e confidenza non basse",
    ),
    "ciclo": (
        "Utili medi del ciclo",
        "utili medi dei 3-7 anni precedenti pari ad almeno il 6% del prezzo (prezzo fino a "
        "circa 17 volte gli utili medi), qualita' e confidenza non basse",
    ),
    "qualita_andamento": (
        "Qualita' e andamento",
        "pilastro qualita' da 60 su 100, andamento a 12 mesi positivo e prezzo sopra la media "
        "a 200 giorni",
    ),
}


def _ok_quality(o: Observation) -> bool:
    return o.action is not Action.NA and o.quality != "bassa" and o.confidence != "bassa"


def _rank(value: float, past: Sequence[float]) -> float:
    """Quota dei valori passati sotto ``value`` (0 = minimo storico, 1 = massimo)."""
    return sum(1 for x in past if x < value) / len(past)


def signal_flags(obs: Sequence[Observation]) -> dict[str, list[bool | None]]:
    """Per ogni segnale e osservazione: True/False, o None se non calcolabile. Usa solo
    osservazioni dello stesso titolo a date precedenti (o uguali)."""
    return _signal_state(obs)[0]


# Regole "il segnale si spegne": con un margine rispetto all'acquisto, per non comprare e
# vendere di continuo intorno alla soglia.
EXIT_PERCENTILE = 0.5  # storia: rendimento degli utili tornato nella meta' bassa della storia
EXIT_CYCLE_YIELD = 0.04  # ciclo: prezzo oltre circa 25 volte gli utili medi (acquisto a 17)
EXIT_ZONES_DCF = {"prezzo_pieno", "sopra_bull"}  # DCF: prezzo sopra il valore Base
ABOVE_BULL = "sopra_bull"


def exit_flags(obs: Sequence[Observation]) -> dict[str, list[bool | None]]:
    """Per ogni segnale: True se a quella data il segnale "si e' spento" (vendere), False se
    no, None se non si sa (si tiene). Solo dati noti alla data."""
    _, rank, cyc = _signal_state(obs)
    out: dict[str, list[bool | None]] = {k: [None] * len(obs) for k in SIGNALS}
    for i, (o, r, c) in enumerate(zip(obs, rank, cyc, strict=True)):
        out["dcf"][i] = None if o.zone is None else o.zone in EXIT_ZONES_DCF
        out["storia"][i] = None if r is None else r < EXIT_PERCENTILE
        out["ciclo"][i] = None if c is None else c < EXIT_CYCLE_YIELD
        if o.momentum is not None and o.above_sma200 is not None:
            out["qualita_andamento"][i] = o.momentum < 0 or o.above_sma200 < 0
    return out


def above_bull_flags(obs: Sequence[Observation]) -> list[bool | None]:
    return [None if o.zone is None else o.zone == ABOVE_BULL for o in obs]


def _signal_state(
    obs: Sequence[Observation],
) -> tuple[dict[str, list[bool | None]], list[float | None], list[float | None]]:
    """Segnali di acquisto, percentile di convenienza (storia) e utili medi / prezzo (ciclo)."""
    flags: dict[str, list[bool | None]] = {k: [None] * len(obs) for k in SIGNALS}
    rank: list[float | None] = [None] * len(obs)
    cyc: list[float | None] = [None] * len(obs)
    by_inst: dict[str, list[int]] = defaultdict(list)
    for i, o in enumerate(obs):
        by_inst[o.instrument].append(i)
        flags["dcf"][i] = o.action is Action.BUY if o.action is not Action.NA else None
        if o.quality_score is not None and o.momentum is not None and o.above_sma200 is not None:
            flags["qualita_andamento"][i] = (
                o.action is not Action.NA
                and o.quality != "bassa"
                and o.quality_score >= MOMENTUM_QUALITY
                and o.momentum > 0
                and o.above_sma200 > 0
            )
    for idx in by_inst.values():
        idx.sort(key=lambda i: obs[i].as_of)
        eys: list[float] = []
        fys: list[float] = []
        eps: list[float] = []
        for i in idx:
            o = obs[i]
            ey = 1 / o.pe if o.pe not in (None, 0) else None
            fy = o.fcf_yield
            ranks = []
            if ey is not None and len(eys) >= HISTORY_MIN:
                ranks.append(_rank(ey, eys))
            if fy is not None and len(fys) >= HISTORY_MIN:
                ranks.append(_rank(fy, fys))
            if ranks:
                r = statistics.fmean(ranks)
                rank[i] = r
                flags["storia"][i] = r >= CHEAP_PERCENTILE and _ok_quality(o)
            if ey is not None:
                eys.append(ey)
            if fy is not None:
                fys.append(fy)
            if o.pe not in (None, 0) and o.price:
                eps.append(o.price / o.pe)
            window = eps[-CYCLE_MAX:]
            if len(window) >= CYCLE_MIN and o.price:
                normal = statistics.fmean(window) / o.price
                cyc[i] = normal
                flags["ciclo"][i] = normal >= CYCLE_YIELD and _ok_quality(o)
    return flags, rank, cyc


def compare_signals(
    obs: Sequence[Observation], base_excess: float | None
) -> tuple[list[SignalResult], str | None]:
    flags = signal_flags(obs)
    dates = sorted({o.as_of for o in obs})
    mid = dates[len(dates) // 2] if dates else None
    results = []
    for key, (label, rule) in SIGNALS.items():
        f = flags[key]
        usable = [o for o, x in zip(obs, f, strict=True) if x is not None]
        hits = [o for o, x in zip(obs, f, strict=True) if x]
        first = outcome([o for o in hits if mid is not None and o.as_of < mid]).mean_excess
        second = outcome([o for o in hits if mid is not None and o.as_of >= mid]).mean_excess
        first_all = outcome([o for o in usable if mid is not None and o.as_of < mid]).mean_excess
        second_all = outcome([o for o in usable if mid is not None and o.as_of >= mid]).mean_excess
        stable = (
            first is not None
            and second is not None
            and first_all is not None
            and second_all is not None
            and first > first_all
            and second > second_all
        )
        counts = Counter(o.instrument for o in hits)
        results.append(
            SignalResult(
                key=key,
                label=label,
                rule=rule,
                buys=len(hits),
                share=len(hits) / len(usable) if usable else 0.0,
                months_with_buy=len({o.as_of for o in hits}),
                instruments=len(counts),
                top_instruments=[f"{k} {v}" for k, v in counts.most_common(4)],
                outcome=outcome(hits),
                first_half_excess=first,
                second_half_excess=second,
                stable=stable,
                usable=len(usable),
            )
        )
    best = None
    candidates = [
        r
        for r in results
        if r.outcome.n_with_outcome >= MIN_OUTCOMES
        and r.stable
        and r.outcome.mean_excess is not None
        and (base_excess is None or r.outcome.mean_excess > base_excess)
    ]
    if candidates:
        best = max(candidates, key=lambda r: r.outcome.mean_excess or 0.0).key
    return results, best


def findings(c: Calibration) -> list[str]:
    """Conclusioni in parole semplici, solo dai numeri della taratura."""
    out: list[str] = []
    if c.evaluable == 0:
        return ["nessuna scheda valutabile nel periodo: taratura non possibile"]
    buys = c.by_action.get(ACTION_LABELS[Action.BUY], 0)
    share = buys / c.evaluable
    out.append(
        f'Con le regole di oggi "Compra a scaglioni" sarebbe uscito {buys} volte su '
        f"{c.evaluable} schede valutabili ({_pct(share)})."
    )
    med = c.distance_quantiles.get("mediana")
    if med is not None:
        out.append(
            f"Di solito il prezzo stava {_pct(med)} sopra il prezzo di ingresso (mediana); "
            f"nel 10% dei casi piu' vicini, {_pct(c.distance_quantiles.get('p10'))}."
        )
    if share < 0.02:
        out.append(
            "Le regole sono quasi sempre ferme: il prezzo di ingresso e' troppo basso rispetto "
            "ai prezzi reali di questi titoli."
        )
    if c.spearman is not None and c.spearman_p is not None:
        if c.spearman < 0 and c.spearman_p < 0.05:
            out.append(
                "La distanza dall'ingresso ha funzionato: piu' il prezzo era vicino o sotto, "
                "meglio e' andato il titolo nei 12 mesi dopo rispetto al suo indice."
            )
        elif c.spearman_p >= 0.05:
            out.append(
                "La distanza dall'ingresso non ha mostrato un legame chiaro con i rendimenti "
                "dei 12 mesi dopo (risultato non significativo)."
            )
        else:
            out.append(
                "Attenzione: i titoli piu' lontani dall'ingresso sono andati meglio dopo. "
                "Il valore di riferimento potrebbe sottostimare le aziende migliori."
            )
    base = c.outcome_all.mean_excess
    for w in c.what_if[1:]:
        if w.outcome.mean_excess is None or base is None:
            continue
        better = w.outcome.mean_excess > base
        out.append(
            f"Con l'ingresso {_pct(w.entry_raised_by)} piu' alto: {w.buys} occasioni "
            f"({_pct(w.share)} delle schede), rendimento in eccesso medio a 12 mesi "
            f"{_pct(w.outcome.mean_excess)} contro {_pct(base)} di tutte le schede"
            f"{' (meglio della media)' if better else ' (non meglio della media)'}."
        )
    if c.signals:
        if c.best_signal is None:
            out.append(
                "Nessun segnale ha battuto la media di tutte le schede in modo stabile (in "
                "entrambe le meta' del periodo e con almeno 30 esiti): meglio non affidarsi "
                'a nessuno per dire "compra".'
            )
        else:
            r = next(x for x in c.signals if x.key == c.best_signal)
            out.append(
                f'Il segnale migliore e\' "{r.label}": {r.buys} occasioni su {r.instruments} '
                f"titoli, {_pct(r.outcome.mean_excess)} rispetto all'indice a 12 mesi, meglio "
                "della media in entrambe le meta' del periodo."
            )
    return out
