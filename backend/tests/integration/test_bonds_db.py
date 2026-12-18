"""Calcolatore BTP con la curva BCE AAA salvata (ADR 0126)."""

from __future__ import annotations

from datetime import UTC, date, datetime

import pytest

from iip.analysis import bonds
from iip.core.units import Unit, UnitKind
from iip.dal.adapters import ecb_yc
from iip.db.repository import Repository
from tests.integration.conftest import URL  # noqa: F401
from tests.integration.test_valuation_db import _rate

PCT = Unit(kind=UnitKind.PERCENT, label="percent, continuous compounding")
DAY = date(2026, 12, 10)
AS_OF = datetime(2026, 12, 11, 12, tzinfo=UTC)


@pytest.fixture
def curve(repo: Repository) -> Repository:
    repo.upsert_source(ecb_yc.INFO)
    pts = {"spot_1Y": "2.0", "spot_5Y": "2.4", "spot_10Y": "2.8"}
    old = _rate("ECB:YC_AAA", "spot_10Y", "9.9", date(2026, 12, 1), "ecb_yc", PCT)
    facts = [_rate("ECB:YC_AAA", m, v, DAY, "ecb_yc", PCT) for m, v in pts.items()]
    repo.add_facts([*facts, old])
    return repo


def test_curve_latest_day_annual(curve: Repository) -> None:
    c, day = bonds.aaa_curve(curve, AS_OF)
    assert day == DAY and set(c) == {1.0, 5.0, 10.0}
    assert c[10.0] == pytest.approx(0.0284, abs=1e-4)


def test_view_spread(curve: Repository) -> None:
    v = bonds.view(
        curve, 100.0, 0.035, date(2033, 12, 1), date(2026, 12, 11), 2, 0.125, 0.03, AS_OF
    )
    a = v["curva_aaa"]
    assert a["del"] == "2026-12-10"
    assert 0.024 < a["tasso_stessa_scadenza"] < 0.029
    assert a["spread_stimato"] == pytest.approx(
        v["rendimento_lordo_annuo_effettivo"] - a["tasso_stessa_scadenza"]
    )
    assert v["conto_deposito"]["netto_dopo_bollo"] == pytest.approx(0.03 * 0.74 - 0.002)


def test_stale_curve_ignored(curve: Repository) -> None:
    late = datetime(2027, 2, 1, tzinfo=UTC)
    assert bonds.aaa_curve(curve, late) == ({}, None)
    v = bonds.view(curve, 99.0, 0.03, date(2030, 6, 1), date(2027, 2, 1), 2, 0.125, None, late)
    assert v["curva_aaa"] is None and "conto_deposito" not in v
