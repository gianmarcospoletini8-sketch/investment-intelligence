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

CALIBRATION_VERSION = "1.0"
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
    if len(pairs) >= 10:
        res = sps.spearmanr([a for a, _ in pairs], [b for _, b in pairs])
        rho, p = float(res.statistic), float(res.pvalue)
        if math.isnan(rho):
            rho = p = None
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
        findings=[],
    )
    return cal.model_copy(update={"findings": findings(cal)})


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
    return out
