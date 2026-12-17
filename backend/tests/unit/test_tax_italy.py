"""Fiscalita' italiana (ADR 0039): costo medio, redditi di capitale e diversi, zainetto
con scadenza, amministrato contro dichiarativo, titoli di Stato al 48,08%."""

from __future__ import annotations

from datetime import date

import pytest

from iip.engines.tax.italy import (
    Category,
    LossCarry,
    Operation,
    Realized,
    Regime,
    Side,
    compute_tax,
    expiring,
    realize,
    sale_tax_preview,
    stamp_duty,
)

S, E, G, N = Category.STOCK, Category.ETF, Category.GOVT, Category.ETF_NON_UCITS


def r(day: str, cat: Category, x: float, name: str = "X") -> Realized:
    return Realized(day=date.fromisoformat(day), instrument=name, category=cat, result_eur=x)


def test_average_cost_with_fees() -> None:
    ops = [
        Operation(day=date(2026, 1, 2), instrument="A", category=S, side=Side.BUY,
                  quantity=10, amount_eur=1000, fees_eur=5),
        Operation(day=date(2026, 2, 2), instrument="A", category=S, side=Side.BUY,
                  quantity=10, amount_eur=1200, fees_eur=5),
        Operation(day=date(2026, 3, 2), instrument="A", category=S, side=Side.SELL,
                  quantity=5, amount_eur=650, fees_eur=5),
    ]  # fmt: skip
    sold, pos = realize(ops)
    # costo medio (2210 / 20) x 5 = 552,5; incasso 645
    assert sold[0].result_eur == pytest.approx(92.5)
    assert pos["A"]["quantita"] == 15 and pos["A"]["costo_eur"] == pytest.approx(1657.5)
    with pytest.raises(ValueError, match="in portafoglio solo"):
        realize([*ops, ops[-1].model_copy(update={"quantity": 100})])


def test_etf_gain_is_capital_income_but_etf_loss_fills_the_bag() -> None:
    res = compute_tax([r("2026-02-01", E, -1000), r("2026-03-01", E, 600), r("2026-04-01", S, 700)])
    k = {ln.day.month: ln for ln in res.lines}
    assert k[3].kind == "reddito_di_capitale" and k[3].tax_eur == pytest.approx(156)
    assert k[4].offset_eur == pytest.approx(700) and k[4].tax_eur == 0
    assert res.carry[0].amount_eur == pytest.approx(300) and res.carry[0].year == 2026
    assert res.carry[0].expires == date(2030, 12, 31)


def test_administered_does_not_refund_but_declarative_nets_the_year() -> None:
    events = [r("2026-01-10", S, 1000), r("2026-12-10", S, -1000)]
    adm = compute_tax(events, Regime.ADMINISTERED)
    dec = compute_tax(events, Regime.DECLARATIVE)
    assert adm.tax_total_eur == pytest.approx(260) and adm.carry[0].amount_eur == pytest.approx(
        1000
    )
    assert dec.tax_total_eur == pytest.approx(0) and dec.carry == []


def test_declarative_uses_previous_years_oldest_first() -> None:
    carry = [LossCarry(year=2022, amount_eur=300), LossCarry(year=2024, amount_eur=500)]
    res = compute_tax([r("2026-05-05", S, 600)], Regime.DECLARATIVE, carry)
    assert res.tax_total_eur == pytest.approx(0)
    assert [(c.year, round(c.amount_eur, 2)) for c in res.carry] == [(2024, 200.0)]


def test_carry_expires_after_four_years() -> None:
    carry = [LossCarry(year=2021, amount_eur=500)]
    res = compute_tax([r("2026-01-15", S, 400)], Regime.ADMINISTERED, carry)
    assert res.tax_total_eur == pytest.approx(104) and res.expired[0].year == 2021
    ok = compute_tax([r("2025-12-31", S, 400)], Regime.ADMINISTERED, carry)
    assert ok.tax_total_eur == 0


def test_government_bonds_weighted() -> None:
    res = compute_tax([r("2026-03-01", G, 1000)])
    assert res.tax_total_eur == pytest.approx(1000 * 0.4808 * 0.26)  # circa 12,5%
    loss = compute_tax([r("2026-03-01", G, -1000), r("2026-04-01", S, 1000)])
    assert loss.lines[1].offset_eur == pytest.approx(480.8)


def test_non_ucits_only_flagged() -> None:
    res = compute_tax([r("2026-03-01", N, 500)])
    assert res.tax_total_eur == 0 and res.lines[0].kind == "non_calcolato" and res.warnings


def test_preview_expiring_and_stamp_duty() -> None:
    carry = [LossCarry(year=2022, amount_eur=100)]
    prev = sale_tax_preview(1000, S, carry, date(2026, 6, 1))
    assert prev["imposta_eur"] == pytest.approx(234) and prev["zainetto_usato_eur"] == 100
    assert sale_tax_preview(1000, E, carry, date(2026, 6, 1))["imposta_eur"] == pytest.approx(260)
    assert [c.year for c in expiring(carry, date(2026, 6, 1))] == [2022]
    assert expiring(carry, date(2025, 6, 1)) == []
    assert stamp_duty(10_000, 365) == pytest.approx(20)


def test_harvest_ideas_use_only_offsettable_gains() -> None:
    from iip.engines.tax.italy import Category, harvest_ideas

    pos = [
        ("ETF1", Category.ETF, 5000.0),  # reddito di capitale: non compensa
        ("A", Category.STOCK, 300.0),
        ("B", Category.STOCK, 800.0),
        ("BTP", Category.GOVT, 1000.0),
        ("C", Category.STOCK, -50.0),
    ]
    ideas = harvest_ideas(1000.0, pos)
    assert [i.instrument for i in ideas] == ["BTP", "B"]
    btp, b = ideas
    # 1000 di plusvalenza su titoli di Stato valgono 480,80 di zainetto
    assert btp.loss_used_eur == pytest.approx(480.8) and btp.share_to_sell == 1.0
    assert b.loss_used_eur == pytest.approx(519.2)
    assert b.share_to_sell == pytest.approx(519.2 / 800)
    assert sum(i.tax_saved_eur for i in ideas) == pytest.approx(260.0)
    assert harvest_ideas(100.0, [("ETF1", Category.ETF, 5000.0)]) == []


def test_tax_loss_alert_text() -> None:
    from datetime import date

    from iip.engines.alerts.rules import AlertKind, tax_loss_alert

    a = tax_loss_alert(2022, 1234.4, date(2026, 12, 31), ["vendere il 50% di B"])
    assert a.kind is AlertKind.TAX_LOSS and a.ref == "minus:2022:1234"
    assert "1.234 euro" in a.text and "31/12/2026" in a.text and "50% di B" in a.text
