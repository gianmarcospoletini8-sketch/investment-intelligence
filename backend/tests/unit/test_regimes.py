"""Regimi di mercato e CAPE di Shiller (ADR 0041)."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

import pytest

from iip.dal.adapters import shiller
from iip.dal.contracts import ProviderError
from iip.engines.regime.classify import (
    asof_series,
    classify_history,
    conditional_returns,
    month_end_dt,
    percentile_rank,
)

NOW = datetime(2026, 12, 14, tzinfo=UTC)


def test_shiller_dates() -> None:
    assert shiller.parse_date(1990.01) == (1990, 1)
    assert shiller.parse_date(1990.1) == (1990, 10)
    assert shiller.parse_date(1990.12) == (1990, 12)
    assert shiller.parse_date("Date") is None and shiller.parse_date(None) is None


def test_shiller_rows() -> None:
    rows = [
        ["Stock market data", "", "", ""],
        ["", "", "Cyclically", ""],
        ["", "", "Adjusted", ""],
        ["Date", "P", "P/E Ratio (CAPE)", "x"],
        [1881.01, 6.19, "NA", 1],
        [2026.09, 6600.0, 38.1, 1],
        [2026.1, 6700.0, 38.6, 1],  # ottobre
        [2026.11, 6800.0, 39.0, 1],  # non ancora "noto" al 14 dicembre
    ]
    res = shiller.parse_rows(rows, clock=lambda: NOW)
    assert [f.period.end for f in res.facts] == [date(2026, 9, 30), date(2026, 10, 31)]
    assert res.missing == 2
    f = res.facts[-1]
    assert float(f.value) == 38.6 and f.provenance.known_at_is_estimated
    assert f.provenance.known_at == datetime(2026, 12, 5, tzinfo=UTC)
    with pytest.raises(ProviderError, match="CAPE"):
        shiller.parse_rows([["Date", "P"], [2026.01, 1.0]], clock=lambda: NOW)
    with pytest.raises(ProviderError, match="Date"):
        shiller.parse_rows([["x"]], clock=lambda: NOW)


def _monthly(start: tuple[int, int], values: list[float], lag_days: int = 20):
    """Versioni mensili: ogni mese diventa noto ``lag_days`` dopo la fine."""
    y, m = start
    out = []
    for v in values:
        end = month_end_dt(y, m)
        out.append((end.date(), v, end + timedelta(days=lag_days)))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def test_asof_series_uses_latest_known_version() -> None:
    d = date(2020, 1, 31)
    v = [(d, 1.0, datetime(2020, 2, 20, tzinfo=UTC)), (d, 2.0, datetime(2020, 5, 1, tzinfo=UTC))]
    assert asof_series(v, datetime(2020, 3, 1, tzinfo=UTC)) == [(d, 1.0)]
    assert asof_series(v, datetime(2020, 6, 1, tzinfo=UTC)) == [(d, 2.0)]
    assert asof_series(v, datetime(2020, 2, 1, tzinfo=UTC)) == []


def test_percentile_needs_history() -> None:
    assert percentile_rank([1.0] * 10, 1.0) is None
    assert percentile_rank(list(range(100)), 49) == pytest.approx(0.495)
    assert percentile_rank([1.0] * 30, 1.0) == 0.5


def test_classify_without_look_ahead() -> None:
    months = [(2000 + i // 12, i % 12 + 1) for i in range(48)]
    # CFNAI: positivo e in salita per 24 mesi, poi negativo e in discesa
    cfnai = _monthly((2000, 1), [0.1 * i for i in range(24)] + [-0.1 * i for i in range(1, 25)])
    vix = _monthly((2000, 1), [15.0] * 47 + [40.0], lag_days=0)
    credit = _monthly((2000, 1), [2.0] * 48, lag_days=0)
    cape = _monthly((1990, 1), [20.0] * 150 + [float(30 + i) for i in range(18)], lag_days=35)
    hist = classify_history(months, cfnai, vix, credit, cape)
    by = {r.month: r for r in hist}
    # il CFNAI di un mese si conosce solo 20 giorni dopo: a fine gennaio 2000 nessun dato
    assert by["2000-01"].phase is None
    assert by["2000-06"].phase == "espansione"
    assert by["2002-06"].phase == "contrazione"
    assert by["2003-12"].recession_signal
    # VIX: percentile solo dopo 24 mesi; l'ultimo mese a 40 = panico
    assert by["2001-06"].stress is None and by["2002-06"].stress is not None
    assert by["2003-12"].stress == "panico"
    # CAPE: a fine gennaio 2003 l'ultimo valore noto e' di novembre 2002 (+35 giorni)
    assert by["2003-01"].cape == 34.0  # novembre 2002, non dicembre
    assert by["2003-12"].valuation == "cara"
    assert by["2001-01"].valuation == "nella media"


def test_conditional_returns_use_next_month() -> None:
    months = [(2000 + i // 12, i % 12 + 1) for i in range(30)]
    cfnai = _monthly((2000, 1), [0.1 * i for i in range(30)], lag_days=0)
    hist = classify_history(months, cfnai, [], [], [])
    rets = {"X": {f"{y}-{m:02d}": 0.01 for y, m in months}}
    rets["X"]["2000-01"] = -0.5  # mese prima di ogni classificazione: non deve contare
    out = conditional_returns(hist, rets, "phase")
    stats = out["X"]["espansione"]
    assert stats["media"] == pytest.approx(0.01) and stats["positivi"] == 1.0
    assert stats["mesi"] == 26  # dal mese 4 (serve la variazione a 3 mesi) al penultimo
