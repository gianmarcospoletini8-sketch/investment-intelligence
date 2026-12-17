from datetime import date

import pytest

from iip.engines.decision.simulation import (
    COMMISSION_MIN,
    ExitRule,
    simulate_buy_and_hold,
    simulate_signal,
)


def _months(n: int) -> list[date]:
    out = []
    y, m = 2020, 1
    for _ in range(n):
        out.append(date(y, m, 28))
        m += 1
        if m == 13:
            y, m = y + 1, 1
    return out


def _flat(ids: list[str], dates: list[date], level: float = 100.0) -> dict[str, dict[date, float]]:
    return {i: dict.fromkeys(dates, level) for i in ids}


def test_no_signal_keeps_cash() -> None:
    d = _months(24)
    lv = _flat(["A"], d)
    r = simulate_signal("x", "X", d, {}, lv, lv)
    assert r.end_value == pytest.approx(10_000)
    assert r.trades == 0 and r.costs_eur == 0
    assert r.avg_cash_share == pytest.approx(1.0)
    assert r.max_drawdown == 0


def test_tranches_capped_at_max_weight_and_sold_after_12_months() -> None:
    d = _months(30)
    lv = _flat(["A"], d)
    sig = {x: {"A"} for x in d}  # segnale sempre attivo
    r = simulate_signal("x", "X", d, sig, lv, lv)
    # al massimo 10%: quattro tranche da 2,5% poi stop, fino alle vendite dopo 12 mesi
    first_year = r.points[11]
    assert first_year.cash_share == pytest.approx(0.90, abs=0.002)
    # costi: minimo 2,50 euro per ordine (tranche da ~250 euro)
    assert r.costs_eur == pytest.approx(r.trades * COMMISSION_MIN)
    # prezzo fermo: si perdono solo le commissioni
    assert r.end_value == pytest.approx(10_000 - r.costs_eur)
    sells = r.trades - 4  # ogni vendita libera spazio per un nuovo acquisto
    assert sells > 0


def test_gain_follows_price_and_execution_is_next_session() -> None:
    d = _months(14)
    mark = {"A": {x: 100.0 + 10 * k for k, x in enumerate(d)}}
    exe = {"A": {x: 105.0 + 10 * k for k, x in enumerate(d)}}  # qualche giorno dopo
    r = simulate_signal("x", "X", d, {d[0]: {"A"}}, exe, mark)
    # 250 euro comprati a 105, rivenduti a 225 dopo 12 mesi
    bought_qty = (250 - COMMISSION_MIN) / 105
    proceeds = bought_qty * exe["A"][d[12]]
    assert r.points[12].value == pytest.approx(10_000 - 250 + proceeds - COMMISSION_MIN)
    assert r.trades == 2


def test_missing_price_carries_last_value() -> None:
    d = _months(4)
    lv = {"A": {d[0]: 100.0, d[1]: 100.0, d[3]: 100.0}}  # buco al terzo mese
    r = simulate_signal("x", "X", d, {d[0]: {"A"}}, lv, lv)
    assert r.points[2].value == pytest.approx(r.points[1].value)


def test_buy_and_hold_rescales_available_weights() -> None:
    d = _months(13)
    lv = {"A": {x: 100.0 * (1.1**k) for k, x in enumerate(d)}}
    r = simulate_buy_and_hold("i", "I", d, {"A": 0.6, "B": 0.4}, lv, lv)
    assert r is not None
    assert r.trades == 1  # B senza prezzi: tutto su A
    assert r.end_value == pytest.approx((10_000 - 10) * 1.1**12)
    assert r.annual_return is not None and r.annual_return > 1
    assert r.avg_cash_share == 0


def test_drawdown() -> None:
    d = _months(13)
    path = [100, 120, 60, 90] + [90] * 9
    lv = {"A": dict(zip(d, map(float, path), strict=True))}
    r = simulate_buy_and_hold("i", "I", d, {"A": 1.0}, lv, lv)
    assert r is not None
    assert r.max_drawdown == pytest.approx(-0.5)


def test_buy_and_hold_without_prices_is_none() -> None:
    assert simulate_buy_and_hold("i", "I", _months(3), {"A": 1.0}, {}, {}) is None


def test_signal_off_sells_when_flagged_and_counts_holding() -> None:
    d = _months(10)
    lv = _flat(["A"], d)
    r = simulate_signal(
        "x",
        "X",
        d,
        {d[0]: {"A"}},
        lv,
        lv,
        exit_rule=ExitRule.SIGNAL_OFF,
        exits={d[4]: {"A"}},
        buy_signal="ciclo",
    )
    assert r.trades == 2
    assert r.avg_hold_months == 4
    assert r.exit_rule == "segnale_spento" and r.buy_signal == "ciclo"
    assert r.points[5].cash_share == pytest.approx(1.0)


def test_signal_off_without_flag_holds_beyond_12_months() -> None:
    d = _months(20)
    lv = _flat(["A"], d)
    r = simulate_signal("x", "X", d, {d[0]: {"A"}}, lv, lv, exit_rule=ExitRule.SIGNAL_OFF)
    assert r.trades == 1
    assert r.avg_hold_months == 19  # ancora aperto alla fine


def test_no_rebuy_in_the_month_of_the_exit() -> None:
    d = _months(3)
    lv = _flat(["A"], d)
    sig = {x: {"A"} for x in d}
    r = simulate_signal(
        "x", "X", d, sig, lv, lv, exit_rule=ExitRule.ABOVE_BULL, exits={d[1]: {"A"}}
    )
    # mese 0 compra, mese 1 vende (e non ricompra), mese 2 ricompra
    assert r.trades == 3


def test_trailing_stop_sells_after_25_percent_drop_from_peak() -> None:
    d = _months(6)
    path = [100.0, 130.0, 110.0, 97.0, 120.0, 120.0]  # 97 = -25,4% da 130
    lv = {"A": dict(zip(d, path, strict=True))}
    r = simulate_signal("x", "X", d, {d[0]: {"A"}}, lv, lv, exit_rule=ExitRule.TRAILING)
    assert r.trades == 2
    assert r.avg_hold_months == 3


def test_idle_money_stays_in_core_etf() -> None:
    d = _months(13)
    etf = {x: 100.0 * 1.01**k for k, x in enumerate(d)}  # +1% al mese
    lv = {"ETF": etf, "A": dict.fromkeys(d, 100.0)}
    no_signal = simulate_signal("x", "X", d, {}, lv, lv, core="ETF")
    # tutto nell'ETF dal primo mese: solo la commissione d'ingresso
    assert no_signal.end_value == pytest.approx((10_000 - 10) * 1.01**12)
    assert no_signal.core == "ETF"
    assert no_signal.avg_cash_share == pytest.approx(1.0)


def test_buy_sells_core_and_sale_goes_back_to_core() -> None:
    d = _months(4)
    lv = {"ETF": dict.fromkeys(d, 100.0), "A": dict.fromkeys(d, 100.0)}
    r = simulate_signal(
        "x",
        "X",
        d,
        {d[1]: {"A"}},
        lv,
        lv,
        exit_rule=ExitRule.SIGNAL_OFF,
        exits={d[2]: {"A"}},
        core="ETF",
    )
    # mese 0: ETF; mese 1: vendo ETF, compro A; mese 2: vendo A, ricompro ETF
    assert r.trades == 2  # contano solo i titoli
    assert r.points[1].cash_share == pytest.approx(0.975, abs=0.002)
    assert r.points[3].cash_share == pytest.approx(1.0)
    assert r.end_value == pytest.approx(10_000 - r.costs_eur)
    # 250 euro tornati liquidi sono sotto la banda del 5%: restano in liquidita'
    assert r.costs_eur == pytest.approx(10 + 3 * COMMISSION_MIN, abs=0.01)
    tight = simulate_signal(
        "x",
        "X",
        d,
        {d[1]: {"A"}},
        lv,
        lv,
        exit_rule=ExitRule.SIGNAL_OFF,
        exits={d[2]: {"A"}},
        core="ETF",
        band=0.0,
    )
    assert tight.costs_eur == pytest.approx(10 + 4 * COMMISSION_MIN, abs=0.01)


def test_cash_earns_short_rate() -> None:
    d = _months(13)
    r = simulate_signal("x", "X", d, {}, {}, {}, cash_rate=dict.fromkeys(d, 0.03))
    assert r.end_value == pytest.approx(10_000 * 1.03, rel=1e-3)


def test_weighted_core_follows_model_weights() -> None:
    d = _months(3)
    lv = {"E1": dict.fromkeys(d, 100.0), "E2": dict.fromkeys(d, 50.0)}
    plan = {d[0]: {"E1": 0.6, "E2": 0.2}, d[2]: {"E2": 1.0}}
    r = simulate_signal("x", "X", d, {}, lv, lv, core=plan, core_name="modello")
    assert r.core == "modello"
    # mese 0: 60% E1, 20% E2, 20% liquidita'; mese 2: tutto su E2 (vendo E1, compro E2)
    assert r.core_switches == 4
    assert r.end_value == pytest.approx(10_000 - r.costs_eur, abs=0.01)


def test_half_returns_show_each_half() -> None:
    d = _months(25)  # 24 mesi: 12 di crescita, poi 12 fermi
    path = [100 * 1.21 ** (k / 12) if k <= 12 else 121.0 for k in range(25)]
    lv = {"A": dict(zip(d, path, strict=True))}
    r = simulate_buy_and_hold("i", "I", d, {"A": 1.0}, lv, lv)
    assert r is not None
    first, second = r.half_returns
    assert first == pytest.approx(0.21, abs=0.01)
    assert second == pytest.approx(0.0, abs=1e-9)


# --- imposte italiane e bollo (ADR 0042) -------------------------------------------------


def test_taxes_on_stock_gain_sale() -> None:
    d = _months(14)
    mark = {"A": {x: 100.0 + 10 * k for k, x in enumerate(d)}}
    exe = {"A": {x: 105.0 + 10 * k for k, x in enumerate(d)}}
    gross = simulate_signal("x", "X", d, {d[0]: {"A"}}, exe, mark)
    net = simulate_signal("x", "X", d, {d[0]: {"A"}}, exe, mark, taxes=True)
    qty = (250 - COMMISSION_MIN) / 105
    gain = qty * exe["A"][d[12]] - COMMISSION_MIN - 250  # al netto delle due commissioni
    assert net.taxes_eur == pytest.approx(0.26 * gain)
    assert net.stamp_eur is not None and 0 < net.stamp_eur < 1  # 0,2% l'anno su ~250-500 euro
    assert net.end_value == pytest.approx(gross.end_value - net.taxes_eur - net.stamp_eur)
    assert gross.taxes_eur is None and net.exit_tax_eur == 0


def test_stock_losses_offset_later_gains() -> None:
    d = _months(26)
    # A perde nel primo anno, B guadagna nel secondo: la minusvalenza di A copre B
    a = {x: 100.0 if k < 12 else 50.0 for k, x in enumerate(d)}
    b = {x: 100.0 if k < 24 else 200.0 for k, x in enumerate(d)}
    lv = {"A": a, "B": b}
    r = simulate_signal("x", "X", d, {d[0]: {"A"}, d[12]: {"B"}}, lv, lv, taxes=True)
    loss = 250 - (250 - COMMISSION_MIN) / 100 * 50 + COMMISSION_MIN
    # la seconda tranche e' il 2,5% del valore dopo la vendita di A (prima della
    # commissione di acquisto di B; il bollo del mese e' trascurabile)
    tranche_b = (r.points[12].value + COMMISSION_MIN) * 0.025
    gain_b = (tranche_b - COMMISSION_MIN) / 100 * 200 - COMMISSION_MIN - tranche_b
    assert r.taxes_eur == pytest.approx(0.26 * (gain_b - loss), rel=1e-4)


def test_etf_gains_not_offset_and_exit_tax_in_curve() -> None:
    d = _months(13)
    lv = {"S": {x: 100.0 * (1.1**k) for k, x in enumerate(d)}}
    gross = simulate_buy_and_hold("i", "I", d, {"S": 1.0}, lv, lv)
    net = simulate_buy_and_hold("i", "I", d, {"S": 1.0}, lv, lv, taxes=True, etfs={"S"})
    assert gross is not None and net is not None
    # la curva netta vale quanto resterebbe vendendo tutto: imposta latente gia' tolta
    assert net.exit_tax_eur is not None and net.exit_tax_eur > 0
    assert net.end_value < gross.end_value - net.exit_tax_eur
    assert net.taxes_eur == 0
    # nessun guadagno = nessuna imposta latente
    flat = _flat(["S"], d)
    r = simulate_buy_and_hold("i", "I", d, {"S": 1.0}, flat, flat, taxes=True, etfs={"S"})
    assert r is not None and r.exit_tax_eur == 0


def test_etf_gain_taxed_even_with_stock_losses() -> None:
    from iip.engines.decision.simulation import _Taxes

    t = _Taxes(True)
    assert t.stock(-100.0, date(2020, 5, 1)) == 0
    assert t.etf(100.0, date(2020, 6, 1)) == pytest.approx(26.0)  # ETF: niente compensazione
    assert t.stock(60.0, date(2021, 1, 1)) == 0  # titolo: compensato dallo zainetto
    assert t.stock(100.0, date(2025, 1, 1)) == pytest.approx(26.0)  # 40 rimasti scaduti
    assert t.latent([50.0], [-50.0], date(2025, 2, 1)) == 0  # perdita ETF compensa titoli
    assert t.latent([], [30.0, -10.0], date(2025, 2, 1)) == pytest.approx(0.26 * 30)


def test_classic_portfolios_rebalance_on_drift() -> None:
    from iip.analysis.calibration import CLASSIC_BAND, CLASSICS

    for _, w in CLASSICS.values():
        assert 0 < sum(w.values()) <= 1
    d = _months(24)
    lv = {"A": {x: 100.0 * 1.05**k for k, x in enumerate(d)}, "B": _flat(["B"], d)["B"]}
    r = simulate_signal(
        "classico_x", "X", d, {}, lv, lv, core={d[0]: {"A": 0.5, "B": 0.5}}, band=CLASSIC_BAND
    )
    # due acquisti iniziali, poi pochi ribilanciamenti (non uno al mese)
    assert 2 < r.core_switches < 2 + 2 * 12
    assert r.end_value > 10_000
