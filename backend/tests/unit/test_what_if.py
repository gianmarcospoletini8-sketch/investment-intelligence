from datetime import date, timedelta

import pytest

from iip.engines.what_if import net_daily, simulate

D0 = date(2020, 1, 1)


def days(rs: list[float]) -> list[tuple[date, float]]:
    return [(D0 + timedelta(days=i + 1), r) for i, r in enumerate(rs)]


def test_net_daily_taxes_dividends_only() -> None:
    price = days([0.01, 0.0])
    total = days([0.01, 0.02])  # 2% di dividendo il secondo giorno
    out = net_daily(price, total)
    assert out[0][1] == pytest.approx(0.01)
    assert out[1][1] == pytest.approx(0.02 * 0.74)


def test_gain_with_tax_stamp_commission() -> None:
    # +10% il primo giorno, poi fermo per 365 giorni
    rets = [(D0 + timedelta(days=1), 0.10), (D0 + timedelta(days=366), 0.0)]
    s = simulate(rets, D0, 1000.0, commission=5.0)
    assert s is not None
    assert s["valore_lordo"] == pytest.approx(995 * 1.1)
    gain = 995 * 1.1 - 5 - 1000
    assert s["plusvalenza"] == pytest.approx(gain)
    assert s["imposte"] == pytest.approx(0.26 * gain)
    # bollo: 1 giorno su 995, 365 giorni su 1094.5
    assert s["bollo"] == pytest.approx(995 * 0.002 / 365 + 1094.5 * 0.002)
    assert s["netto"] == pytest.approx(995 * 1.1 - 5 - 0.26 * gain - s["bollo"])
    assert s["commissioni"] == 10.0


def test_loss_no_tax_and_drawdown() -> None:
    s = simulate(days([-0.2, 0.1]), D0, 1000.0)
    assert s is not None and s["imposte"] == 0
    assert s["perdita_massima"] == pytest.approx(-0.2)
    assert s["minusvalenza_compensabile"] == pytest.approx(1000 - 1000 * 0.8 * 1.1)


def test_no_data_after_start() -> None:
    assert simulate(days([0.1]), D0 + timedelta(days=5), 1000.0) is None
    assert simulate(days([0.1]), D0, 5.0, commission=5.0) is None
