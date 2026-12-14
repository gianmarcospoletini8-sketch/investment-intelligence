"""Dividendo netto reale (ADR 0046)."""

from __future__ import annotations

import pytest

from iip.engines.tax.dividends import country_of, net_dividend


def test_us_with_and_without_w8ben() -> None:
    d = net_dividend(100.0, "US")
    assert d.foreign_withheld == pytest.approx(15)
    assert d.italian_tax == pytest.approx(0.26 * 85)  # 26% sul netto della ritenuta
    assert d.net == pytest.approx(62.9)
    assert d.recoverable == 0 and d.note == "W-8BEN applicato"
    no = net_dividend(100.0, "US", w8ben=False)
    assert no.net == pytest.approx(70 * 0.74)
    assert no.recoverable == pytest.approx(15) and no.net_if_recovered == pytest.approx(62.9)


def test_germany_switzerland_refund() -> None:
    de = net_dividend(100.0, "DE")
    assert de.foreign_withheld == pytest.approx(26.375)
    assert de.recoverable == pytest.approx(11.375)
    assert de.effective_rate == pytest.approx(1 - 0.73625 * 0.74)
    ch = net_dividend(100.0, "CH")
    assert ch.recoverable == pytest.approx(20) and "AFC" in ch.note


def test_italy_and_unknown() -> None:
    it = net_dividend(100.0, "IT")
    assert it.net == pytest.approx(74) and it.foreign_withheld == 0
    unk = net_dividend(100.0, "JP")
    assert unk.net == pytest.approx(74) and "non in tabella" in unk.note


def test_country_of() -> None:
    assert country_of("DE0007164600", "EUR", False) == "DE"
    assert country_of(None, "USD", True) == "US"
    assert country_of(None, "EUR", False) is None


def test_dividend_table_with_fake_series(monkeypatch: pytest.MonkeyPatch) -> None:
    from datetime import UTC, date, datetime
    from types import SimpleNamespace

    from iip.analysis import dividends
    from iip.config import Settings
    from iip.core.watchlist import WatchedInstrument, Watchlist

    def pt(d: date, close: float, div: float | None = None) -> SimpleNamespace:
        return SimpleNamespace(trade_date=d, close=close, dividend=div)

    data = {
        "KO": [
            pt(date(2025, 3, 1), 60, 0.5),
            pt(date(2026, 3, 1), 60, 0.5),
            pt(date(2026, 9, 1), 60, 0.5),
            pt(date(2026, 12, 1), 50),
        ],
        "SAP": [pt(date(2026, 5, 1), 200, 2.0), pt(date(2026, 12, 1), 200)],
        "VWRL": [pt(date(2026, 6, 1), 100, 1.0), pt(date(2026, 12, 1), 100)],
        "NODIV": [pt(date(2026, 12, 1), 10)],
    }  # fmt: skip

    def fake(repo: object, iid: str, prefs: object, as_of: object, years: int) -> tuple:
        if iid not in data:
            raise ValueError("nessun prezzo")
        return SimpleNamespace(points=data[iid]), []

    monkeypatch.setattr(dividends, "load_series", fake)
    wl = Watchlist(
        instruments=[
            WatchedInstrument(id="KO", currency="USD", sources={"x": "KO"},
                              subject="CIK0000021344"),
            WatchedInstrument(id="SAP", currency="EUR", sources={"x": "SAP"}, subject="LEI",
                              isin="DE0007164600"),
            WatchedInstrument(id="VWRL", currency="EUR", sources={"x": "VWRL"}),
            WatchedInstrument(id="NODIV", currency="EUR", sources={"x": "N"}, subject="LEI"),
            WatchedInstrument(id="MISSING", currency="EUR", sources={"x": "M"}),
        ]
    )  # fmt: skip
    out = dividends.dividend_table(None, wl, Settings(), datetime(2026, 12, 14, tzinfo=UTC))  # type: ignore[arg-type]
    rows = {r["id"]: r for r in out["titoli"]}
    assert set(rows) == {"KO", "SAP", "VWRL"}
    ko = rows["KO"]
    assert ko["paese"] == "US" and ko["pagamenti"] == 2  # quello del 2025 e' fuori dai 12 mesi
    assert ko["rendimento_lordo"] == pytest.approx(1.0 / 50)
    assert ko["rendimento_netto"] == pytest.approx(0.629 / 50)
    assert rows["SAP"]["recuperabile_per_azione"] == pytest.approx(2.0 * 0.11375)
    assert rows["VWRL"]["tipo"] == "ETF" and rows["VWRL"]["aliquota_effettiva"] == pytest.approx(
        0.26
    )
