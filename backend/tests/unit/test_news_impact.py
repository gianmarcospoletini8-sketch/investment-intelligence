"""Studio degli eventi (ADR 0036) su dati sintetici con effetto noto."""

from __future__ import annotations

from datetime import date, timedelta

import numpy as np
import pytest

from iip.analysis.news_impact import reading
from iip.engines.news.impact import (
    MIN_EST,
    Event,
    event_study,
    summarize,
)


def market_days(n: int) -> list[date]:
    out, d = [], date(2020, 1, 1)
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


def synthetic(
    n: int = 900, shock: float = 0.05, drift: float = 0.0, seed: int = 7
) -> tuple[list[tuple[date, float]], list[tuple[date, float]], list[Event], dict[date, float]]:
    rng = np.random.default_rng(seed)
    days = market_days(n)
    m = rng.normal(0.0004, 0.01, n)
    s = 0.0002 + 1.2 * m + rng.normal(0, 0.01, n)
    vol = {d: 1_000_000.0 for d in days}
    events = []
    for k, i in enumerate(range(300, n - 30, 40)):
        sign = 1 if k % 2 == 0 else -1
        s[i] += sign * shock
        for j in range(2, 21):  # deriva nella stessa direzione dopo l'evento
            s[i + j] += sign * drift / 19
        vol[days[i]] = 3_000_000.0
        events.append(Event(days[i], "risultati", f"evento {k}"))
    events.append(Event(days[50], "dirigenti"))  # troppo presto: stima corta
    events.append(Event(days[-1], "risultati"))  # finestre dopo non complete
    events.append(Event(date(2019, 1, 1), "altro"))  # nessun rendimento quel giorno
    return list(zip(days, s, strict=True)), list(zip(days, m, strict=True)), events, vol


def test_detects_known_effect() -> None:
    stock, market, events, vol = synthetic()
    study = event_study(stock, market, events, vol)
    reasons = sorted(s.reason.split(" ")[0] for s in study.skipped)
    assert reasons == ["nessun", "stima"]
    full = [r for r in study.results if r.car["mese_dopo"] is not None]
    assert len(full) == len(study.results) - 1  # l'ultimo evento ha solo il giorno 0
    last = study.results[-1]
    assert last.car["giorno"] is not None and last.car["due_giorni"] is None
    r0 = study.results[0]
    assert r0.beta == pytest.approx(1.2, abs=0.15) and r0.estimation_days >= MIN_EST
    assert r0.ar[0] == pytest.approx(0.05, abs=0.03)
    assert r0.volume_ratio == pytest.approx(3.0)
    s = summarize(full, study.normal_abs_z)
    assert s.times_normal is not None and s.times_normal > 3
    assert s.magnitude_significant and s.significant_share > 0.8
    # In su e in giu' alternati: nessuna direzione media.
    assert s.direction_p is not None and s.direction_p > 0.05
    assert s.continuation_p is not None and s.continuation_p > 0.01
    assert study.event_share_of_variance is not None
    assert study.event_share_of_variance > 5 * study.event_days / study.total_days
    assert "volte un giorno normale" in reading("Risultati", s)


def test_continuation_detected() -> None:
    stock, market, events, vol = synthetic(drift=0.04)
    study = event_study(stock, market, events, vol)
    full = [r for r in study.results if r.car["mese_dopo"] is not None]
    s = summarize(full, study.normal_abs_z)
    assert s.continuation is not None and s.continuation > 0.02
    assert s.continuation_p is not None and s.continuation_p < 0.05
    assert "prosegue" in reading("Risultati", s)


def test_no_effect_not_significant() -> None:
    stock, market, events, vol = synthetic(shock=0.0)
    study = event_study(stock, market, events, vol)
    s = summarize(study.results, study.normal_abs_z)
    assert not s.magnitude_significant
    assert "non significativa" in reading("Risultati", s)


def test_short_history_and_few_events() -> None:
    stock, market, events, _ = synthetic(n=100)
    study = event_study(stock, market, events)
    assert not study.results and all("corto" in s.reason for s in study.skipped)
    stock, market, events, _ = synthetic()
    study = event_study(stock, market, events[:2])
    s = summarize(study.results, study.normal_abs_z)
    assert s.magnitude_p is None and "troppo pochi" in reading("Risultati", s)
    with pytest.raises(ValueError):
        summarize([], [])


def test_volume_ignored_across_split() -> None:
    stock, market, events, vol = synthetic()
    first = events[0]
    study = event_study(stock, market, [first], vol, [first.session - timedelta(days=10)])
    assert study.results[0].volume_ratio is None
