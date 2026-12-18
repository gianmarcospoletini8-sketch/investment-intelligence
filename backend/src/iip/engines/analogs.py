"""Analoghi storici (ADR 0127): i periodi del passato in cui un titolo (o un altro) ha disegnato
un percorso di prezzo simile a quello degli ultimi mesi, e cosa e' successo dopo.

Somiglianza = correlazione di Pearson tra i logaritmi dei prezzi di fine mese delle due
finestre (conta la forma, non il livello). Nessuno sguardo al futuro: una finestra candidata
vale solo se i ``horizon`` mesi successivi sono gia' tutti noti alla data. Il confronto con la
base (tutte le finestre di tutti i titoli, stessi mesi in avanti) dice se gli analoghi hanno
fatto davvero diverso dal solito: test di Mann-Whitney e una prova a caso con seme fisso.
"""

from __future__ import annotations

import math
import random
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from scipy import stats

MODEL_VERSION = "1.0"
DEFAULT_WINDOW = 24
DEFAULT_HORIZON = 12
DEFAULT_TOP = 10
MAX_PER_INSTRUMENT = 2
MIN_CORRELATION = 0.7
RANDOM_DRAWS = 2000
SEED = 20261218

MonthEnd = tuple[int, int, float]  # anno, mese, livello


@dataclass(frozen=True)
class Window:
    instrument: str
    end: int  # indice dell'ultimo mese della finestra
    corr: float
    forward: float  # rendimento nei ``horizon`` mesi dopo la fine


def _corr(a: Sequence[float], b: Sequence[float]) -> float | None:
    n = len(a)
    ma, mb = sum(a) / n, sum(b) / n
    sa = math.sqrt(sum((x - ma) ** 2 for x in a))
    sb = math.sqrt(sum((y - mb) ** 2 for y in b))
    if sa == 0 or sb == 0:
        return None
    return sum((x - ma) * (y - mb) for x, y in zip(a, b, strict=True)) / (sa * sb)


def _logs(series: Sequence[MonthEnd]) -> list[float | None]:
    return [math.log(v) if v > 0 else None for _, _, v in series]


def _label(series: Sequence[MonthEnd], i: int) -> str:
    y, m, _ = series[i]
    return f"{y:04d}-{m:02d}"


def candidates(
    target: Sequence[float],
    series: Sequence[MonthEnd],
    instrument: str,
    horizon: int,
    last_allowed_end: int | None = None,
) -> tuple[list[Window], list[float]]:
    """Tutte le finestre di ``series`` lunghe come ``target`` con il futuro noto. Restituisce
    le finestre con la loro correlazione e i rendimenti in avanti di tutte (la base)."""
    w = len(target)
    logs = _logs(series)
    out: list[Window] = []
    base: list[float] = []
    stop = len(series) - horizon
    if last_allowed_end is not None:
        stop = min(stop, last_allowed_end + 1)
    for end in range(w - 1, stop):
        seg = logs[end - w + 1 : end + 1]
        if any(x is None for x in seg):
            continue
        p0, p1 = series[end][2], series[end + horizon][2]
        if p0 <= 0 or p1 <= 0:
            continue
        fwd = p1 / p0 - 1
        base.append(fwd)
        c = _corr(target, [x for x in seg if x is not None])
        if c is not None:
            out.append(Window(instrument, end, c, fwd))
    return out, base


def pick(windows: Sequence[Window], window: int, top: int, min_corr: float) -> list[Window]:
    """I migliori analoghi: al massimo ``MAX_PER_INSTRUMENT`` per titolo e, per lo stesso
    titolo, finestre che non si sovrappongono."""
    chosen: list[Window] = []
    for c in sorted(windows, key=lambda x: -x.corr):
        if c.corr < min_corr or len(chosen) >= top:
            break
        same = [x for x in chosen if x.instrument == c.instrument]
        if len(same) >= MAX_PER_INSTRUMENT or any(abs(x.end - c.end) < window for x in same):
            continue
        chosen.append(c)
    return chosen


def compare(analog: Sequence[float], base: Sequence[float]) -> dict[str, Any]:
    """Gli analoghi contro la base: medie, quota positiva, Mann-Whitney e la probabilita' che
    ``len(analog)`` finestre prese a caso abbiano fatto almeno altrettanto (o altrettanto poco)."""
    if len(analog) < 3 or len(base) < 30:
        return {"valutabile": False, "motivo": "troppo pochi analoghi o finestre di confronto"}
    ma = sum(analog) / len(analog)
    mb = sum(base) / len(base)
    mw = stats.mannwhitneyu(analog, base, alternative="two-sided")
    rng = random.Random(SEED)  # noqa: S311 - prova statistica, non sicurezza
    k = len(analog)
    draws = [sum(rng.sample(list(base), k)) / k for _ in range(RANDOM_DRAWS)]
    extreme = sum(1 for d in draws if abs(d - mb) >= abs(ma - mb))
    return {
        "valutabile": True,
        "media_analoghi": ma,
        "media_base": mb,
        "mediana_analoghi": float(sorted(analog)[len(analog) // 2]),
        "quota_positivi_analoghi": sum(1 for x in analog if x > 0) / len(analog),
        "quota_positivi_base": sum(1 for x in base if x > 0) / len(base),
        "p_mann_whitney": float(mw.pvalue),
        "p_a_caso": (extreme + 1) / (RANDOM_DRAWS + 1),
        "finestre_base": len(base),
    }


def path(series: Sequence[MonthEnd], end: int, window: int, horizon: int) -> list[float]:
    """Percorso in base 100 all'inizio della finestra, fino a ``horizon`` mesi dopo."""
    start = end - window + 1
    p0 = series[start][2]
    stop = min(len(series), end + horizon + 1)
    return [100 * series[i][2] / p0 for i in range(start, stop)]


def find(
    target_id: str,
    universe: Mapping[str, Sequence[MonthEnd]],
    window: int = DEFAULT_WINDOW,
    horizon: int = DEFAULT_HORIZON,
    top: int = DEFAULT_TOP,
    min_corr: float = MIN_CORRELATION,
) -> dict[str, Any]:
    """Cerca gli analoghi degli ultimi ``window`` mesi di ``target_id`` in ``universe``
    (fine mese per titolo, gia' noti alla data). Il titolo stesso e' incluso, ma solo con
    finestre che finiscono almeno ``horizon`` mesi prima di oggi (futuro gia' visto)."""
    own = universe.get(target_id)
    if not own or len(own) < window:
        raise ValueError(f"servono almeno {window} mesi di prezzi per {target_id}")
    tl = _logs(own[-window:])
    if any(x is None for x in tl):
        raise ValueError("prezzi non positivi nella finestra")
    target = [x for x in tl if x is not None]
    windows: list[Window] = []
    base: list[float] = []
    for iid, s in universe.items():
        limit = len(s) - 1 - horizon if iid == target_id else None
        ws, b = candidates(target, s, iid, horizon, limit)
        windows.extend(ws)
        base.extend(b)
    best = pick(windows, window, top, min_corr)
    rows = [
        {
            "id": w.instrument,
            "dal": _label(universe[w.instrument], w.end - window + 1),
            "al": _label(universe[w.instrument], w.end),
            "correlazione": w.corr,
            "rendimento_dopo": w.forward,
            "percorso": path(universe[w.instrument], w.end, window, horizon),
        }
        for w in best
    ]
    return {
        "titolo": target_id,
        "dal": _label(own, len(own) - window),
        "al": _label(own, len(own) - 1),
        "finestra_mesi": window,
        "orizzonte_mesi": horizon,
        "correlazione_minima": min_corr,
        "percorso": [100 * v / own[-window][2] for _, _, v in own[-window:]],
        "analoghi": rows,
        "finestre_esaminate": len(windows),
        "confronto": compare([w.forward for w in best], base),
        "versione_modello": MODEL_VERSION,
    }
