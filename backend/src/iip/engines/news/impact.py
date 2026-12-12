"""Quanto un evento muove il prezzo: studio degli eventi (ADR 0036).

Metodo (MacKinlay 1997, "Event Studies in Economics and Finance"):

- **modello di mercato** stimato prima di ogni evento: r_titolo = alfa + beta * r_indice,
  su ``EST_DAYS`` sedute che finiscono ``GAP_DAYS`` sedute prima dell'evento, togliendo le
  sedute di altri eventi (non devono "sporcare" la normalita'). Servono almeno ``MIN_EST``
  sedute;
- **rendimento anomalo** (AR) = rendimento del titolo meno quello atteso dal modello;
  standardizzato con la deviazione standard dei residui della stima (z);
- **finestre** dopo la seduta di reazione (giorno 0): il giorno, i due giorni [0,+1], la
  settimana dopo [+2,+5] e il mese dopo [+6,+20]; CAR = somma degli AR;
- **peso dell'evento**: quante volte il movimento anomalo del giorno 0 (|z|) supera quello
  di un giorno senza eventi, con il test di Mann-Whitney (non assume distribuzioni normali);
- **direzione media**: media dei CAR standardizzati con test t (Boehmer, Musumeci e Poulsen
  1991); senza il tono della notizia i movimenti in su e in giu' si compensano, per questo
  il peso si misura sul valore assoluto;
- **continuazione o ritorno**: dopo il movimento dei primi due giorni, il prezzo prosegue
  nella stessa direzione (deriva) o torna indietro? Media di segno(CAR[0,+1]) x CAR[+2,+20]
  con test t;
- **quota della varianza anomala** nelle sedute con eventi rispetto alla loro quota di
  sedute.

Solo calcoli: i rendimenti arrivano gia' costruiti con i dati noti alla data.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date
from statistics import median

import numpy as np
from scipy.stats import mannwhitneyu, t

EST_DAYS = 250
GAP_DAYS = 10
MIN_EST = 120
WINDOWS: dict[str, tuple[int, int]] = {
    "giorno": (0, 0),
    "due_giorni": (0, 1),
    "settimana_dopo": (2, 5),
    "mese_dopo": (6, 20),
}
# Volume anomalo: volume del giorno 0 rispetto alla mediana di queste sedute prima.
VOLUME_LOOKBACK = (60, 11)
MIN_EVENTS_FOR_TEST = 5
ALPHA = 0.05


@dataclass(frozen=True)
class Event:
    session: date  # seduta di reazione (giorno 0)
    topic: str
    label: str = ""
    ref: str = ""


@dataclass(frozen=True)
class EventResult:
    event: Event
    alpha: float
    beta: float
    sigma: float  # deviazione standard dei residui nella stima
    estimation_days: int
    ar: dict[int, float]  # giorno relativo -> rendimento anomalo
    car: dict[str, float | None]  # finestra -> CAR (None se la finestra non e' completa)
    z0: float  # AR del giorno 0 / sigma
    volume_ratio: float | None

    def scar(self, window: str) -> float | None:
        a, b = WINDOWS[window]
        c = self.car[window]
        if c is None:
            return None
        return c / (self.sigma * math.sqrt(b - a + 1))


@dataclass
class Skipped:
    event: Event
    reason: str


@dataclass
class StudyResult:
    results: list[EventResult] = field(default_factory=list)
    skipped: list[Skipped] = field(default_factory=list)
    # |z| delle sedute senza eventi (con il modello stimato prima di ciascun evento non c'e'
    # un sigma unico: si usa il modello sull'intero periodo, vedi ``normal_days``).
    normal_abs_z: list[float] = field(default_factory=list)
    event_days: int = 0
    total_days: int = 0
    event_share_of_variance: float | None = None


def _align(
    stock: Sequence[tuple[date, float]], market: Sequence[tuple[date, float]]
) -> tuple[list[date], np.ndarray, np.ndarray]:
    m = dict(market)
    days = [d for d, _ in stock if d in m]
    s = dict(stock)
    return days, np.array([s[d] for d in days]), np.array([m[d] for d in days])


def _ols(y: np.ndarray, x: np.ndarray) -> tuple[float, float, float]:
    xm, ym = x.mean(), y.mean()
    var = float(((x - xm) ** 2).sum())
    beta = float(((x - xm) * (y - ym)).sum() / var) if var > 0 else 0.0
    alpha = float(ym - beta * xm)
    resid = y - alpha - beta * x
    sigma = float(resid.std(ddof=2)) if len(y) > 2 else float("nan")
    return alpha, beta, sigma


def event_study(
    stock: Sequence[tuple[date, float]],
    market: Sequence[tuple[date, float]],
    events: Sequence[Event],
    volumes: dict[date, float] | None = None,
    volume_breaks: Sequence[date] = (),
) -> StudyResult:
    """``stock`` e ``market``: rendimenti giornalieri (data, rendimento) in ordine.
    ``volume_breaks``: date di split, che rendono il volume non confrontabile."""
    days, rs, rm = _align(stock, market)
    index = {d: i for i, d in enumerate(days)}
    event_idx = {index[e.session] for e in events if e.session in index}
    out = StudyResult(total_days=len(days), event_days=len(event_idx))
    if len(days) < MIN_EST + GAP_DAYS + 1:
        out.skipped = [Skipped(e, "storico dei prezzi troppo corto") for e in events]
        return out
    mask_clean = np.array([i not in event_idx for i in range(len(days))])
    for e in events:
        i = index.get(e.session)
        if i is None:
            out.skipped.append(Skipped(e, "nessun rendimento del titolo o dell'indice quel giorno"))
            continue
        lo, hi = max(0, i - GAP_DAYS - EST_DAYS), i - GAP_DAYS
        est = [k for k in range(lo, max(lo, hi)) if mask_clean[k]]
        if len(est) < MIN_EST:
            out.skipped.append(Skipped(e, f"stima con {len(est)} sedute (ne servono {MIN_EST})"))
            continue
        alpha, beta, sigma = _ols(rs[est], rm[est])
        if not sigma or not math.isfinite(sigma):
            out.skipped.append(Skipped(e, "stima del modello non valida"))
            continue
        last = max(b for _, b in WINDOWS.values())
        ar = {
            k: float(rs[i + k] - alpha - beta * rm[i + k])
            for k in range(0, last + 1)
            if i + k < len(days)
        }
        car: dict[str, float | None] = {}
        for name, (a, b) in WINDOWS.items():
            car[name] = sum(ar[k] for k in range(a, b + 1)) if b in ar else None
        vol = None
        if volumes:
            v0 = volumes.get(days[i])
            first, end = i - VOLUME_LOOKBACK[0], i - VOLUME_LOOKBACK[1]
            if first >= 0 and v0 and not any(days[first] < s <= days[i] for s in volume_breaks):
                past = [volumes[days[k]] for k in range(first, end + 1) if volumes.get(days[k])]
                if len(past) >= 20 and median(past) > 0:
                    vol = float(v0 / median(past))
        out.results.append(
            EventResult(e, alpha, beta, sigma, len(est), ar, car, ar[0] / sigma, vol)
        )
    # Sedute normali: modello sull'intero periodo senza eventi, z con il suo sigma.
    if mask_clean.sum() >= MIN_EST:
        a_all, b_all, s_all = _ols(rs[mask_clean], rm[mask_clean])
        resid = rs - a_all - b_all * rm
        if s_all and math.isfinite(s_all):
            out.normal_abs_z = [float(abs(x) / s_all) for x in resid[mask_clean]]
            total = float((resid**2).sum())
            if total > 0 and event_idx:
                out.event_share_of_variance = float((resid[sorted(event_idx)] ** 2).sum() / total)
    return out


def _t_test(values: list[float]) -> tuple[float | None, float | None]:
    n = len(values)
    if n < MIN_EVENTS_FOR_TEST:
        return None, None
    arr = np.array(values)
    sd = float(arr.std(ddof=1))
    if sd == 0:
        return None, None
    stat = float(arr.mean() / (sd / math.sqrt(n)))
    return stat, float(2 * t.sf(abs(stat), n - 1))


@dataclass(frozen=True)
class GroupSummary:
    events: int
    mean_abs_ar0: float  # movimento anomalo medio del giorno, in valore assoluto
    median_abs_ar0: float
    mean_abs_z0: float
    times_normal: float | None  # |z| medio evento / |z| medio giorno normale
    magnitude_p: float | None  # Mann-Whitney |z| eventi > |z| giorni normali
    significant_share: float  # quota di eventi con |z| > 1,96
    mean_car: dict[str, float | None]
    direction_t: float | None  # test sui CAR[0,+1] standardizzati
    direction_p: float | None
    continuation: float | None  # media segno(CAR[0,+1]) x CAR[+2,+20]
    continuation_p: float | None
    mean_volume_ratio: float | None

    @property
    def magnitude_significant(self) -> bool:
        return self.magnitude_p is not None and self.magnitude_p < ALPHA


def summarize(results: Sequence[EventResult], normal_abs_z: Sequence[float]) -> GroupSummary:
    if not results:
        raise ValueError("nessun evento da riassumere")
    abs_ar0 = [abs(r.ar[0]) for r in results]
    abs_z = [abs(r.z0) for r in results]
    times = None
    p_mag = None
    if normal_abs_z:
        base = float(np.mean(normal_abs_z))
        times = float(np.mean(abs_z) / base) if base > 0 else None
        if len(abs_z) >= MIN_EVENTS_FOR_TEST:
            p_mag = float(mannwhitneyu(abs_z, normal_abs_z, alternative="greater").pvalue)
    mean_car: dict[str, float | None] = {}
    for w in WINDOWS:
        vals = [c for r in results if (c := r.car[w]) is not None]
        mean_car[w] = float(np.mean(vals)) if vals else None
    scar01 = [s for r in results if (s := r.scar("due_giorni")) is not None]
    d_t, d_p = _t_test(scar01)
    cont = [
        math.copysign(1.0, c01) * (c25 + c620)
        for r in results
        if (c01 := r.car["due_giorni"]) is not None
        and (c25 := r.car["settimana_dopo"]) is not None
        and (c620 := r.car["mese_dopo"]) is not None
        and c01 != 0
    ]
    _, c_p = _t_test(cont)
    vols = [r.volume_ratio for r in results if r.volume_ratio is not None]
    return GroupSummary(
        events=len(results),
        mean_abs_ar0=float(np.mean(abs_ar0)),
        median_abs_ar0=float(np.median(abs_ar0)),
        mean_abs_z0=float(np.mean(abs_z)),
        times_normal=times,
        magnitude_p=p_mag,
        significant_share=sum(1 for z in abs_z if z > 1.96) / len(abs_z),
        mean_car=mean_car,
        direction_t=d_t,
        direction_p=d_p,
        continuation=float(np.mean(cont)) if cont else None,
        continuation_p=c_p,
        mean_volume_ratio=float(np.mean(vols)) if vols else None,
    )
