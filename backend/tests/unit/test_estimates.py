"""Stime degli analisti da Yahoo (ADR 0040). Risposte sintetiche nel formato di Yahoo."""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

import pytest

from iip.core.periods import PeriodType
from iip.dal.adapters import yahoo_estimates as ye
from iip.dal.contracts import ProviderError

NOW = datetime(2026, 12, 15, 22, 0, tzinfo=UTC)
TODAY = date(2026, 12, 15)


def r(v: float) -> dict[str, Any]:
    return {"raw": v, "fmt": str(v)}


TREND = {
    "trend": [
        {
            "period": "0q",
            "endDate": "2026-12-31",
            "earningsEstimate": {
                "avg": r(2.1),
                "low": r(2.0),
                "high": r(2.3),
                "numberOfAnalysts": r(28),
                "earningsCurrency": "USD",
            },
            "revenueEstimate": {
                "avg": r(1.2e11),
                "low": r(1.1e11),
                "high": r(1.3e11),
                "numberOfAnalysts": r(25),
                "revenueCurrency": "USD",
            },
        },
        {
            "period": "+1y",
            "endDate": "2027-09-30",
            "earningsEstimate": {
                "avg": r(8.0),
                "low": {},
                "high": r(9.0),
                "numberOfAnalysts": r(30),
                "earningsCurrency": "USD",
            },
        },
        {"period": "+5y", "endDate": None, "earningsEstimate": {"avg": r(0.1)}},
        {"period": "0y", "endDate": "boh", "earningsEstimate": {"avg": r(7.0)}},
    ]
}
TARGETS = {"current": 250.0, "high": 300.0, "low": 180.0, "mean": 260.0, "median": 262.0}


def parse(trend: dict[str, Any] = TREND, targets: dict[str, Any] = TARGETS) -> Any:
    return ye.parse_estimates("AAPL", "USD", trend, targets, TODAY, clock=lambda: NOW)


def test_months_before() -> None:
    assert ye.months_before(date(2027, 9, 30), 12) == date(2026, 10, 1)
    assert ye.months_before(date(2026, 12, 31), 3) == date(2026, 10, 1)
    assert ye.months_before(date(2026, 9, 26), 12) == date(2025, 9, 27)


def test_parse_periods_metrics_and_nature() -> None:
    res = parse()
    by = {(f.metric, f.period.end): f for f in res.facts}
    q = by[("consensus:eps_avg", date(2026, 12, 31))]
    assert q.subject == "EST:AAPL" and q.value == Decimal("2.1")
    assert q.period.type is PeriodType.QUARTER and q.period.start == date(2026, 10, 1)
    assert q.unit.currency == "USD" and q.provenance.nature.value == "estimate"
    assert by[("consensus:revenue_analysts", date(2026, 12, 31))].value == 25
    y = by[("consensus:eps_high", date(2027, 9, 30))]
    assert y.period.type is PeriodType.YEAR
    # minimo vuoto: nessun valore inventato
    assert ("consensus:eps_low", date(2027, 9, 30)) not in by
    # +5y senza data: ignorato; data non valida: in quarantena
    assert [q.reason for q in res.quarantined] == ["data di fine del periodo assente o non valida"]
    t = by[("consensus:target_median", TODAY)]
    assert t.period.type is PeriodType.INSTANT and t.value == Decimal("262.0")


def test_bad_ranges_and_targets_quarantined() -> None:
    trend = {
        "trend": [
            {
                "period": "0y",
                "endDate": "2026-12-31",
                "earningsEstimate": {"avg": r(5), "low": r(6), "high": r(4)},
            }
        ]
    }
    res = parse(trend, {"mean": -1, "high": 3})
    assert not res.facts
    assert {q.reason for q in res.quarantined} == {
        "stima minima superiore alla massima",
        "prezzo obiettivo non positivo",
    }


def test_unknown_currency_quarantined() -> None:
    trend = {
        "trend": [
            {
                "period": "0y",
                "endDate": "2026-12-31",
                "earningsEstimate": {"avg": r(5), "earningsCurrency": "XYZ"},
            }
        ]
    }
    assert parse(trend, {}).quarantined[0].reason == "valuta sconosciuta 'XYZ'"


def test_changed_only() -> None:
    first = parse().facts
    assert ye.changed_only(first, first) == []
    changed = parse(targets={**TARGETS, "mean": 270.0}).facts
    new = ye.changed_only(changed, first)
    assert [(f.metric, f.value) for f in new] == [("consensus:target_mean", Decimal("270.0"))]
    # Il giorno dopo, stessi prezzi obiettivo: nessuna copia.
    tomorrow = ye.parse_estimates("AAPL", "USD", TREND, TARGETS, date(2026, 12, 16), lambda: NOW)
    assert ye.changed_only(tomorrow.facts, first) == []


def test_adapter_errors_become_provider_errors() -> None:
    def boom(symbol: str) -> tuple[dict[str, Any], dict[str, Any]]:
        raise ProviderError("yfinance X: stime non disponibili")

    with pytest.raises(ProviderError):
        ye.YahooEstimatesAdapter(boom).estimates("X", "X", "USD", TODAY)
    ok = ye.YahooEstimatesAdapter(lambda s: (TREND, TARGETS), clock=lambda: NOW)
    assert ok.estimates("AAPL", "AAPL", "USD", TODAY).facts
