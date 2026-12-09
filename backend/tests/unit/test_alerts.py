"""Regole degli avvisi notturni (ADR 0027)."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

import numpy as np
import pytest

from iip.engines.alerts.rules import (
    AlertKind,
    CardView,
    card_alerts,
    correlation_alerts,
    correlation_change,
    format_message,
    select_new,
)


def _card(sid: int, **kw: object) -> CardView:
    base: dict[str, object] = {
        "snapshot_id": sid,
        "instrument": "AAA",
        "as_of": "2026-12-09",
        "model_version": "1.1",
        "judgment": "Cara",
        "zone": "prezzo_pieno",
        "zone_label": "Prezzo pieno",
        "price": 120.0,
        "currency": "USD",
        "base": 100.0,
        "method": "dcf",
    }
    base.update(kw)
    return CardView.model_validate(base)


def _kinds(alerts: list) -> set[AlertKind]:  # type: ignore[type-arg]
    return {a.kind for a in alerts}


def test_no_change_no_alert() -> None:
    assert card_alerts(_card(1), _card(2)) == []


def test_zone_and_judgment() -> None:
    cur = _card(2, zone="zona_ingresso", zone_label="Zona di ingresso", price=70.0,
                judgment="Interessante con cautela")  # fmt: skip
    alerts = card_alerts(_card(1), cur)
    assert _kinds(alerts) == {AlertKind.ZONE_IN, AlertKind.JUDGMENT}
    zone = next(a for a in alerts if a.kind == AlertKind.ZONE_IN)
    assert zone.key == "zona:AAA:dentro" and zone.ref == "zona:AAA:2" and "70,00 USD" in zone.text
    out = card_alerts(cur, _card(3))
    assert AlertKind.ZONE_OUT in _kinds(out)
    # sotto il Bear conta come zona di ingresso: nessun avviso passando da una all'altra
    assert card_alerts(cur, _card(4, zone="sotto_bear", judgment=cur.judgment)) == []


def test_model_change_is_silent() -> None:
    assert card_alerts(_card(1, model_version="1.0"), _card(2, judgment="Qualita' cara")) == []


def test_personal_entry_crossing() -> None:
    down = card_alerts(_card(1, price=105.0), _card(2, price=95.0), personal_entry=100.0)
    assert [a.kind for a in down] == [AlertKind.PERSONAL_IN]
    up = card_alerts(_card(1, price=95.0), _card(2, price=101.0), personal_entry=100.0)
    assert [a.kind for a in up] == [AlertKind.PERSONAL_OUT]
    assert card_alerts(_card(1, price=95.0), _card(2, price=90.0), personal_entry=100.0) == []


def test_base_change_threshold() -> None:
    assert card_alerts(_card(1), _card(2, base=109.0)) == []
    a = card_alerts(_card(1), _card(2, base=115.0), base_cause="crescita dei ricavi +12,00")
    assert a[0].kind == AlertKind.BASE and "+15%" in a[0].text and "crescita" in a[0].text
    assert a[0].key == "base:AAA:su"
    # metodo diverso: valori non confrontabili
    assert card_alerts(_card(1), _card(2, base=150.0, method="multipli")) == []


def test_correlation_change_detects_break() -> None:
    rng = np.random.default_rng(7)
    n = 504
    common = rng.normal(0, 0.01, n)
    x = common + rng.normal(0, 0.004, n)
    y = common + rng.normal(0, 0.004, n)
    y[-60:] = rng.normal(0, 0.01, 60)  # negli ultimi 60 giorni non si muovono piu' insieme
    ch = correlation_change(x, y)
    assert ch is not None and ch.long > 0.7 and ch.short < 0.4 and ch.p_value < 0.01
    same = correlation_change(x[:-60], y[:-60])
    assert same is not None and abs(same.short - same.long) < 0.2
    assert correlation_change(x[:100], y[:100]) is None  # storia troppo corta
    with pytest.raises(ValueError):
        correlation_change(x, y[:-1])


def test_correlation_alerts_pairs() -> None:
    rng = np.random.default_rng(3)
    days = [date(2024, 1, 1) + timedelta(days=i) for i in range(504)]
    common = rng.normal(0, 0.01, 504)
    a = common + rng.normal(0, 0.004, 504)
    b = common + rng.normal(0, 0.004, 504)
    b[-60:] = rng.normal(0, 0.01, 60)
    c = rng.normal(0, 0.01, 504)
    rets = {
        "AAA": dict(zip(days, a, strict=True)),
        "BBB": dict(zip(days, b, strict=True)),
        "CCC": dict(zip(days, c, strict=True)),
    }
    out = correlation_alerts(rets)
    assert [x.instrument for x in out] == ["AAA/BBB"]
    assert out[0].key == "corr:AAA/BBB:giu" and "meno" in out[0].text


def test_select_new_dedupe() -> None:
    now = datetime(2026, 12, 9, 22, tzinfo=UTC)
    a1 = card_alerts(_card(1), _card(2, judgment="Da seguire"))[0]
    a2 = card_alerts(_card(5), _card(6, judgment="Da seguire"))[0]  # stessa key, altro evento
    assert select_new([a1], {a1.ref}, {}, now) == []  # gia' inviato
    assert select_new([a1], set(), {a1.key: now - timedelta(days=3)}, now) == []  # < 7 giorni
    assert select_new([a1], set(), {a1.key: now - timedelta(days=8)}, now) == [a1]
    assert select_new([a1, a2], set(), {}, now) == [a1]  # una volta per notte


def test_message_groups() -> None:
    alerts = card_alerts(_card(1), _card(2, zone="zona_ingresso", zone_label="Zona di ingresso",
                                         judgment="Da seguire", base=130.0))  # fmt: skip
    text = format_message(select_new(alerts, set(), {}, datetime.now(UTC)), date(2026, 12, 9))
    assert text.startswith("Investment Intelligence - avvisi del 09/12/2026")
    assert text.index("Zona di ingresso") < text.index("Giudizi cambiati") < text.index("Valore")
    assert "non sono ordini" in text
