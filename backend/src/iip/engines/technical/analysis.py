"""Tutti gli indicatori di un titolo, con parametri, riferimento e periodo di assestamento.

Ogni indicatore dichiara:
- ``first_valid``: prima seduta con un valore;
- ``stable_from``: prima seduta in cui il valore non dipende piu' in modo apprezzabile dal
  punto di partenza (3 x n sedute per le medie esponenziali e di Wilder). Prima di questa
  data il valore e' "in assestamento" e lo screener non lo usa;
- ``known_from``: un valore calcolato sulla chiusura di t e' noto dalla seduta successiva:
  e' la data da cui un segnale e' eseguibile (regola del motore, non della strategia).
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from datetime import date

import numpy as np
from pydantic import BaseModel, ConfigDict

from iip.engines.series.returns import Ohlcv
from iip.engines.technical import indicators as ind

WARMUP_MULTIPLE = 3


class IndicatorResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    name: str
    label: str
    params: dict[str, float]
    reference: str
    lines: dict[str, list[float | None]]
    first_valid: date | None
    stable_from: date | None
    latest: dict[str, float | None]
    latest_stable: bool
    reason: str | None = None  # perche' manca (es. massimi e minimi assenti nella fonte)


class TechnicalResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    dates: list[date]
    close: list[float]
    basis: str
    indicators: list[IndicatorResult]
    warnings: list[str]

    def get(self, name: str) -> IndicatorResult:
        return next(i for i in self.indicators if i.name == name)


def _clean(a: np.ndarray) -> list[float | None]:
    return [None if math.isnan(v) else round(float(v), 6) for v in a]


def _make(
    name: str,
    label: str,
    params: dict[str, float],
    reference: str,
    lines: dict[str, np.ndarray],
    dates: Sequence[date],
    warmup: int,
    reason: str | None = None,
) -> IndicatorResult:
    cleaned = {k: _clean(v) for k, v in lines.items()}
    main = next(iter(cleaned.values()))
    first = next((i for i, v in enumerate(main) if v is not None), None)
    stable = None
    if first is not None:
        idx = max(first, warmup - 1)
        stable = idx if idx < len(dates) else None
    last_i = len(dates) - 1
    latest = {k: (v[-1] if v else None) for k, v in cleaned.items()}
    return IndicatorResult(
        name=name,
        label=label,
        params=params,
        reference=reference,
        lines=cleaned,
        first_valid=dates[first] if first is not None else None,
        stable_from=dates[stable] if stable is not None else None,
        latest=latest,
        latest_stable=stable is not None and last_i >= stable and main[-1] is not None,
        reason=reason,
    )


def _nan(values: Sequence[float | None]) -> np.ndarray:
    return np.array([math.nan if v is None else v for v in values], dtype=np.float64)


def compute(
    px: Ohlcv,
    bench_close: Sequence[float | None] | None = None,
    bench_reason: str | None = None,
) -> TechnicalResult:
    """Calcola gli indicatori. ``bench_close``: chiusure del benchmark allineate a ``px.dates``
    (None dove manca), nella stessa valuta; se assente, la forza relativa resta vuota."""
    d = list(px.dates)
    c = np.array(px.close, dtype=np.float64)
    h, lo, v = _nan(px.high), _nan(px.low), _nan(px.volume)
    warnings: list[str] = []
    m = WARMUP_MULTIPLE
    out: list[IndicatorResult] = []
    for n in (20, 50, 200):
        out.append(
            _make(
                f"sma_{n}",
                f"Media mobile semplice {n}",
                {"n": n},
                "-",
                {"sma": ind.sma(c, n)},
                d,
                n,
            )
        )
    for n in (12, 26):
        out.append(
            _make(
                f"ema_{n}",
                f"Media esponenziale {n}",
                {"n": n},
                "Appel",
                {"ema": ind.ema(c, n)},
                d,
                m * n,
            )
        )
    out.append(
        _make("rsi_14", "RSI 14", {"n": 14}, "Wilder 1978", {"rsi": ind.rsi(c, 14)}, d, m * 14 + 1)
    )
    line, sig, hist = ind.macd(c)
    out.append(
        _make(
            "macd",
            "MACD 12-26-9",
            {"fast": 12, "slow": 26, "signal": 9},
            "Appel 1979",
            {"macd": line, "segnale": sig, "istogramma": hist},
            d,
            m * 26 + 9,
        )
    )
    lower, mid, upper = ind.bollinger(c, 20, 2.0)
    out.append(
        _make(
            "bollinger",
            "Bande di Bollinger 20, 2",
            {"n": 20, "k": 2},
            "Bollinger 2001",
            {"media": mid, "superiore": upper, "inferiore": lower},
            d,
            20,
        )
    )
    hl_missing = np.isnan(h).all() or np.isnan(lo).all()
    hl_reason = "la fonte non fornisce massimi e minimi" if hl_missing else None
    if np.isnan(h).any() and not hl_missing:
        warnings.append(
            "massimi o minimi mancanti in alcune sedute: ATR, ADX e stocastico ripartono"
        )
    out.append(
        _make(
            "atr_14",
            "ATR 14",
            {"n": 14},
            "Wilder 1978",
            {"atr": ind.atr(h, lo, c, 14)},
            d,
            m * 14,
            hl_reason,
        )
    )
    pdi, mdi, adx_ = ind.adx(h, lo, c, 14)
    out.append(
        _make(
            "adx_14",
            "ADX 14",
            {"n": 14},
            "Wilder 1978",
            {"adx": adx_, "+di": pdi, "-di": mdi},
            d,
            m * 28,
            hl_reason,
        )
    )
    k, dd = ind.stochastic(h, lo, c, 14, 3, 3)
    out.append(
        _make(
            "stocastico",
            "Stocastico lento 14-3-3",
            {"n": 14, "k": 3, "d": 3},
            "Lane",
            {"%k": k, "%d": dd},
            d,
            14 + 4,
            hl_reason,
        )
    )
    vol_reason = "la fonte non fornisce i volumi" if np.isnan(v).all() else None
    out.append(
        _make(
            "obv",
            "On-Balance Volume",
            {},
            "Granville 1963",
            {"obv": ind.obv(c, v)},
            d,
            1,
            vol_reason,
        )
    )
    for n in (20, 60):
        out.append(
            _make(
                f"volatilita_{n}",
                f"Volatilita' storica {n} sedute (annua)",
                {"n": n},
                "-",
                {"volatilita": ind.historical_volatility(c, n)},
                d,
                n + 1,
            )
        )
    fh, fl = ind.distance_from_extremes(c, ind.TRADING_DAYS)
    out.append(
        _make(
            "estremi_52s",
            "Distanza da massimo e minimo a 52 settimane",
            {"n": ind.TRADING_DAYS},
            "-",
            {"da_massimo": fh, "da_minimo": fl},
            d,
            ind.TRADING_DAYS,
        )
    )
    rs = np.full(c.shape, np.nan)
    if bench_close is not None:
        rs = ind.relative_strength(c, _nan(bench_close), ind.TRADING_DAYS)
    out.append(
        _make(
            "forza_relativa_52s",
            "Forza relativa a 52 settimane vs benchmark",
            {"n": ind.TRADING_DAYS},
            "-",
            {"forza_relativa": rs},
            d,
            ind.TRADING_DAYS + 1,
            None if bench_close is not None else bench_reason,
        )
    )
    return TechnicalResult(
        dates=d,
        close=[round(float(x), 6) for x in c],
        basis=px.basis.value,
        indicators=out,
        warnings=warnings,
    )
