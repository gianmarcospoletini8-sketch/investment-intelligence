"""Portafoglio simulato e revisioni del diario (ADR 0028)."""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from iip.engines.backtest.costs import CostModel
from iip.engines.paper.journal import Action, add_months, outcome, review
from iip.engines.paper.ledger import (
    Bar,
    FxTable,
    InstrumentPrices,
    Order,
    Side,
    portfolio_var,
    run_ledger,
)

D0 = date(2026, 1, 5)  # lunedi'
FREE = CostModel(commission_rate=0, commission_min_eur=0, spread_tiers=(
    {"min_adv_eur": 0, "half_spread_bp": 0},), ftt=False)  # fmt: skip


def _bars(start: date, closes: list[float], opens: list[float] | None = None) -> tuple[Bar, ...]:
    out, d = [], start
    for i, c in enumerate(closes):
        while d.weekday() >= 5:
            d += timedelta(days=1)
        o = opens[i] if opens else c
        out.append(Bar(day=d, open_tr=o, close_tr=c, close_raw=c, traded_value=1e9))
        d += timedelta(days=1)
    return tuple(out)


def _prices() -> dict[str, InstrumentPrices]:
    aaa = _bars(D0, [100, 110, 120, 130, 140], [100, 105, 115, 125, 135])
    return {
        "AAA": InstrumentPrices(id="AAA", currency="EUR", bars=aaa),
        "BBB": InstrumentPrices(id="BBB", currency="USD", bars=_bars(D0, [50, 50, 50, 50, 50])),
        "ITA": InstrumentPrices(id="ITA", currency="EUR", isin_country="IT",
                                bars=_bars(D0, [10, 10, 10, 10, 10])),
    }  # fmt: skip


FX = FxTable({"USD": [(D0 - timedelta(days=5), 0.5)]})  # 1 USD = 0,5 EUR


def test_no_orders() -> None:
    r = run_ledger(10_000, [], _prices(), FX, D0 + timedelta(days=10))
    assert r.start is None and r.nav == 10_000 and r.trades == []


def test_buy_next_open_no_lookahead() -> None:
    # ordine scritto lunedi': si esegue all'apertura di martedi' (105), non alla chiusura di lunedi'
    orders = [Order(id=1, decided=D0, instrument="AAA", side=Side.BUY, amount_eur=1050)]
    r = run_ledger(10_000, orders, _prices(), FX, D0 + timedelta(days=4), costs=FREE)
    t = r.trades[0]
    assert t.status == "eseguito" and t.executed == D0 + timedelta(days=1) and t.price == 105
    pos = r.positions[0]
    assert pos.units == pytest.approx(10) and pos.value_eur == pytest.approx(1400)
    assert r.nav == pytest.approx(10_000 - 1050 + 1400)
    assert r.curve[0].day == D0 + timedelta(days=1)  # dal giorno dopo il primo ordine
    assert r.curve[-1].nav == pytest.approx(r.nav)


def test_pending_and_cancel() -> None:
    last = D0 + timedelta(days=4)  # venerdi'
    orders = [Order(id=1, decided=last, instrument="AAA", side=Side.BUY, amount_eur=500)]
    r = run_ledger(10_000, orders, _prices(), FX, last)
    assert r.trades[0].status == "in_attesa" and r.cash == 10_000
    canc = orders + [Order(id=2, decided=last, instrument="AAA", side=Side.CANCEL, target_id=1)]
    assert run_ledger(10_000, canc, _prices(), FX, last).trades[0].status == "annullato"
    # annullamento dopo l'esecuzione: ignorato
    early = [Order(id=1, decided=D0, instrument="AAA", side=Side.BUY, amount_eur=500),
             Order(id=2, decided=D0 + timedelta(days=3), instrument="AAA", side=Side.CANCEL,
                   target_id=1)]  # fmt: skip
    r = run_ledger(10_000, early, _prices(), FX, last)
    assert r.trades[0].status == "eseguito" and r.notes


def test_costs_fx_and_ftt() -> None:
    orders = [
        Order(id=1, decided=D0, instrument="BBB", side=Side.BUY, amount_eur=1000),
        Order(id=2, decided=D0, instrument="ITA", side=Side.BUY, amount_eur=1000),
    ]
    r = run_ledger(10_000, orders, _prices(), FX, D0 + timedelta(days=4))
    by = {t.instrument: t for t in r.trades}
    # 0,10% -> 1 EUR, sotto il minimo di 2,50; mezzo spread 5 punti base -> 0,50
    assert by["BBB"].costs_eur == pytest.approx(2.5 + 0.5)
    assert by["ITA"].costs_eur == pytest.approx(2.5 + 0.5 + 2.0)  # imposta italiana 0,2%
    pos = {p.instrument: p for p in r.positions}
    assert pos["BBB"].units == pytest.approx(1000 / (50 * 0.5))
    assert r.cash == pytest.approx(10_000 - 2000 - 3 - 5)


def test_insufficient_cash_and_sells() -> None:
    orders = [
        Order(id=1, decided=D0, instrument="AAA", side=Side.BUY, amount_eur=9000),
        Order(id=2, decided=D0, instrument="BBB", side=Side.BUY, amount_eur=2000),
        Order(id=3, decided=D0 + timedelta(days=1), instrument="AAA", side=Side.SELL,
              amount_eur=1150),
        Order(id=4, decided=D0 + timedelta(days=2), instrument="AAA", side=Side.SELL,
              sell_all=True),
        Order(id=5, decided=D0, instrument="ITA", side=Side.SELL, sell_all=True),
    ]  # fmt: skip
    r = run_ledger(10_000, orders, _prices(), FX, D0 + timedelta(days=4), costs=FREE)
    by = {t.order_id: t for t in r.trades}
    assert by[2].status == "non_eseguito" and "liquidita'" in by[2].note
    assert by[5].status == "non_eseguito"
    assert by[3].status == "eseguito" and by[3].amount_eur == pytest.approx(1150)
    # 9000 a 105 = 85,714 unita'; vendute 10 a 115; il resto a 125
    assert by[3].realized_eur == pytest.approx(1150 - 9000 * 10 / (9000 / 105))
    assert by[4].amount_eur == pytest.approx((9000 / 105 - 10) * 125)
    assert r.positions == []
    assert r.nav == pytest.approx(r.cash)
    assert r.realized_eur == pytest.approx(r.nav - 10_000)


def test_benchmark_and_drawdown() -> None:
    orders = [Order(id=1, decided=D0, instrument="AAA", side=Side.BUY, amount_eur=5000)]
    r = run_ledger(10_000, orders, _prices(), FX, D0 + timedelta(days=4),
                   benchmark={"AAA": 0.5, "BBB": 0.5}, costs=FREE)  # fmt: skip
    # meta' in AAA comprata a 105 (chiusura finale 140), meta' in BBB fermo
    assert r.benchmark_return == pytest.approx(0.5 * (140 / 105 - 1))
    assert r.max_drawdown == pytest.approx(0)
    missing = run_ledger(10_000, orders, _prices(), FX, D0 + timedelta(days=4),
                         benchmark={"ZZZ": 1.0})  # fmt: skip
    assert missing.benchmark_return is None and missing.notes


def test_portfolio_var() -> None:
    n = 300
    closes = [100.0]
    for i in range(n - 1):
        closes.append(closes[-1] * (1.01 if i % 2 else 0.98))
    p = {"AAA": InstrumentPrices(id="AAA", currency="EUR", bars=_bars(D0, closes))}
    v = portfolio_var({"AAA": 0.5}, p, FX, D0 + timedelta(days=500))
    assert v is not None and v.var == pytest.approx(0.01, abs=1e-9)  # meta' di -2%
    assert portfolio_var({}, p, FX, D0) is None
    short = {"AAA": InstrumentPrices(id="AAA", currency="EUR", bars=_bars(D0, closes[:30]))}
    assert portfolio_var({"AAA": 1.0}, short, FX, D0 + timedelta(days=60)) is None


def test_journal_reviews() -> None:
    assert add_months(date(2026, 1, 31), 1) == date(2026, 2, 28)
    assert add_months(date(2026, 11, 15), 3) == date(2027, 2, 15)
    assert outcome(Action.BUY, 0.05) == "a_favore"
    assert outcome(Action.NO_BUY, 0.05) == "contro"
    assert outcome(Action.SELL, -0.05) == "a_favore"
    assert outcome(Action.WAIT, 0.01) == "neutra"
    assert outcome(Action.BUY, None) == "n.d."
    r = review(Action.BUY, date(2026, 1, 10), 3, date(2026, 4, 10), 0.12, 0.04)
    assert r.reached and r.excess == pytest.approx(0.08) and r.outcome == "a_favore"
    assert not review(Action.BUY, date(2026, 1, 10), 6, date(2026, 4, 10), 0.1, 0.0).reached
