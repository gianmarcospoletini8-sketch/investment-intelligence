"""Regimi di mercato (ADR 0041). Motore puro.

Ogni fine mese la piattaforma descrive la fase con tre lenti, usando solo i valori noti
in quel momento (versioni storiche dei dati, percentili calcolati sulla storia fino a quel
mese: niente look-ahead):

- **Ciclo economico** dall'indice di attivita' della Fed di Chicago (CFNAI, media a 3
  mesi; 0 = crescita in linea con la tendenza): sopra 0 e in salita *espansione*, sopra 0
  e in discesa *rallentamento*, sotto 0 e in discesa *contrazione* (sotto -0,7 la Fed di
  Chicago parla di probabile recessione), sotto 0 e in salita *ripresa*. La variazione e'
  sui 3 mesi.
- **Tensione** dal VIX (media del mese) e dallo spread Baa - Treasury 10 anni: percentile
  rispetto alla propria storia fino a quel mese. *Calma* sotto il 30esimo, *tesa* sopra
  l'80esimo, *panico* sopra il 95esimo o VIX medio oltre 35.
- **Valutazione** dal CAPE di Shiller: percentile rispetto alla storia dal 1881 fino a quel
  mese: *cara* sopra l'80esimo, *economica* sotto il 20esimo.

Poi, per ogni strumento, il rendimento del mese successivo nei mesi con la stessa fase:
media, quota di mesi positivi e numero di mesi, per vedere come si e' comportato in fasi
simili. Pochi mesi = poca evidenza, e la pagina lo dice.
"""

from __future__ import annotations

import bisect
import math
from calendar import monthrange
from collections.abc import Mapping, Sequence
from datetime import UTC, date, datetime, time

from pydantic import BaseModel, ConfigDict

MODEL_VERSION = "1.0"
Versions = Sequence[tuple[date, float, datetime]]  # fine periodo, valore, noto da
RECESSION_CFNAI = -0.7
CALM, TENSE, PANIC = 0.30, 0.80, 0.95
VIX_PANIC = 35.0
EXPENSIVE, CHEAP = 0.80, 0.20
MIN_HISTORY = 24  # mesi minimi per un percentile

PHASES = ("espansione", "rallentamento", "contrazione", "ripresa")
STRESS = ("calma", "normale", "tesa", "panico")
VALUATION = ("economica", "nella media", "cara")


def asof_series(versions: Versions, t: datetime) -> list[tuple[date, float]]:
    """La serie come si conosceva a ``t``: per ogni periodo l'ultima versione nota."""
    latest: dict[date, tuple[datetime, float]] = {}
    for end, value, known in versions:
        if known <= t and end <= t.date():
            prev = latest.get(end)
            if prev is None or known >= prev[0]:
                latest[end] = (known, value)
    return [(d, latest[d][1]) for d in sorted(latest)]


def monthly_mean(series: Sequence[tuple[date, float]]) -> dict[tuple[int, int], float]:
    acc: dict[tuple[int, int], list[float]] = {}
    for d, v in series:
        acc.setdefault((d.year, d.month), []).append(v)
    return {k: sum(v) / len(v) for k, v in acc.items()}


def percentile_rank(history: Sequence[float], x: float) -> float | None:
    """Posizione di x nella storia fino a quel mese compreso (0-1); i valori uguali
    contano a meta', cosi' una serie piatta sta a 0,5 e non in cima."""
    if len(history) < MIN_HISTORY:
        return None
    s = sorted(history)
    return (bisect.bisect_left(s, x) + bisect.bisect_right(s, x)) / (2 * len(s))


class Regime(BaseModel):
    model_config = ConfigDict(frozen=True)

    month: str  # AAAA-MM
    phase: str | None
    cfnai: float | None
    cfnai_change_3m: float | None
    recession_signal: bool
    stress: str | None
    vix: float | None
    vix_pct: float | None
    credit_spread: float | None
    credit_pct: float | None
    valuation: str | None
    cape: float | None
    cape_pct: float | None


def _phase(level: float | None, change: float | None) -> str | None:
    if level is None or change is None:
        return None
    if level >= 0:
        return "espansione" if change >= 0 else "rallentamento"
    return "ripresa" if change >= 0 else "contrazione"


def _stress(vix_pct: float | None, vix: float | None, credit_pct: float | None) -> str | None:
    pcts = [p for p in (vix_pct, credit_pct) if p is not None]
    if not pcts:
        return None
    top = max(pcts)
    if (vix is not None and vix >= VIX_PANIC) or top >= PANIC:
        return "panico"
    if top >= TENSE:
        return "tesa"
    if max(pcts) < CALM:
        return "calma"
    return "normale"


def _valuation(p: float | None) -> str | None:
    if p is None:
        return None
    return "cara" if p >= EXPENSIVE else ("economica" if p <= CHEAP else "nella media")


def month_end_dt(y: int, m: int) -> datetime:
    return datetime.combine(date(y, m, monthrange(y, m)[1]), time(23, 59), tzinfo=UTC)


class _Tracker:
    """Segue una serie mentre il tempo avanza: applica le versioni man mano che diventano
    note e tiene le medie mensili aggiornate (una sola passata sui dati)."""

    def __init__(self, versions: Versions) -> None:
        self._v = sorted(versions, key=lambda x: x[2])
        self._i = 0
        self.latest: dict[date, float] = {}
        self._sum: dict[tuple[int, int], float] = {}
        self._n: dict[tuple[int, int], int] = {}

    def advance(self, t: datetime) -> None:
        while self._i < len(self._v) and self._v[self._i][2] <= t:
            end, value, _ = self._v[self._i]
            self._i += 1
            if end > t.date():
                continue
            k = (end.year, end.month)
            old = self.latest.get(end)
            if old is None:
                self._n[k] = self._n.get(k, 0) + 1
                self._sum[k] = self._sum.get(k, 0.0) + value
            else:
                self._sum[k] += value - old
            self.latest[end] = value

    def months(self) -> dict[tuple[int, int], float]:
        return {k: self._sum[k] / self._n[k] for k in self._n}

    def last(self, t: datetime, max_age_days: int = 120) -> tuple[float | None, list[float]]:
        """Ultimo valore (se non troppo vecchio) e serie dei valori in ordine di periodo."""
        if not self.latest:
            return None, []
        days = sorted(self.latest)
        values = [self.latest[d] for d in days]
        fresh = (t.date() - days[-1]).days <= max_age_days
        return (values[-1] if fresh else None), values


def classify_history(
    months: Sequence[tuple[int, int]],
    cfnai: Versions,
    vix: Versions,
    credit: Versions,
    cape: Versions,
) -> list[Regime]:
    """La fase di ogni mese (in ordine) con i soli dati noti alla sua fine."""
    trackers = [_Tracker(x) for x in (cfnai, vix, credit, cape)]
    out = []
    for month in sorted(months):
        t = month_end_dt(*month)
        for tr in trackers:
            tr.advance(t)
        cf, vx, cr, ca = trackers
        level, cf_values = cf.last(t)
        change = level - cf_values[-4] if level is not None and len(cf_values) >= 4 else None
        vm = vx.months()
        v_now = vm.get(month)
        v_pct = percentile_rank(list(vm.values()), v_now) if v_now is not None else None
        cm = cr.months()
        c_now = cm.get(month)
        c_pct = percentile_rank(list(cm.values()), c_now) if c_now is not None else None
        cape_now, cape_values = ca.last(t)
        cape_pct = percentile_rank(cape_values, cape_now) if cape_now is not None else None
        out.append(
            Regime(
                month=f"{month[0]}-{month[1]:02d}",
                phase=_phase(level, change),
                cfnai=level,
                cfnai_change_3m=change,
                recession_signal=level is not None and level <= RECESSION_CFNAI,
                stress=_stress(v_pct, v_now, c_pct),
                vix=v_now,
                vix_pct=v_pct,
                credit_spread=c_now,
                credit_pct=c_pct,
                valuation=_valuation(cape_pct),
                cape=cape_now,
                cape_pct=cape_pct,
            )
        )
    return out


def conditional_returns(
    regimes: Sequence[Regime],
    returns: Mapping[str, Mapping[str, float]],  # strumento -> 'AAAA-MM' -> rendimento
    lens: str,
) -> dict[str, dict[str, dict[str, float | int | None]]]:
    """Per ogni strumento e ogni valore della lente (phase, stress, valuation): rendimento
    del mese *successivo* alla classificazione (media, quota positivi, mesi, t)."""
    out: dict[str, dict[str, dict[str, float | int | None]]] = {}
    for inst, by_month in returns.items():
        groups: dict[str, list[float]] = {}
        for reg in regimes:
            label = getattr(reg, lens)
            nxt = _next_month(reg.month)
            if label is None or nxt not in by_month:
                continue
            groups.setdefault(label, []).append(by_month[nxt])
        out[inst] = {k: _stats(v) for k, v in groups.items()}
    return out


def _next_month(m: str) -> str:
    y, mm = int(m[:4]), int(m[5:])
    return f"{y + (mm == 12)}-{(mm % 12) + 1:02d}"


def _stats(x: list[float]) -> dict[str, float | int | None]:
    n = len(x)
    mean = sum(x) / n
    sd = math.sqrt(sum((v - mean) ** 2 for v in x) / (n - 1)) if n > 1 else None
    t = mean / (sd / math.sqrt(n)) if sd else None
    return {"mesi": n, "media": mean, "positivi": sum(v > 0 for v in x) / n, "t": t}
