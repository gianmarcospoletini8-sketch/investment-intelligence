"""Strategie della libreria "Strategie d'investimento" (ADR 0100). Funzioni pure.

Due gruppi, con regole copiate dalla ricerca originale e fissate **prima** di vedere i
risultati (nessun numero scelto sul passato; i pochi adattamenti ai dati gratuiti sono
scritti qui e nelle schede di ``config/strategie``):

Repliche della letteratura
1. ``bassa_volatilita``: a fine trimestre i 40 titoli (circa il 20% di quelli nell'indice,
   come l'S&P 500 Low Volatility Index tiene 100 titoli su 500) con la volatilita'
   giornaliera dei 12 mesi piu' bassa, a pesi uguali (Blitz-van Vliet 2007; Frazzini-Pedersen
   2014);
2. ``conservativa``: la meta' meno volatile, poi la media dei ranghi di momentum 12-1 e valore
   (rendimento degli utili e del free cash flow al posto del rendimento per l'azionista, che
   i dati storici gratuiti non hanno); i 20 migliori (un quinto della meta' calma, come i
   100 su 500 dell'originale), ogni trimestre (Blitz-van Vliet 2018);
3. ``formula_magica``: media dei ranghi di rendimento degli utili (1/PE) e qualita' della
   scheda (che parte dal ritorno sul capitale); i 30 migliori, ricambiati ogni dicembre
   (Greenblatt 2005);
4. ``tendenza_10_mesi``: ``SPY`` se il fine mese e' sopra la media degli ultimi 10 fine mese,
   altrimenti ``SHY`` (Faber 2007);
5. ``momentum_doppio``: se ``SPY`` a 12 mesi rende meno di ``SHY`` -> obbligazioni (``AGG``,
   o ``IEF``); altrimenti il piu' forte a 12 mesi fra ``SPY`` ed ``EFA`` (Antonacci 2014);
6. ``volatilita_obiettivo``: quota in ``SPY`` = 15% / volatilita' dei 21 giorni di Borsa
   prima del fine mese, al massimo 100% e arrotondata al 5%; il resto in ``SHY``
   (Moreira-Muir 2017; 15% = volatilita' storica di lungo periodo dell'S&P 500, senza leva);
7. ``parita_rischio``: ``SPY TLT GLD DBC`` con pesi inversi alla volatilita' giornaliera dei
   12 mesi, ogni mese (All Weather semplificato, senza leva; Asness-Frazzini-Pedersen 2012).

Nuove combinazioni (costruite sulle schede, una ragione scritta per ognuna)
8. ``fattori_con_tendenza``: la Multifattore quando ``SPY`` e' sopra la media dei 10 mesi,
   altrimenti ``SHY``: i premi dei fattori senza le grandi discese del mercato;
9. ``difesa_attiva``: 50% bassa volatilita' + 50% momentum doppio: scelta dei titoli
   difensiva e uscita dal mercato nelle discese lunghe, due difese che si sommano;
10. ``bilanciere``: 50% momentum + 50% bassa volatilita': due premi documentati che si
    muovono in modo diverso (il momentum attacca, la bassa volatilita' difende).

Solo prova (2.2), fuori dal satellite finche' l'utente non decide se accettare la leva
11. ``leva_con_tendenza``: ``SSO`` (ETF S&P 500 a leva 2x giornaliera) se a fine mese ``SPY``
    chiude sopra la media dei suoi ultimi 200 giorni di Borsa, altrimenti ``SHY`` (Gayed e
    Bilello 2016, "Leverage for the Long Run"). Nella ricerca il controllo e' giornaliero:
    qui e' a fine mese come tutte le scelte della Taratura, con meno cambi e meno imposte,
    ma un crollo dentro il mese si prende per intero. I prezzi veri di ``SSO`` contengono
    gia' le spese e la perdita da ribilanciamento giornaliero della leva.
"""

from __future__ import annotations

import math
import statistics
from bisect import bisect_left, bisect_right
from collections.abc import Mapping, Sequence
from datetime import date, timedelta

from iip.engines.decision.strategies import (
    REBALANCE_MONTHS,
    Factors,
    Levels,
    Weights,
    _ranks,
    _trailing_12m,
    momentum,
)

LOW_VOL_TOP = 40
# 20 = un quinto della meta' calma, come nell'originale (100 su 500); con 40 servivano 40
# titoli calmi con momentum e valore insieme e la strategia non sceglieva mai (2.1)
CONSERVATIVE_TOP = 20
MAGIC_TOP = 30
MAGIC_MONTH = 12
VOL_DAYS = 365  # 12 mesi di prezzi giornalieri
VOL_MIN_OBS = 200
SHORT_VOL_OBS = 21
TREND_MONTHS = 10
TARGET_VOL = 0.15
TARGET_STEP = 0.05
RISKY = "SPY"
SAFE = "SHY"
INTL = "EFA"
BONDS = ("AGG", "IEF")
PARITY_ASSETS = ("SPY", "TLT", "GLD", "DBC")
PARITY_MIN = 3
TRADING_DAYS = 252
LEVERED = "SSO"  # ProShares Ultra S&P500, 2x giornaliero, dal 2006
SMA_DAYS = 200
STALE_PRICE_DAYS = 10  # ultimo prezzo giornaliero troppo lontano dal fine mese: non si sceglie

Daily = Mapping[str, Sequence[tuple[date, float]]]  # strumento -> prezzi giornalieri


def realized_vol(
    series: Sequence[tuple[date, float]], d: date, *, last: int | None = None
) -> float | None:
    """Volatilita' annua dei rendimenti giornalieri (logaritmici) fino a ``d`` compreso: degli
    ultimi 12 mesi o, con ``last``, degli ultimi ``last`` rendimenti."""
    if not series:
        return None
    days = [x[0] for x in series]
    hi = bisect_right(days, d)
    if last is not None:
        lo = max(0, hi - last - 1)
        need = last
    else:
        lo = bisect_left(days, d - timedelta(days=VOL_DAYS))
        need = VOL_MIN_OBS
    px = [p for _, p in series[lo:hi] if p > 0]
    rets = [math.log(b / a) for a, b in zip(px, px[1:], strict=False)]
    if len(rets) < need or len(rets) < 2:
        return None
    return statistics.stdev(rets) * math.sqrt(TRADING_DAYS)


def volatilities(
    dates: Sequence[date], members: Mapping[date, Sequence[str]], daily: Daily
) -> dict[date, dict[str, float]]:
    """Volatilita' dei 12 mesi dei titoli nell'indice, solo nei fine trimestre (e alla prima
    data), che sono le date in cui le strategie sui titoli scelgono."""
    out: dict[date, dict[str, float]] = {}
    for n, d in enumerate(dates):
        if n and d.month not in REBALANCE_MONTHS:
            continue
        vols = {}
        for s in members.get(d, []):
            v = realized_vol(daily.get(s, ()), d)
            if v is not None and v > 0:
                vols[s] = v
        out[d] = vols
    return out


def low_volatility(
    dates: Sequence[date],
    vols: Mapping[date, Mapping[str, float]],
    top: int = LOW_VOL_TOP,
) -> Weights:
    out: Weights = {}
    for d in dates:
        if out and d.month not in REBALANCE_MONTHS:
            continue
        v = vols.get(d, {})
        if len(v) < top:
            continue
        chosen = [s for s, _ in sorted(v.items(), key=lambda kv: (kv[1], kv[0]))[:top]]
        out[d] = dict.fromkeys(chosen, 1.0 / top)
    return out


def _value(f: Mapping[str, Factors], names: Sequence[str]) -> dict[str, float]:
    ey = {s: (1 / x.pe if x.pe > 0 else -1.0) for s in names if (x := f.get(s)) and x.pe}
    fcf = {s: x.fcf_yield for s in names if (x := f.get(s)) and x.fcf_yield is not None}
    r_ey, r_fcf = _ranks(ey), _ranks(fcf)
    return {
        s: statistics.fmean([r[s] for r in (r_ey, r_fcf) if s in r])
        for s in names
        if s in r_ey or s in r_fcf
    }


def conservative(
    dates: Sequence[date],
    levels: Levels,
    vols: Mapping[date, Mapping[str, float]],
    factors: Mapping[date, Mapping[str, Factors]],
    top: int = CONSERVATIVE_TOP,
) -> Weights:
    out: Weights = {}
    for i, d in enumerate(dates):
        if out and d.month not in REBALANCE_MONTHS:
            continue
        v = vols.get(d, {})
        calm = [s for s, _ in sorted(v.items(), key=lambda kv: (kv[1], kv[0]))[: len(v) // 2]]
        mom = {
            s: m for s in calm if s in levels and (m := momentum(levels[s], dates, i)) is not None
        }
        value = _value(factors.get(d, {}), list(mom))
        r_mom, r_val = _ranks(mom), _ranks(value)
        score = {s: (r_mom[s] + r_val[s]) / 2 for s in r_mom if s in r_val}
        if len(score) < top:
            continue
        chosen = [s for s, _ in sorted(score.items(), key=lambda kv: (-kv[1], kv[0]))[:top]]
        out[d] = dict.fromkeys(chosen, 1.0 / top)
    return out


def magic_formula(
    dates: Sequence[date],
    members: Mapping[date, Sequence[str]],
    factors: Mapping[date, Mapping[str, Factors]],
    top: int = MAGIC_TOP,
) -> Weights:
    out: Weights = {}
    for d in dates:
        if out and d.month != MAGIC_MONTH:
            continue
        f = factors.get(d, {})
        names = members.get(d, [])
        ey = {s: (1 / x.pe if x.pe > 0 else -1.0) for s in names if (x := f.get(s)) and x.pe}
        qual = {s: x.quality for s in names if (x := f.get(s)) and x.quality is not None}
        r_ey, r_q = _ranks(ey), _ranks(qual)
        score = {s: (r_ey[s] + r_q[s]) / 2 for s in r_ey if s in r_q}
        if len(score) < top:
            continue
        chosen = [s for s, _ in sorted(score.items(), key=lambda kv: (-kv[1], kv[0]))[:top]]
        out[d] = dict.fromkeys(chosen, 1.0 / top)
    return out


def above_trend(
    lv: Mapping[date, float], dates: Sequence[date], i: int, months: int = TREND_MONTHS
) -> bool | None:
    """Fine mese ``dates[i]`` sopra la media dei ``months`` fine mese (compreso questo)?"""
    if i < months - 1:
        return None
    window = [lv.get(x) or 0.0 for x in dates[i - months + 1 : i + 1]]
    if any(x <= 0 for x in window):
        return None
    return window[-1] > statistics.fmean(window)


def _safe(levels: Levels, d: date, safe: str = SAFE) -> dict[str, float]:
    return {safe: 1.0} if levels.get(safe, {}).get(d) else {}


def trend_following(
    dates: Sequence[date], levels: Levels, risky: str = RISKY, safe: str = SAFE
) -> Weights:
    out: Weights = {}
    for i, d in enumerate(dates):
        up = above_trend(levels.get(risky, {}), dates, i)
        if up is None:
            continue
        out[d] = {risky: 1.0} if up else _safe(levels, d, safe)
    return out


def dual_momentum(
    dates: Sequence[date],
    levels: Levels,
    us: str = RISKY,
    intl: str = INTL,
    cash: str = SAFE,
    bonds: Sequence[str] = BONDS,
) -> Weights:
    out: Weights = {}
    for i, d in enumerate(dates):
        r_us = _trailing_12m(levels.get(us, {}), dates, i)
        r_cash = _trailing_12m(levels.get(cash, {}), dates, i)
        if r_us is None or r_cash is None:
            continue
        if r_us <= r_cash:
            bond = next((b for b in bonds if levels.get(b, {}).get(d)), None)
            out[d] = {bond: 1.0} if bond else _safe(levels, d, cash)
            continue
        r_intl = _trailing_12m(levels.get(intl, {}), dates, i)
        out[d] = {intl if r_intl is not None and r_intl > r_us else us: 1.0}
    return out


def volatility_target(
    dates: Sequence[date],
    daily: Daily,
    levels: Levels,
    risky: str = RISKY,
    safe: str = SAFE,
    target: float = TARGET_VOL,
) -> Weights:
    out: Weights = {}
    for d in dates:
        vol = realized_vol(daily.get(risky, ()), d, last=SHORT_VOL_OBS)
        if vol is None or vol <= 0 or not levels.get(risky, {}).get(d):
            continue
        share = min(1.0, round(target / vol / TARGET_STEP) * TARGET_STEP)
        w = {risky: share}
        if share < 1 and levels.get(safe, {}).get(d):
            w[safe] = 1.0 - share
        out[d] = w
    return out


def risk_parity(
    dates: Sequence[date],
    daily: Daily,
    levels: Levels,
    assets: Sequence[str] = PARITY_ASSETS,
) -> Weights:
    out: Weights = {}
    for d in dates:
        inv = {}
        for a in assets:
            v = realized_vol(daily.get(a, ()), d)
            if v and levels.get(a, {}).get(d):
                inv[a] = 1.0 / v
        if len(inv) < PARITY_MIN:
            continue
        total = sum(inv.values())
        out[d] = {a: x / total for a, x in inv.items()}
    return out


def above_sma(
    series: Sequence[tuple[date, float]],
    days: Sequence[date],
    d: date,
    window: int = SMA_DAYS,
) -> bool | None:
    """Ultimo prezzo fino a ``d`` sopra la media degli ultimi ``window`` giorni di Borsa
    (compreso)? ``days``: le date di ``series``, gia' estratte."""
    hi = bisect_right(days, d)
    if hi < window or d - days[hi - 1] > timedelta(days=STALE_PRICE_DAYS):
        return None
    px = [p for _, p in series[hi - window : hi]]
    if any(p <= 0 for p in px):
        return None
    return px[-1] > statistics.fmean(px)


def leveraged_trend(
    dates: Sequence[date],
    daily: Daily,
    levels: Levels,
    index: str = RISKY,
    levered: str = LEVERED,
    safe: str = SAFE,
) -> Weights:
    series = daily.get(index, ())
    days = [x[0] for x in series]
    out: Weights = {}
    for d in dates:
        up = above_sma(series, days, d)
        if up is None:
            continue
        if up and not levels.get(levered, {}).get(d):
            continue  # ETF a leva senza prezzo quel giorno: nessuna scelta
        out[d] = {levered: 1.0} if up else _safe(levels, d, safe)
    return out


def _latest(w: Weights, d: date) -> dict[str, float] | None:
    past = [x for x in w if x <= d]
    return dict(w[max(past)]) if past else None


def trend_gate(
    dates: Sequence[date],
    inner: Weights,
    levels: Levels,
    risky: str = RISKY,
    safe: str = SAFE,
) -> Weights:
    """I pesi di ``inner`` quando ``risky`` e' sopra la media dei 10 mesi, altrimenti ``safe``.
    Si scrive una data solo quando l'obiettivo cambia."""
    out: Weights = {}
    last: dict[str, float] | None = None
    for i, d in enumerate(dates):
        up = above_trend(levels.get(risky, {}), dates, i)
        w = _latest(inner, d)
        if up is None or w is None:
            continue
        target = w if up else _safe(levels, d, safe)
        if target != last:
            out[d] = target
            last = target
    return out


def blend(parts: Sequence[tuple[Weights, float]]) -> Weights:
    """Miscela a quote fisse: a ogni data in cui una parte cambia, gli ultimi pesi di
    ciascuna per la sua quota (una parte che non ha ancora scelto non entra)."""
    out: Weights = {}
    for d in sorted({x for w, _ in parts for x in w}):
        latest = [(_latest(w, d), share) for w, share in parts]
        if any(cur is None for cur, _ in latest):
            continue
        mixed: dict[str, float] = {}
        for cur, share in latest:
            for k, v in (cur or {}).items():
                mixed[k] = mixed.get(k, 0.0) + v * share
        out[d] = mixed
    return out
