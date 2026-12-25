"""Strategie alternative ai segnali di acquisto, per provare a battere l'indice (ADR 0033).

Regole fissate prima di guardare i risultati (nessun parametro scelto sul passato); usano
solo i livelli di fine mese fino alla data della scelta e, per i titoli, solo quelli che a
quella data erano nell'S&P 500 (universo storico, ADR 0032):

1. ``momentum``: a fine marzo, giugno, settembre e dicembre si tengono, a pesi uguali, i 20
   titoli con l'andamento 12-1 piu' alto (livello di un mese fa / livello di 12 mesi fa - 1),
   l'anomalia piu' documentata nella letteratura (Jegadeesh-Titman 1993; Asness, Moskowitz,
   Pedersen 2013);
2. ``qualita_momentum``: come sopra, ma solo fra i titoli con il punteggio di qualita' della
   scheda (ROIC rispetto al costo del capitale, stabilita') nella meta' alta quel giorno;
3. ``rotazione_etf``: ogni mese i 3 ETF con l'andamento 12-1 piu' alto a pesi uguali; un ETF
   scelto con rendimento a 12 mesi negativo lascia la sua quota ai titoli di Stato USA
   (``IEF``), o alla liquidita' se mancano (momento assoluto, Antonacci 2014);
4. ``multifattore`` (1.1): a fine trimestre i 40 titoli con il punteggio combinato piu' alto,
   a pesi uguali; punteggio = media dei ranghi (0-1, fra i titoli nell'indice quel giorno) di
   qualita' (punteggio della scheda), valore (media dei ranghi di rendimento degli utili 1/PE
   e rendimento del free cash flow, piu' alto = piu' economico; PE negativo = il meno
   economico) e momentum 12-1; servono il momentum e almeno un'altra parte (Asness, Frazzini,
   Pedersen 2019; Fama-French);
5. ``maestri`` (1.2, ADR 0091): "copia i maestri". A ogni fine mese, per ogni grande gestore
   l'ultimo modulo 13F **depositato** entro quel giorno (non piu' vecchio di 9 mesi); dei suoi
   10 titoli piu' pesanti si somma il peso, gestore per gestore; si tengono a pesi uguali i 20
   titoli con la somma piu' alta (le "idee migliori" condivise, Cohen-Polk-Silli 2010). Si
   cambia solo quando cambia la lista (in pratica dopo i nuovi depositi, ogni trimestre);
6. ``nucleo_*``: 70% nell'S&P 500 (``SPY``) e 30% in una delle strategie sopra;
7. ``qualita_momentum_soglia`` (2.2): la Qualita' + momentum con una soglia fra comprare e
   tenere (Novy-Marx e Velikov 2016): si compra fra i primi 20, ma un titolo gia' tenuto
   resta finche' e' fra i primi 40 (``HOLD_RANK``, il doppio); i posti liberi vanno ai
   migliori non tenuti. Meno vendite vuol dire meno commissioni e meno imposte pagate
   ogni anno, che erano il freno principale.

L'andamento si misura anche sui 12 mesi prima del periodo simulato, cosi' la prima scelta
e' alla prima data; se una strategia non puo' ancora scegliere, i soldi restano nell'S&P 500.
Funzioni pure.
"""

from __future__ import annotations

import statistics
from collections.abc import Mapping, Sequence
from datetime import date
from typing import NamedTuple

STRATEGY_VERSION = "2.2"  # 1.1 multifattore; 1.2 maestri (13F); 2.0 libreria (ADR 0100)
# 2.1: formula conservativa con 20 titoli (con 40 non sceglieva mai)
# 2.2: qualita' + momentum con soglia; leva 2x con tendenza (solo prova)
TOP_STOCKS = 20
HOLD_RANK = 40  # soglia per tenere: il doppio dei titoli comprati (Novy-Marx e Velikov 2016)
TOP_ETFS = 3
TOP_MULTI = 40
REBALANCE_MONTHS = (3, 6, 9, 12)  # titoli: ribilanciamento trimestrale (meno commissioni)
MOMENTUM_MONTHS = 12
SKIP_MONTHS = 1
CORE_ETF = "SPY"
CORE_SHARE = 0.70
SAFE_ETF = "IEF"
# banda di ribilanciamento: con 20 titoli al 5% l'uno basta che un peso si sposti di 1 punto
BAND = 0.01

STRATEGY_LABELS = {
    "momentum": "Momentum: 20 titoli piu' forti",
    "qualita_momentum": "Qualita' + momentum",
    "rotazione_etf": "Rotazione fra gli ETF",
    "multifattore": "Multifattore: qualita' + valore + momentum (40 titoli)",
    "maestri": "Copia i maestri: 20 idee migliori dei grandi gestori (13F)",
    "nucleo_momentum": "70% S&P 500 + 30% momentum",
    "nucleo_qualita_momentum": "70% S&P 500 + 30% qualita' + momentum",
    "nucleo_rotazione_etf": "70% S&P 500 + 30% rotazione ETF",
    "nucleo_multifattore": "70% S&P 500 + 30% multifattore",
    "nucleo_maestri": "70% S&P 500 + 30% copia i maestri",
    # libreria "Strategie d'investimento" (ADR 0100, strategies_ext.py)
    "bassa_volatilita": "Bassa volatilita': 40 titoli meno volatili",
    "conservativa": "Formula conservativa: bassa volatilita' + momentum + valore",
    "formula_magica": "Formula magica: rendimento degli utili + qualita' (30 titoli)",
    "tendenza_10_mesi": "Tendenza a 10 mesi: S&P 500 o titoli di Stato brevi",
    "momentum_doppio": "Momentum doppio: S&P 500, resto del mondo o obbligazioni",
    "volatilita_obiettivo": "Volatilita' obiettivo 15%: S&P 500 + titoli di Stato brevi",
    "parita_rischio": "Parita' di rischio: azioni, Treasury lunghi, oro, materie prime",
    "fattori_con_tendenza": "Nuova: multifattore con filtro di tendenza",
    "difesa_attiva": "Nuova: 50% bassa volatilita' + 50% momentum doppio",
    "bilanciere": "Nuova: 50% momentum + 50% bassa volatilita'",
    "qualita_momentum_soglia": "Nuova: qualita' + momentum con soglia (meno vendite)",
    "leva_con_tendenza": "Leva 2x con tendenza: solo prova, rischio piu' alto",
}

Levels = Mapping[str, Mapping[date, float]]  # strumento -> fine mese -> livello
Weights = dict[date, dict[str, float]]


def momentum(lv: Mapping[date, float], dates: Sequence[date], i: int) -> float | None:
    """Andamento 12-1 alla data ``dates[i]``: livello di un mese fa / di 12 mesi fa - 1."""
    if i < MOMENTUM_MONTHS:
        return None
    a, b = lv.get(dates[i - MOMENTUM_MONTHS]), lv.get(dates[i - SKIP_MONTHS])
    if not a or not b or a <= 0:
        return None
    return b / a - 1


def _trailing_12m(lv: Mapping[date, float], dates: Sequence[date], i: int) -> float | None:
    if i < MOMENTUM_MONTHS:
        return None
    a, b = lv.get(dates[i - MOMENTUM_MONTHS]), lv.get(dates[i])
    if not a or not b or a <= 0:
        return None
    return b / a - 1


def stock_momentum(
    dates: Sequence[date],
    members: Mapping[date, Sequence[str]],
    levels: Levels,
    quality: Mapping[date, Mapping[str, float]] | None = None,
    top: int = TOP_STOCKS,
    hold: int | None = None,
) -> Weights:
    """Pesi a ogni data di ribilanciamento (fine trimestre; la prima data utile anche fuori
    trimestre). ``members``: titoli nell'indice a ogni data. ``quality``: punteggio di
    qualita' a ogni data; se dato, si tengono solo i titoli dalla mediana in su. ``hold``:
    un titolo gia' tenuto resta finche' e' fra i primi ``hold`` (soglia fra comprare e
    tenere); senza, si tengono sempre i primi ``top``."""
    out: Weights = {}
    held: list[str] = []
    for i, d in enumerate(dates):
        if out and d.month not in REBALANCE_MONTHS:
            continue
        ranked = [
            (m, s)
            for s in members.get(d, [])
            if s in levels and (m := momentum(levels[s], dates, i)) is not None
        ]
        if quality is not None:
            q = quality.get(d, {})
            scores = [q[s] for _, s in ranked if s in q]
            if not scores:
                continue
            med = statistics.median(scores)
            ranked = [(m, s) for m, s in ranked if s in q and q[s] >= med]
        if len(ranked) < top:
            continue
        order = [s for _, s in sorted(ranked, key=lambda x: (-x[0], x[1]))]
        keep = [s for s in order[:hold] if s in held] if hold else []
        chosen = keep + [s for s in order if s not in keep][: top - len(keep)]
        held = chosen
        out[d] = dict.fromkeys(chosen, 1.0 / top)
    return out


def _ranks(values: Mapping[str, float]) -> dict[str, float]:
    """Rango 0-1 (1 = valore piu' alto); a pari merito il rango medio."""
    if not values:
        return {}
    if len(values) == 1:
        return dict.fromkeys(values, 0.5)
    order = sorted(values.items(), key=lambda kv: kv[1])
    out: dict[str, float] = {}
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and order[j + 1][1] == order[i][1]:
            j += 1
        r = (i + j) / 2 / (len(order) - 1)
        for k in range(i, j + 1):
            out[order[k][0]] = r
        i = j + 1
    return out


class Factors(NamedTuple):
    quality: float | None
    pe: float | None
    fcf_yield: float | None


def multifactor(
    dates: Sequence[date],
    members: Mapping[date, Sequence[str]],
    levels: Levels,
    factors: Mapping[date, Mapping[str, Factors]],
    top: int = TOP_MULTI,
) -> Weights:
    """Pesi a fine trimestre: i ``top`` titoli con la media dei ranghi di qualita', valore e
    momentum piu' alta. ``factors``: dati della scheda di ogni titolo a ogni data."""
    out: Weights = {}
    for i, d in enumerate(dates):
        if out and d.month not in REBALANCE_MONTHS:
            continue
        f = factors.get(d, {})
        mom = {
            s: m
            for s in members.get(d, [])
            if s in levels and (m := momentum(levels[s], dates, i)) is not None
        }
        qual = {s: x.quality for s in mom if (x := f.get(s)) and x.quality is not None}
        ey = {
            s: (1 / x.pe if x.pe > 0 else -1.0) for s in mom if (x := f.get(s)) and x.pe is not None
        }
        fcf = {s: x.fcf_yield for s in mom if (x := f.get(s)) and x.fcf_yield is not None}
        r_ey, r_fcf = _ranks(ey), _ranks(fcf)
        value = {
            s: statistics.fmean([r[s] for r in (r_ey, r_fcf) if s in r])
            for s in mom
            if s in r_ey or s in r_fcf
        }
        parts = (_ranks(mom), _ranks(qual), _ranks(value))
        score = {
            s: statistics.fmean(vals)
            for s in mom
            if len(vals := [p[s] for p in parts if s in p]) >= 2
        }
        if len(score) < top:
            continue
        chosen = [s for s, _ in sorted(score.items(), key=lambda kv: (-kv[1], kv[0]))[:top]]
        out[d] = dict.fromkeys(chosen, 1.0 / top)
    return out


def etf_rotation(
    dates: Sequence[date],
    levels: Levels,
    candidates: Sequence[str],
    safe: str = SAFE_ETF,
    top: int = TOP_ETFS,
) -> Weights:
    """Ogni mese i ``top`` ETF piu' forti (12-1); chi ha 12 mesi negativi va su ``safe``."""
    out: Weights = {}
    for i, d in enumerate(dates):
        ranked = [
            (m, e)
            for e in candidates
            if e in levels and (m := momentum(levels[e], dates, i)) is not None
        ]
        if len(ranked) < top:
            continue
        w: dict[str, float] = {}
        for _, e in sorted(ranked, key=lambda x: (-x[0], x[1]))[:top]:
            r12 = _trailing_12m(levels[e], dates, i)
            dest = e
            if r12 is None or r12 <= 0:
                dest = safe if levels.get(safe, {}).get(d) else ""
            if dest:
                w[dest] = w.get(dest, 0.0) + 1.0 / top
        out[d] = w
    return out


MASTERS_PER_MANAGER = 10
MASTERS_TOP = 20
MASTERS_MIN = 10
MASTERS_MAX_AGE_DAYS = 270

# gestore -> depositi (giorno in cui il modulo e' diventato pubblico, ticker -> peso)
MasterFilings = Mapping[str, Sequence[tuple[date, Mapping[str, float]]]]


def copy_masters(
    dates: Sequence[date],
    filings: MasterFilings,
    levels: Levels,
    per_manager: int = MASTERS_PER_MANAGER,
    top: int = MASTERS_TOP,
) -> Weights:
    """Pesi quando cambia la lista dei titoli scelti dai depositi 13F noti a ogni data."""
    out: Weights = {}
    last: set[str] = set()
    for d in dates:
        score: dict[str, float] = {}
        for _, rows in sorted(filings.items()):
            known = [(k, w) for k, w in rows if k <= d and (d - k).days <= MASTERS_MAX_AGE_DAYS]
            if not known:
                continue
            _, weights = max(known, key=lambda x: x[0])
            usable = {t: w for t, w in weights.items() if levels.get(t, {}).get(d)}
            best = sorted(usable.items(), key=lambda kv: (-kv[1], kv[0]))[:per_manager]
            total = sum(w for _, w in best)
            for t, w in best:
                score[t] = score.get(t, 0.0) + (w / total if total > 0 else 0.0)
        if len(score) < MASTERS_MIN:
            continue
        chosen = {t for t, _ in sorted(score.items(), key=lambda kv: (-kv[1], kv[0]))[:top]}
        if chosen != last:
            out[d] = dict.fromkeys(sorted(chosen), 1.0 / len(chosen))
            last = chosen
    return out


def core_satellite(satellite: Weights, core: str = CORE_ETF, share: float = CORE_SHARE) -> Weights:
    """``share`` sempre in ``core``, il resto con i pesi del satellite a ogni sua data."""
    out: Weights = {}
    for d, w in satellite.items():
        mixed = {k: v * (1 - share) for k, v in w.items()}
        mixed[core] = mixed.get(core, 0.0) + share
        out[d] = mixed
    return out


def from_start(weights: Weights, dates: Sequence[date], core: str = CORE_ETF) -> Weights:
    """Pesi limitati alle ``dates`` simulate; finche' la strategia non sceglie, tutto in
    ``core``."""
    keep = set(dates)
    out = {d: w for d, w in weights.items() if d in keep}
    if dates and dates[0] not in out:
        out[dates[0]] = {core: 1.0}
    return out
