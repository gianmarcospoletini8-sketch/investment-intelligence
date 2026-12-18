from datetime import date

import pytest

from iip.engines.bonds import analyse, coupon_dates, interpolate

SETTLE = date(2026, 12, 17)


def test_coupon_dates() -> None:
    prev, dates = coupon_dates(SETTLE, date(2028, 6, 1), 2)
    assert prev == date(2026, 12, 1)
    assert dates == [date(2027, 6, 1), date(2027, 12, 1), date(2028, 6, 1)]


def test_par_bond_on_coupon_date_yields_coupon() -> None:
    out = analyse(100.0, 0.04, date(2031, 12, 17), SETTLE)
    assert out["rateo"] == pytest.approx(0.0)
    assert out["rendimento_lordo"] == pytest.approx(0.04, abs=1e-9)
    # netto: cedola al netto del 12,5%, nessuna plusvalenza a 100
    assert out["rendimento_netto"] == pytest.approx(0.035, abs=1e-9)
    assert out["rendimento_netto_dopo_bollo"] == pytest.approx(0.033, abs=1e-9)
    assert 4.4 < out["duration_macaulay"] < 4.6
    assert out["tassi"]["+100"]["variazione"] < 0 < out["tassi"]["-100"]["variazione"]


def test_discount_bond_and_accrued() -> None:
    out = analyse(95.0, 0.02, date(2030, 6, 1), SETTLE, deposit_rate=0.03)
    assert out["rateo"] == pytest.approx(1.0 * 16 / 182, rel=1e-6)
    assert out["rendimento_lordo"] > 0.02  # comprato sotto la pari
    assert out["rendimento_netto"] < out["rendimento_lordo"]
    dep = out["conto_deposito"]
    assert dep["netto_dopo_bollo"] == pytest.approx(0.03 * 0.74 - 0.002)
    assert out["minusvalenza_a_scadenza"] == 0


def test_premium_bond_has_loss_at_maturity() -> None:
    out = analyse(108.0, 0.06, date(2029, 12, 17), SETTLE)
    assert out["minusvalenza_a_scadenza"] == pytest.approx(8.0)
    assert out["rendimento_lordo"] < 0.06


def test_errors_and_interpolate() -> None:
    with pytest.raises(ValueError):
        analyse(100, 0.03, date(2020, 1, 1), SETTLE)
    assert interpolate({0.25: 0.02, 10.0: 0.03}, 5.125) == pytest.approx(0.025)
    assert interpolate({0.25: 0.02}, 30) == 0.02
    assert interpolate({}, 1) is None
