"""Backtest: costi, imposte, simulazione, anti look-ahead, walk-forward, prove multiple
(ADR 0016)."""

from __future__ import annotations

import json
import math
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import numpy as np
import pytest
from pydantic import ValidationError
from scipy.stats import norm

from iip.core.periods import NEW_YORK, next_day_start
from iip.core.provenance import Nature, Provenance
from iip.dal.models import CorporateAction, CorporateActionKind, PriceAdjustment, PriceBar
from iip.dal.universe import ListingEvent, ListingEventType
from iip.engines.backtest.costs import (
    CostModel,
    SpreadTier,
    TaxLedger,
    ftt_rate,
    trade_cost,
)
from iip.engines.backtest.data import (
    BacktestData,
    FxPoint,
    InstrumentInput,
    ViewFactory,
    decision_time,
)
from iip.engines.backtest.engine import (
    Execution,
    Rebalance,
    SimConfig,
    realized_moves,
    rebalance_dates,
    simulate,
)
from iip.engines.backtest.overfit import (
    deflated_sharpe,
    expected_max_sharpe,
    pbo_cscv,
    probabilistic_sharpe,
)
from iip.engines.backtest.strategies import STRATEGIES
from iip.engines.backtest.study import StudySpec, configs, run_study

NOW = datetime(2026, 12, 7, tzinfo=UTC)
FREE = CostModel(
    commission_rate=0,
    commission_min_eur=0,
    spread_tiers=(SpreadTier(min_adv_eur=0, half_spread_bp=0),),
    ftt=False,
)


def _prov(known: datetime, source: str = "tiingo") -> Provenance:
    return Provenance(source_id=source, nature=Nature.OBSERVED, known_at=known, retrieved_at=NOW)


def bdays(start: date, n: int) -> list[date]:
    out, d = [], start
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


def make_bars(
    inst: str,
    days: list[date],
    closes: list[float],
    opens: list[float] | None = None,
    volume: float | None = 1e6,
    currency: str = "EUR",
) -> tuple[PriceBar, ...]:
    opens = opens or closes
    return tuple(
        PriceBar(
            instrument=inst,
            trade_date=d,
            open=Decimal(str(round(o, 6))),
            high=None,
            low=None,
            close=Decimal(str(round(c, 6))),
            volume=Decimal(str(volume)) if volume is not None else None,
            currency=currency,
            adjustment=PriceAdjustment.RAW,
            provenance=_prov(next_day_start(d, NEW_YORK)),
        )
        for d, c, o in zip(days, closes, opens, strict=True)
    )


def random_walk(seed: int, n: int, drift: float = 0.0003, vol: float = 0.015) -> list[float]:
    rng = np.random.default_rng(seed)
    r = rng.normal(drift, vol, n)
    return list(100 * np.cumprod(1 + r))


def inst(name: str, days: list[date], closes: list[float], **kw: object) -> InstrumentInput:
    opens = kw.pop("opens", None)
    volume = kw.pop("volume", 1e6)
    bars = make_bars(name, days, closes, opens, volume)  # type: ignore[arg-type]
    return InstrumentInput(instrument=name, currency="EUR", bars=bars, **kw)  # type: ignore[arg-type]


def run(
    data: BacktestData,
    strategy: str,
    params: dict[str, float],
    universe: list[str],
    cfg: SimConfig,
) -> tuple[object, object]:
    strat = STRATEGIES[strategy]
    p = strat.resolve(params)
    factory = ViewFactory(data, strat.lookback_days(p) + 30, universe)
    realized = {k: realized_moves(data.instruments[k], data) for k in universe}
    cal = data.calendar(cfg.start, cfg.end)
    return simulate(data, factory, realized, strat, p, cfg, cal), factory


# ---------------------------------------------------------------- costi e imposte


def test_ftt_dated_schedule() -> None:
    assert ftt_rate("FR", date(2025, 3, 31))[0] == 0.003
    assert ftt_rate("FR", date(2025, 4, 1))[0] == 0.004
    assert ftt_rate("IT", date(2025, 12, 31))[0] == 0.001
    assert ftt_rate("IT", date(2026, 1, 2))[0] == 0.002
    assert ftt_rate("ES", date(2021, 1, 15))[0] == 0.0
    assert ftt_rate("ES", date(2021, 1, 16))[0] == 0.002
    assert ftt_rate("US", date(2026, 1, 2))[0] == 0.0
    assert ftt_rate(None, date(2026, 1, 2))[0] == 0.0


def test_trade_cost_components() -> None:
    m = CostModel()
    c = trade_cost(m, 1000, True, adv_eur=None, isin_country="IT", day=date(2026, 3, 2))
    assert c.commission == pytest.approx(2.5)  # minimo
    assert c.spread == pytest.approx(4.0)  # 40 punti base senza volume noto
    assert c.ftt == pytest.approx(2.0)  # 0,2% dal 2026
    big = trade_cost(m, 100_000, False, adv_eur=30e6, isin_country="IT", day=date(2026, 3, 2))
    assert big.commission == pytest.approx(100)
    assert big.spread == pytest.approx(50)  # 5 punti base, titolo liquido
    assert big.ftt == 0  # vendita
    mid = m.half_spread(5e6)
    assert mid == pytest.approx(0.0015)


def test_tax_ledger_offsets_and_expiry() -> None:
    t = TaxLedger(0.26, carry_years=4)
    assert t.realize(-100, date(2020, 5, 1)) == 0
    assert t.realize(150, date(2021, 5, 1)) == pytest.approx(50 * 0.26)
    t.realize(-100, date(2020, 6, 1))
    # la minusvalenza del 2020 scade dopo il 2024
    assert t.realize(100, date(2025, 1, 2)) == pytest.approx(26)
    assert t.dividend(10) == pytest.approx(2.6)


# ---------------------------------------------------------------- simulazione


def test_rebalance_dates_last_session_of_month() -> None:
    days = bdays(date(2024, 1, 1), 70)
    got = rebalance_dates(days, Rebalance.MONTHLY)
    assert got == [date(2024, 1, 31), date(2024, 2, 29), date(2024, 3, 29)]
    assert rebalance_dates(days[:65], Rebalance.MONTHLY)[-1] == date(2024, 2, 29)


def test_buy_at_next_open_known_value() -> None:
    days = bdays(date(2024, 1, 1), 30)
    closes = [100.0] * 30
    closes[1:] = [110.0] * 29
    opens = list(closes)
    opens[1] = 105.0  # il giorno dopo la decisione apre a 105 e chiude a 110
    data = BacktestData({"A": inst("A", days, closes, opens=opens)}, data_as_of=NOW)
    cfg = SimConfig(start=days[0], end=days[-1], costs=FREE, rebalance=Rebalance.QUARTERLY)
    res, _ = run(data, "compra_e_tieni", {}, ["A"], cfg)
    assert res.nav[0] == pytest.approx(10_000)
    assert res.nav[-1] == pytest.approx(10_000 * 110 / 105)


def test_buy_and_hold_waits_for_first_prices() -> None:
    days = bdays(date(2024, 1, 1), 60)
    late = days[30:]
    data = BacktestData(
        {"A": inst("A", late, [100.0] * 29 + [120.0]), "B": inst("B", days, [10.0] * 60)},
        data_as_of=NOW,
    )
    cfg = SimConfig(start=days[0], end=days[-1], costs=FREE, rebalance=Rebalance.WEEKLY)
    res, _ = run(data, "compra_e_tieni", {}, ["A"], cfg)
    bought = [r for r in res.rebalances if r.weights]
    assert len(bought) == 1 and bought[0].day >= late[0]
    assert res.nav[-1] == pytest.approx(12_000)


def test_execution_at_close_option() -> None:
    days = bdays(date(2024, 1, 1), 30)
    closes = [100.0] + [110.0] * 29
    opens = [100.0, 105.0] + [110.0] * 28
    data = BacktestData({"A": inst("A", days, closes, opens=opens)}, data_as_of=NOW)
    cfg = SimConfig(
        start=days[0],
        end=days[-1],
        costs=FREE,
        execution=Execution.CLOSE,
        rebalance=Rebalance.QUARTERLY,
    )
    res, _ = run(data, "compra_e_tieni", {}, ["A"], cfg)
    assert res.nav[-1] == pytest.approx(10_000)


def test_costs_and_ftt_charged_on_buy() -> None:
    days = bdays(date(2026, 1, 1), 30)
    data = BacktestData(
        {"A": inst("A", days, [50.0] * 30, isin_country="IT", volume=None)}, data_as_of=NOW
    )
    cfg = SimConfig(start=days[0], end=days[-1], rebalance=Rebalance.QUARTERLY)
    res, _ = run(data, "compra_e_tieni", {}, ["A"], cfg)
    # 10.000: commissione 10 + mezzo spread 40 bp (volume ignoto) + imposta 0,2%
    # (acquisto ridotto per pagare i costi con la liquidita' disponibile)
    paid = res.commission + res.spread + res.ftt
    assert res.nav[-1] == pytest.approx(10_000 - paid)
    assert paid == pytest.approx(10_000 * 0.007 / 1.007, rel=1e-6)
    assert res.ftt == pytest.approx(paid * 0.2 / 0.7, rel=0.01)


def test_dividend_to_cash_and_split_neutral() -> None:
    days = bdays(date(2024, 1, 1), 40)
    closes = [100.0] * 10 + [50.0] * 30  # split 2:1 al giorno 10
    actions = (
        CorporateAction(
            instrument="A",
            ex_date=days[10],
            kind=CorporateActionKind.SPLIT,
            value=Decimal(2),
            currency=None,
            provenance=_prov(next_day_start(days[9], NEW_YORK)),
        ),
        CorporateAction(
            instrument="A",
            ex_date=days[20],
            kind=CorporateActionKind.CASH_DIVIDEND,
            value=Decimal(1),
            currency="EUR",
            provenance=_prov(next_day_start(days[5], NEW_YORK)),
        ),
    )
    closes[20:] = [49.0] * 20  # il prezzo scende del dividendo
    data = BacktestData({"A": inst("A", days, closes, actions=actions)}, data_as_of=NOW)
    cfg = SimConfig(start=days[0], end=days[-1], costs=FREE, rebalance=Rebalance.QUARTERLY)
    res, _ = run(data, "compra_e_tieni", {}, ["A"], cfg)
    assert res.nav[-1] == pytest.approx(10_000)  # split neutro, dividendo compensa la caduta
    assert res.dividends == pytest.approx(10_000 / 50 * 1, rel=1e-6)


def test_delisting_liquidated_with_exit_return() -> None:
    days = bdays(date(2024, 1, 1), 40)
    ev = ListingEvent(
        instrument="ISIN:IT0000000001",
        venue="XMIL",
        event_type=ListingEventType.DELISTED,
        event_date=days[20],
        provenance=_prov(next_day_start(days[25], NEW_YORK)),
    )
    listed = ListingEvent(
        instrument="ISIN:IT0000000001",
        venue="XMIL",
        event_type=ListingEventType.LISTED,
        event_date=date(2010, 1, 4),
        provenance=_prov(datetime(2010, 1, 5, tzinfo=UTC)),
    )
    data = BacktestData(
        {
            "A": inst("A", days[:20], [100.0] * 20, listing=(listed, ev)),
            "B": inst("B", days, [100.0] * 40),  # calendario oltre l'uscita
        },
        data_as_of=NOW,
    )
    cfg = SimConfig(start=days[0], end=days[-1], costs=FREE, rebalance=Rebalance.QUARTERLY)
    res, _ = run(data, "compra_e_tieni", {}, ["A"], cfg)
    assert res.exits and res.exits[0]["titolo"] == "A"
    assert res.nav[-1] == pytest.approx(7_000)


def test_universe_from_listing_events_and_prices() -> None:
    days = bdays(date(2024, 1, 1), 60)
    ipo = ListingEvent(
        instrument="ISIN:FR0000000002",
        venue="XPAR",
        event_type=ListingEventType.LISTED,
        # ammissione annunciata in anticipo: nota dal primo giorno, effettiva al giorno 40
        event_date=days[40],
        provenance=_prov(next_day_start(days[0], NEW_YORK)),
    )
    data = BacktestData(
        {
            "A": inst("A", days, [100.0] * 60),
            # prezzi presenti prima della quotazione ufficiale (dato errato): non entra
            "B": inst("B", days, [100.0] * 60, listing=(ipo,)),
        },
        data_as_of=NOW,
    )
    f = ViewFactory(data, 60, ["A", "B"])
    v = f.view(days[20])
    assert v.universe == ("A",)
    assert v.deduced_from_prices == frozenset({"A"})
    assert f.view(days[45]).universe == ("A", "B")


def test_view_hides_future_and_late_revisions() -> None:
    days = bdays(date(2024, 1, 1), 30)
    bars = list(make_bars("A", days, [100.0] * 30))
    # correzione della barra del giorno 5 arrivata dopo il giorno 20
    late = bars[5].model_copy(
        update={"close": Decimal("999"), "provenance": _prov(next_day_start(days[20], NEW_YORK))}
    )
    data = BacktestData({"A": InstrumentInput("A", "EUR", tuple(bars) + (late,))}, data_as_of=NOW)
    v = ViewFactory(data, 60, ["A"]).view(days[10])
    assert max(b.trade_date for b in v.bars("A")) == days[10]
    assert all(b.close == Decimal(100) for b in v.bars("A"))
    assert v.as_of == decision_time(days[10])


def test_weights_validated() -> None:
    days = bdays(date(2024, 1, 1), 30)
    data = BacktestData({"A": inst("A", days, [100.0] * 30)}, data_as_of=NOW)
    strat = STRATEGIES["pesi_uguali"]
    bad = type(strat)(
        "leva",
        "",
        {},
        lambda v, p: {"A": 1.5},
        lambda p: 14,  # type: ignore[arg-type,return-value]
    )
    f = ViewFactory(data, 30, ["A"])
    realized = {"A": realized_moves(data.instruments["A"], data)}
    cfg = SimConfig(start=days[0], end=days[-1], costs=FREE)
    with pytest.raises(ValueError, match="leva"):
        simulate(data, f, realized, bad, {}, cfg, data.calendar(days[0], days[-1]))


def test_adv_cap_reduces_order() -> None:
    days = bdays(date(2024, 1, 1), 40)
    # controvalore medio 100 * 1.000 = 100.000 euro: il 5% e' 5.000
    data = BacktestData({"A": inst("A", days, [100.0] * 40, volume=1000)}, data_as_of=NOW)
    cfg = SimConfig(start=days[25], end=days[-1], costs=FREE, rebalance=Rebalance.QUARTERLY)
    res, _ = run(data, "compra_e_tieni", {}, ["A"], cfg)
    assert res.rebalances[0].capped == 1
    assert res.rebalances[0].turnover == pytest.approx(0.5)


def test_fx_conversion_of_usd_position() -> None:
    days = bdays(date(2024, 1, 1), 30)
    bars = make_bars("U", days, [100.0] * 30, currency="USD")
    fx = tuple(
        FxPoint(
            d,
            1.0 if i < 15 else 1.25,
            datetime.combine(d, datetime.min.time(), UTC) + timedelta(hours=15),
        )
        for i, d in enumerate(days)
    )
    data = BacktestData({"U": InstrumentInput("U", "USD", bars)}, fx={"USD": fx}, data_as_of=NOW)
    cfg = SimConfig(start=days[0], end=days[-1], costs=FREE, rebalance=Rebalance.QUARTERLY)
    res, _ = run(data, "compra_e_tieni", {}, ["U"], cfg)
    assert res.nav[-1] == pytest.approx(10_000 / 1.25)  # il dollaro si deprezza del 20%


# ---------------------------------------------------------------- anti look-ahead


def _panel(n: int = 700, k: int = 6, seed: int = 1) -> tuple[list[date], BacktestData]:
    days = bdays(date(2022, 1, 3), n)
    ins = {
        f"S{i}": inst(f"S{i}", days, random_walk(seed + i, n, drift=0.0002 * i)) for i in range(k)
    }
    return days, BacktestData(ins, data_as_of=NOW)


def _perturb_after(data: BacktestData, t: date, late_past_event: bool) -> BacktestData:
    rng = np.random.default_rng(99)
    out = {}
    for k, v in data.instruments.items():
        bars = tuple(
            b
            if b.trade_date <= t
            else b.model_copy(
                update={"close": b.close * Decimal(str(round(rng.uniform(0.5, 2), 4)))}
            )
            for b in v.bars
        )
        # split futuro; con ``late_past_event`` anche un dividendo passato noto solo dopo T
        acts: tuple[CorporateAction, ...] = (
            CorporateAction(
                instrument=k,
                ex_date=t + timedelta(days=30),
                kind=CorporateActionKind.SPLIT,
                value=Decimal(3),
                currency=None,
                provenance=_prov(next_day_start(t, NEW_YORK) + timedelta(days=40)),
            ),
            CorporateAction(
                instrument=k,
                ex_date=t - timedelta(days=60),
                kind=CorporateActionKind.CASH_DIVIDEND,
                value=Decimal(5),
                currency="EUR",
                provenance=_prov(next_day_start(t, NEW_YORK) + timedelta(days=2)),
            ),
        )
        if not late_past_event:
            acts = acts[:1]
        out[k] = InstrumentInput(k, v.currency, bars, acts)
    return BacktestData(out, data_as_of=NOW)


@pytest.mark.parametrize("cut", [300, 450, 600])
@pytest.mark.parametrize(
    ("strategy", "params"),
    [
        ("momentum", {"lookback_mesi": 6, "numero_titoli": 2}),
        ("bassa_volatilita", {"giorni": 60, "numero_titoli": 3}),
        ("trend_sma", {"giorni": 50}),
    ],
)
def test_future_data_does_not_change_past(
    cut: int, strategy: str, params: dict[str, float]
) -> None:
    days, data = _panel()
    t = days[cut]
    cfg = SimConfig(start=days[0], end=days[-1], costs=CostModel())
    universe = sorted(data.instruments)
    a, _ = run(data, strategy, params, universe, cfg)
    b, _ = run(_perturb_after(data, t, late_past_event=False), strategy, params, universe, cfg)
    wa = [(r.day, r.weights) for r in a.rebalances if r.day <= t]
    wb = [(r.day, r.weights) for r in b.rebalances if r.day <= t]
    assert wa == wb and len(wa) > 5
    na = [v for d, v in zip(a.dates, a.nav, strict=True) if d <= t]
    nb = [v for d, v in zip(b.dates, b.nav, strict=True) if d <= t]
    assert na == pytest.approx(nb, rel=1e-12)
    # un evento passato registrato dopo T cambia i rendimenti realizzati (l'investitore
    # lo ha incassato) ma non le decisioni prese fino a T
    c, _ = run(_perturb_after(data, t, late_past_event=True), strategy, params, universe, cfg)
    assert [(r.day, r.weights) for r in c.rebalances if r.day <= t] == wa


# ---------------------------------------------------------------- prove multiple


def test_expected_max_sharpe_close_to_monte_carlo() -> None:
    assert expected_max_sharpe(1, 1.0) == 0
    rng = np.random.default_rng(0)
    mc = rng.standard_normal((20_000, 100)).max(axis=1).mean()
    assert expected_max_sharpe(100, 1.0) == pytest.approx(mc, abs=0.1)
    assert expected_max_sharpe(1000, 1.0) > expected_max_sharpe(100, 1.0)


def test_probabilistic_sharpe_normal_case() -> None:
    sr, n = 0.05, 1000
    assert probabilistic_sharpe(sr, 0.0, n, 0.0, 3.0) == pytest.approx(
        norm.cdf(sr * math.sqrt(n - 1) / math.sqrt(1 + sr**2 / 2))
    )


def test_deflated_sharpe_falls_with_more_trials() -> None:
    rng = np.random.default_rng(3)
    r = rng.normal(0.0005, 0.01, 1000)
    trials = rng.normal(0, 0.02, 20)
    few = deflated_sharpe(r, trials, total_trials=20)
    many = deflated_sharpe(r, trials, total_trials=2000)
    assert many.probability < few.probability < few.probabilistic_vs_zero
    assert many.trials == 2000 and many.trials_in_this_run == 20


def test_pbo_noise_vs_real_edge() -> None:
    rng = np.random.default_rng(5)
    noise = rng.normal(0, 0.01, (1600, 20))
    p = pbo_cscv(noise)
    assert 0.25 < p.probability < 0.75
    edge = noise.copy()
    edge[:, 7] += 0.004  # una configurazione davvero migliore
    assert pbo_cscv(edge).probability < 0.05
    with pytest.raises(ValueError):
        pbo_cscv(noise[:, :1])


# ---------------------------------------------------------------- studio completo


def _spec(**kw: object) -> StudySpec:
    base: dict[str, object] = {
        "nome": "prova-momentum",
        "strategia": "momentum",
        "parametri": {"salta_mesi": 1},
        "griglia": {"lookback_mesi": [3, 6], "numero_titoli": [2, 3]},
        "dal": "2022-01-03",
        "walk_forward": {"mesi_stima": 12, "mesi_prova": 6},
    }
    base.update(kw)
    return StudySpec.model_validate(base)


def test_example_file_is_valid() -> None:
    path = Path(__file__).resolve().parents[3] / "config" / "backtest_esempio.json"
    spec = StudySpec.model_validate(json.loads(path.read_text()))
    assert len(configs(spec)) == 4 and spec.nota


def test_spec_validation() -> None:
    with pytest.raises(ValidationError, match="sconosciuta"):
        _spec(strategia="magia")
    with pytest.raises(ValidationError, match="sconosciuti"):
        _spec(griglia={"finestra": [1, 2]})
    with pytest.raises(ValidationError, match="fuori dall'intervallo"):
        _spec(griglia={"lookback_mesi": [1, 6]})
    with pytest.raises(ValidationError, match="extra"):
        _spec(leva=2)
    with pytest.raises(ValidationError, match="massimo"):
        _spec(griglia={"lookback_mesi": list(range(2, 25)), "numero_titoli": list(range(1, 11))})
    assert len(configs(_spec())) == 4
    assert _spec(tasse_plusvalenze=True).cost_model().capital_gains_tax == 0.26


def test_study_walk_forward_vault_and_trials() -> None:
    days, data = _panel(n=900)
    spec = _spec(benchmark="S0")
    universe = [f"S{i}" for i in range(1, 6)]
    res = run_study(data, spec, universe, previous_trials=6)
    assert len(res.configs) == 4
    assert res.deflated.trials == 10
    assert res.vault is None and res.vault_start is not None
    assert res.walk_forward, "servono finestre di walk-forward"
    dev_end = res.development.summary.end
    assert dev_end < res.vault_start
    for w in res.walk_forward:
        assert (w.test_start - w.train_end).days >= 31  # embargo di un mese
        assert w.test_end <= dev_end
    assert res.walk_forward_oos is not None
    assert res.walk_forward_oos.nav[0][0] >= res.walk_forward[0].test_start
    assert res.pbo is not None and 0 <= res.pbo.probability <= 1
    assert res.development.benchmark is not None
    opened = run_study(data, spec, universe, open_vault=True)
    assert opened.vault is not None
    assert opened.vault.summary.start == opened.vault_start
    assert opened.final_params == res.final_params


def test_delisting_contradicted_by_later_prices_is_ignored() -> None:
    # modulo SEC 25 per obbligazioni scadute: le azioni continuano a essere scambiate
    days = bdays(date(2024, 1, 1), 60)
    bond = ListingEvent(
        instrument="CIK0000320193",
        venue="Nasdaq",
        event_type=ListingEventType.DELISTED,
        event_date=days[5],
        provenance=_prov(next_day_start(days[5], NEW_YORK)),
    )
    data = BacktestData({"A": inst("A", days, [100.0] * 60, listing=(bond,))}, data_as_of=NOW)
    v = ViewFactory(data, 60, ["A"]).view(days[30])
    assert v.universe == ("A",) and v.deduced_from_prices == frozenset({"A"})
    assert realized_moves(data.instruments["A"], data).exit_date is None


def test_pbo_identical_configurations_are_not_losses() -> None:
    rng = np.random.default_rng(3)
    col = rng.normal(0, 0.01, (800, 1))
    assert pbo_cscv(np.hstack([col] * 4)).probability == pytest.approx(0.5)


def test_benchmark_never_bought_is_reported() -> None:
    days, data = _panel(n=900)
    usd = make_bars("U", days, [100.0] * len(days), currency="USD")
    instruments = dict(data.instruments)
    instruments["U"] = InstrumentInput("U", "USD", usd)  # nessun cambio EUR/USD
    data2 = BacktestData(instruments, fx={}, data_as_of=data.data_as_of)
    res = run_study(data2, _spec(benchmark="U"), [f"S{i}" for i in range(1, 6)])
    assert res.development.benchmark is None
    assert any("benchmark U mai comprato" in w and "cambio EUR/USD" in w for w in res.warnings)
