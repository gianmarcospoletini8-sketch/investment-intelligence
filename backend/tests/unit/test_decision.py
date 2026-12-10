"""Motore decisionale: pilastri, zone, prezzo di ingresso, confidenza, storico (ADR 0025)."""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from iip.core.provenance import Nature
from iip.engines.decision.history import decompose, fingerprint
from iip.engines.decision.judge import (
    NOT_EVALUABLE,
    DecisionInput,
    Method,
    ValueRange,
    Zone,
    evaluate,
    margin_of_safety,
    percentile,
    quality_level,
    zone_of,
)
from iip.engines.decision.metrics import risk_metrics
from iip.engines.valuation.dcf import DcfAssumptions, DcfBase, run_dcf
from iip.engines.valuation.inputs import Input

DCF = ValueRange(bear=80, base=100, bull=130)


def _x(**kw: object) -> DecisionInput:
    base = {
        "id": "T",
        "currency": "USD",
        "price": 75.0,
        "price_date": "2026-12-08",
        "dcf": DCF,
        "z_quality": 1.0,  # percentile 84 -> qualita' alta
        "z_price": 0.0,
        "z_risk": 0.0,
        "roic": 0.25,
        "wacc": 0.09,
    }
    base.update(kw)
    return DecisionInput.model_validate(base)


def test_percentile() -> None:
    assert percentile(0.0) == 50.0
    assert percentile(1.0) == pytest.approx(84.1, abs=0.1)
    assert percentile(None) is None


def test_quality_level_and_roic_cap() -> None:
    assert quality_level(70, 0.2, 0.1) == "alta"
    assert quality_level(50, None, None) == "media"
    assert quality_level(30, 0.15, 0.1) == "bassa"
    assert quality_level(90, 0.05, 0.09) == "bassa"  # ROIC sotto il WACC
    assert quality_level(None, 0.2, 0.1) is None
    # ancoraggio assoluto: ROIC molto sopra il WACC
    assert quality_level(30, 0.21, 0.09) == "media"  # +12 punti: almeno media
    assert quality_level(30, 0.40, 0.09) == "alta"  # +31 punti: alta
    assert quality_level(30, 0.15, 0.09) == "bassa"  # +6 punti: resta il confronto
    assert quality_level(70, 0.15, 0.09) == "alta"  # il floor non abbassa mai


def test_margin_of_safety_rules() -> None:
    assert margin_of_safety("alta", DCF, None)[0] == 0.20
    assert margin_of_safety("media", DCF, 0.1)[0] == 0.30
    wide = ValueRange(bear=40, base=100, bull=130)  # Bull oltre il doppio del Bear
    m, why = margin_of_safety("bassa", wide, 0.5)
    assert m == pytest.approx(0.50) and len(why) == 3
    assert margin_of_safety(None, DCF, None)[0] == 0.40
    assert margin_of_safety("alta", ValueRange(bear=-5, base=10, bull=20), None)[0] == 0.25


def test_zones() -> None:
    entry = 80.0
    assert zone_of(70, DCF, entry) is Zone.BELOW_BEAR
    assert zone_of(80, DCF, entry) is Zone.ENTRY
    assert zone_of(90, DCF, entry) is Zone.MODEST
    assert zone_of(120, DCF, entry) is Zone.FULL
    assert zone_of(131, DCF, entry) is Zone.ABOVE_BULL


def test_quality_floor_reason() -> None:
    card = evaluate(_x(z_quality=-1.0, roic=0.45, wacc=0.09, price=140.0))
    assert card.quality.level == "alta" and card.judgment == "Qualita' cara"
    assert card.quality.reason and "sarebbe bassa" in card.quality.reason


def test_card_quality_at_interesting_price() -> None:
    card = evaluate(_x())
    assert card.method is Method.DCF
    assert card.entry_price == pytest.approx(80.0)  # 100 x (1 - 20%)
    assert card.zone is Zone.BELOW_BEAR and card.zone_label == "Sotto il Bear"
    assert card.judgment == "Qualita' a prezzo interessante"
    assert card.distance_to_entry == pytest.approx(75 / 80 - 1)
    assert card.upside_to_base == pytest.approx(100 / 75 - 1)
    assert card.confidence == 1.0 and card.confidence_level == "alta"
    assert card.context.reason and "informativo" in card.context.reason


def test_judgment_matrix() -> None:
    assert evaluate(_x(price=95.0)).judgment == "Qualita', prezzo da attendere"
    assert evaluate(_x(price=140.0)).judgment == "Qualita' cara"
    media = {"z_quality": 0.0}
    assert evaluate(_x(price=69.0, **media)).judgment == "Interessante con cautela"
    assert evaluate(_x(price=95.0, **media)).judgment == "Da seguire"
    low = {"roic": 0.05}  # sotto il WACC: qualita' bassa, margine 40%
    card = evaluate(_x(price=150.0, **low))
    assert card.judgment == "Da evitare a questo prezzo"
    assert card.quality.reason and "sotto il WACC" in card.quality.reason
    assert card.entry_price == pytest.approx(60.0)
    assert evaluate(_x(price=79.0, **low)).judgment == "Economica ma fragile"


def test_multiples_fallback_and_disagreement() -> None:
    mult = ValueRange(bear=50, base=60, bull=70)
    no_dcf = evaluate(_x(dcf=None, dcf_reason="DCF non calcolabile: ricavi", multiples=mult))
    assert no_dcf.method is Method.MULTIPLES and no_dcf.values == mult
    assert no_dcf.confidence == pytest.approx(0.85)
    assert any("multipli" in r for r in no_dcf.confidence_reasons)
    both = evaluate(_x(multiples=mult))  # DCF 100 contro multipli 60: 67% di distanza
    assert both.method is Method.DCF and both.other_method_base == 60
    assert both.methods_gap == pytest.approx(100 / 60 - 1, abs=1e-4)
    assert both.margin_of_safety == pytest.approx(0.25)
    assert both.confidence == pytest.approx(0.85)


def test_not_evaluable_cases() -> None:
    none = evaluate(_x(dcf=None, dcf_reason="DCF non calcolabile: x", multiples_reason="m"))
    assert none.judgment == NOT_EVALUABLE and none.zone is None
    assert "nessun valore di riferimento" in none.reasons[0]
    noq = evaluate(_x(z_quality=None))
    assert noq.judgment == NOT_EVALUABLE and noq.margin_of_safety == 0.40
    lowconf = evaluate(_x(price_quality=0.25, quality_notes=("prezzi da una sola fonte",)))
    assert lowconf.judgment == NOT_EVALUABLE
    assert "prezzi da una sola fonte" in lowconf.confidence_reasons
    eu = evaluate(_x(price_quality=0.39))  # una sola fonte, strutturale per l'Europa
    assert eu.judgment != NOT_EVALUABLE and eu.confidence_level == "bassa"
    eu_wide = evaluate(_x(price_quality=0.39, dcf=ValueRange(bear=40, base=100, bull=130)))
    assert eu_wide.judgment != NOT_EVALUABLE  # 0,39 x 0,85 = 0,33
    negative = evaluate(_x(dcf=ValueRange(bear=-10, base=-5, bull=2)))
    assert negative.judgment == NOT_EVALUABLE


def test_risk_metrics() -> None:
    d0 = date(2020, 1, 1)
    # sale del 50% in 300 sedute, poi scende del 40%
    up = [1 + 0.5 * i / 300 for i in range(301)]
    down = [up[-1] * (1 - 0.4 * i / 200) for i in range(1, 201)]
    lv = [(d0 + timedelta(days=i), x) for i, x in enumerate(up + down)]
    m = risk_metrics(lv)
    assert m.max_drawdown == pytest.approx(-0.4)
    assert m.worst_12m is not None and m.worst_12m < -0.3
    assert m.volatility_1y is not None and m.volatility_1y > 0
    assert m.history_start == d0
    short = risk_metrics(lv[:50])
    assert short.volatility_1y is None and short.worst_12m is None
    assert risk_metrics([]).max_drawdown is None


def _base(revenue: float, debt: float = 100.0) -> DcfBase:
    src = "test"
    return DcfBase(
        currency="USD",
        revenue=Input(value=revenue, nature=Nature.OFFICIAL, source=src),
        net_debt=Input(value=debt, nature=Nature.OFFICIAL, source=src),
        shares=Input(value=10, nature=Nature.OFFICIAL, source=src),
    )


def _a(g: float, m: float, w: float) -> DcfAssumptions:
    return DcfAssumptions(
        revenue_growth=(g,) * 5,
        ebit_margin=(m,) * 5,
        tax_rate=0.25,
        sales_to_capital=1.5,
        wacc=w,
        terminal_growth=0.02,
    )


def test_decomposition_sums_to_total_change() -> None:
    old_b, old_a = _base(1000), _a(0.05, 0.20, 0.09)
    new_b, new_a = _base(1100, 50), _a(0.07, 0.18, 0.08)
    d = decompose(old_b, old_a, new_b, new_a)
    assert d.old_value == pytest.approx(run_dcf(old_b, old_a).value_per_share)
    assert d.new_value == pytest.approx(run_dcf(new_b, new_a).value_per_share)
    assert sum(c.change for c in d.contributions) == pytest.approx(d.new_value - d.old_value)
    by = {c.step: c.change for c in d.contributions}
    assert by["dati_di_partenza"] > 0 and by["crescita"] > 0
    assert by["margini"] < 0 and by["wacc"] > 0
    assert by["altre_ipotesi"] == pytest.approx(0.0)
    eur = _base(1000).model_copy(update={"currency": "EUR"})
    with pytest.raises(ValueError, match="valute"):
        decompose(old_b, old_a, eur, new_a)


def test_fingerprint_stable() -> None:
    assert fingerprint({"a": 1, "b": [1, 2]}) == fingerprint({"b": [1, 2], "a": 1})
    assert fingerprint({"a": 1}) != fingerprint({"a": 2})


def test_out_of_scale_dcf_is_discarded() -> None:
    huge = ValueRange(bear=5_000, base=9_000, bull=12_000)  # 120 volte il prezzo (COP)
    alone = evaluate(_x(dcf=huge))
    assert alone.judgment == NOT_EVALUABLE and alone.distance_to_entry is None
    assert any("fuori scala" in n for n in alone.method_notes)
    mult = ValueRange(bear=60, base=80, bull=100)
    fallback = evaluate(_x(dcf=huge, multiples=mult))
    assert fallback.method is Method.MULTIPLES and fallback.values == mult
    tiny = evaluate(_x(dcf=ValueRange(bear=1, base=5, bull=6)))  # un quindicesimo del prezzo
    assert tiny.judgment == NOT_EVALUABLE
    ok = evaluate(_x(dcf=ValueRange(bear=400, base=700, bull=740)))  # 9,3 volte: tenuto
    assert ok.method is Method.DCF
