"""Probabilita' di recessione (ADR 0077): modello della Fed di New York."""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from iip.engines.regime import recession as rec


def test_probability_matches_ny_fed() -> None:
    # Fed di New York, aggiornamento del 4 dicembre 2026: spread di novembre 2026 0,74882,
    # probabilita' per novembre 2027 15,6895%
    assert rec.probability(0.74882) == pytest.approx(0.156895, abs=1e-5)
    assert rec.probability(-1.0) > 0.5
    assert rec.bond_equivalent(4.0) == pytest.approx(4.0 * 365 / (360 - 91 * 0.04))


def daily(start: date, n: int, value: float) -> list[tuple[date, float]]:
    return [(start + timedelta(days=i), value) for i in range(n)]


def test_recession_view() -> None:
    today = date(2026, 12, 12)
    ten = daily(date(2026, 10, 1), 73, 4.0)
    bill = daily(date(2026, 10, 1), 73, 4.5)
    out = rec.recession(ten, bill, today)
    assert out["stato"] == "ok" and out["curva_invertita"] is True
    assert out["mese_completo"]["mese"] == "2026-11"
    assert out["mese_completo"]["per_il_mese"] == "2027-11"
    assert out["mese_in_corso"]["mese"] == "2026-12"
    assert out["mese_completo"]["spread"] == pytest.approx(4.0 - rec.bond_equivalent(4.5))
    assert out["massimo_12_mesi"] == pytest.approx(out["mese_completo"]["probabilita"])
    assert rec.recession([], [], today)["stato"] == "non_valutabile"
