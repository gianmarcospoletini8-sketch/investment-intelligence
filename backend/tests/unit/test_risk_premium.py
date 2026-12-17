"""Premio al rischio implicito (ADR 0076): CAPE portato a oggi, premio, storia."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

import pytest

from iip.engines.regime import risk_premium as rp

AS_OF = datetime(2026, 12, 12, 22, tzinfo=UTC)


def cape_versions() -> list[tuple[date, float, datetime]]:
    out = []
    for y in range(2003, 2027):
        for m in range(1, 13):
            if (y, m) > (2026, 11):
                continue
            end = date(y, m, 28)
            out.append(
                (end, 20.0 + (y - 2003), datetime(y, m, 28, tzinfo=UTC) + timedelta(days=10))
            )
    # correzione del mese 2026-11 nota solo dopo AS_OF: ignorata
    out.append((date(2026, 11, 28), 99.0, AS_OF + timedelta(days=1)))
    return out


def daily(start: date, end: date, value: float) -> list[tuple[date, float]]:
    return [(start + timedelta(days=i), value) for i in range((end - start).days + 1)]


def test_premium_today() -> None:
    spy = daily(date(2026, 11, 1), date(2026, 11, 30), 500.0) + [(date(2026, 12, 11), 550.0)]
    real = daily(date(2003, 1, 1), date(2026, 12, 11), 2.0)
    nominal = [(date(2026, 12, 11), 4.0)]
    out = rp.premium(cape_versions(), spy, real, nominal, AS_OF)
    assert out["cape_mese"] == "2026-11" and out["cape_mese_valore"] == 43.0
    assert out["cape_oggi"] == pytest.approx(43.0 * 1.1)
    assert out["giorno"] == "2026-12-11" and out["cape_portato_a_oggi"] is True
    ey = 1 / (43.0 * 1.1)
    assert out["premio"] == pytest.approx(ey - 0.02)
    assert out["premio_nominale"] == pytest.approx(ey - 0.04)
    # CAPE in salita ogni anno: oggi e' il premio piu' basso della storia
    assert out["percentile_storico"] == 0 and out["stato"] == "basso"
    assert out["storico"][0]["mese"] == "2003-01"


def test_missing_data() -> None:
    assert rp.premium([], [], [], [], AS_OF)["stato"] == "non_valutabile"
    out = rp.premium(cape_versions(), [], [], [], AS_OF)
    assert out["stato"] == "non_valutabile" and "DFII10" in out["motivo"]
    assert out["cape_portato_a_oggi"] is False and out["cape_oggi"] == 43.0
