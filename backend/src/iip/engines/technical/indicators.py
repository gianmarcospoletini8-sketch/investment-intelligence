"""Indicatori tecnici classici con le convenzioni degli autori (docs/METHODOLOGY-quant.md).

Funzioni pure su array NumPy in ordine di data. Un valore non ancora calcolabile e' NaN;
nessun valore dipende da dati successivi alla sua seduta (verificato nei test).

Convenzioni che le implementazioni rapide spesso sbagliano:
- EMA: alfa = 2 / (n + 1), primo valore = media semplice dei primi n (Appel);
- media di Wilder (RSI, ATR, ADX): alfa = 1 / n, primo valore = media semplice dei primi n;
- Bande di Bollinger: deviazione standard della popolazione (divisore n), come Bollinger;
- Stocastico "lento": %K = media a 3 del %K grezzo, %D = media a 3 del %K lento (Lane).
"""

from __future__ import annotations

import math

import numpy as np
from numpy.typing import NDArray

Arr = NDArray[np.float64]
TRADING_DAYS = 252


def _arr(x: object) -> Arr:
    return np.asarray(x, dtype=np.float64)


def sma(x: object, n: int) -> Arr:
    """Media mobile semplice; NaN finche' le ultime n osservazioni non sono tutte valide."""
    a = _arr(x)
    out = np.full(a.shape, np.nan)
    if n < 1:
        raise ValueError("n deve essere almeno 1")
    for i in range(n - 1, len(a)):
        w = a[i - n + 1 : i + 1]
        if not np.isnan(w).any():
            out[i] = w.mean()
    return out


def _smoothed(x: object, n: int, alpha: float) -> Arr:
    """Media esponenziale con seme = media semplice dei primi n valori validi consecutivi.
    Un NaN dopo l'inizio interrompe la media, che riparte con un nuovo seme."""
    a = _arr(x)
    out = np.full(a.shape, np.nan)
    prev = math.nan
    run: list[float] = []
    for i, v in enumerate(a):
        if math.isnan(v):
            prev, run = math.nan, []
            continue
        if math.isnan(prev):
            run.append(v)
            if len(run) == n:
                prev = sum(run) / n
                out[i] = prev
            continue
        prev = alpha * v + (1 - alpha) * prev
        out[i] = prev
    return out


def ema(x: object, n: int) -> Arr:
    return _smoothed(x, n, 2.0 / (n + 1))


def wilder(x: object, n: int) -> Arr:
    return _smoothed(x, n, 1.0 / n)


def rsi(close: object, n: int = 14) -> Arr:
    """Relative Strength Index di Wilder (1978)."""
    c = _arr(close)
    d = np.diff(c, prepend=np.nan)
    gain = np.where(np.isnan(d), np.nan, np.maximum(d, 0.0))
    loss = np.where(np.isnan(d), np.nan, np.maximum(-d, 0.0))
    ag, al = wilder(gain, n), wilder(loss, n)
    with np.errstate(divide="ignore", invalid="ignore"):
        out = 100.0 - 100.0 / (1.0 + ag / al)
    out = np.where((al == 0) & (ag > 0), 100.0, out)
    out = np.where((al == 0) & (ag == 0), 50.0, out)
    return np.where(np.isnan(ag) | np.isnan(al), np.nan, out)


def macd(close: object, fast: int = 12, slow: int = 26, signal: int = 9) -> tuple[Arr, Arr, Arr]:
    """MACD di Appel: linea = EMA veloce - EMA lenta; segnale = EMA della linea; istogramma."""
    line = ema(close, fast) - ema(close, slow)
    sig = ema(line, signal)
    return line, sig, line - sig


def bollinger(close: object, n: int = 20, k: float = 2.0) -> tuple[Arr, Arr, Arr]:
    """Bande di Bollinger: media semplice +/- k deviazioni standard della popolazione."""
    c = _arr(close)
    mid = sma(c, n)
    sd = np.full(c.shape, np.nan)
    for i in range(n - 1, len(c)):
        w = c[i - n + 1 : i + 1]
        if not np.isnan(w).any():
            sd[i] = w.std(ddof=0)
    return mid - k * sd, mid, mid + k * sd


def true_range(high: object, low: object, close: object) -> Arr:
    h, lo, c = _arr(high), _arr(low), _arr(close)
    prev = np.concatenate(([np.nan], c[:-1]))
    tr = np.fmax(h - lo, np.fmax(np.abs(h - prev), np.abs(lo - prev)))
    tr[0] = h[0] - lo[0] if len(h) else np.nan
    return np.where(np.isnan(h) | np.isnan(lo), np.nan, tr)


def atr(high: object, low: object, close: object, n: int = 14) -> Arr:
    """Average True Range di Wilder."""
    return wilder(true_range(high, low, close), n)


def adx(high: object, low: object, close: object, n: int = 14) -> tuple[Arr, Arr, Arr]:
    """+DI, -DI e ADX di Wilder (medie di Wilder di true range e movimenti direzionali)."""
    h, lo = _arr(high), _arr(low)
    up = np.diff(h, prepend=np.nan)
    down = -np.diff(lo, prepend=np.nan)
    pdm = np.where((up > down) & (up > 0), up, 0.0)
    mdm = np.where((down > up) & (down > 0), down, 0.0)
    invalid = np.isnan(up) | np.isnan(down)
    pdm, mdm = np.where(invalid, np.nan, pdm), np.where(invalid, np.nan, mdm)
    tr = true_range(h, lo, close)
    tr[0] = np.nan  # il primo giorno non ha movimento direzionale: si parte dal secondo
    atr_ = wilder(tr, n)
    with np.errstate(divide="ignore", invalid="ignore"):
        pdi = 100 * wilder(pdm, n) / atr_
        mdi = 100 * wilder(mdm, n) / atr_
        dx = 100 * np.abs(pdi - mdi) / (pdi + mdi)
    dx = np.where((pdi + mdi) == 0, 0.0, dx)
    return pdi, mdi, wilder(dx, n)


def stochastic(
    high: object, low: object, close: object, n: int = 14, k_smooth: int = 3, d_smooth: int = 3
) -> tuple[Arr, Arr]:
    """Stocastico lento di Lane: %K = media del %K grezzo, %D = media di %K."""
    h, lo, c = _arr(high), _arr(low), _arr(close)
    raw = np.full(c.shape, np.nan)
    for i in range(n - 1, len(c)):
        hh, ll = h[i - n + 1 : i + 1], lo[i - n + 1 : i + 1]
        if np.isnan(hh).any() or np.isnan(ll).any():
            continue
        span = hh.max() - ll.min()
        raw[i] = 50.0 if span == 0 else 100 * (c[i] - ll.min()) / span
    k = sma(raw, k_smooth)
    return k, sma(k, d_smooth)


def obv(close: object, volume: object) -> Arr:
    """On-Balance Volume di Granville. Un volume mancante interrompe la serie (NaN dopo)."""
    c, v = _arr(close), _arr(volume)
    out = np.full(c.shape, np.nan)
    total = 0.0
    for i in range(len(c)):
        if math.isnan(v[i]):
            break
        if i > 0:
            total += v[i] if c[i] > c[i - 1] else -v[i] if c[i] < c[i - 1] else 0.0
        out[i] = total
    return out


def historical_volatility(close: object, n: int) -> Arr:
    """Deviazione standard campionaria dei log-rendimenti su n sedute, annualizzata."""
    c = _arr(close)
    lr = np.diff(np.log(c), prepend=np.nan)
    out = np.full(c.shape, np.nan)
    for i in range(n, len(c)):
        w = lr[i - n + 1 : i + 1]
        if not np.isnan(w).any():
            out[i] = w.std(ddof=1) * math.sqrt(TRADING_DAYS)
    return out


def distance_from_extremes(close: object, n: int = TRADING_DAYS) -> tuple[Arr, Arr]:
    """Distanza della chiusura dal massimo e dal minimo delle ultime n sedute (frazione)."""
    c = _arr(close)
    from_high = np.full(c.shape, np.nan)
    from_low = np.full(c.shape, np.nan)
    for i in range(n - 1, len(c)):
        w = c[i - n + 1 : i + 1]
        if not np.isnan(w).any():
            from_high[i] = c[i] / w.max() - 1
            from_low[i] = c[i] / w.min() - 1
    return from_high, from_low


def relative_strength(stock: object, bench: object, n: int = TRADING_DAYS) -> Arr:
    """Rendimento su n sedute del titolo rispetto al benchmark: (1+r_t)/(1+r_b) - 1.
    I due array devono essere allineati sulle stesse date e nella stessa valuta."""
    s, b = _arr(stock), _arr(bench)
    out = np.full(s.shape, np.nan)
    out[n:] = (s[n:] / s[:-n]) / (b[n:] / b[:-n]) - 1
    return out
