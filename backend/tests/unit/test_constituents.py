"""Costituenti di un indice (ADR 0133)."""

from __future__ import annotations

from datetime import date
from pathlib import Path

from iip.analysis import constituents as an
from iip.core.watchlist import WatchedInstrument, Watchlist
from iip.dal.historical_universe import Membership
from iip.engines import constituents as co

MS = [
    Membership(ticker="AAPL", start=date(1996, 1, 2)),
    Membership(ticker="OLD", start=date(1996, 1, 2), end=date(2020, 3, 1)),
    Membership(ticker="NEW", start=date(2021, 6, 1)),
    Membership(ticker="BRK.B", start=date(2010, 2, 16)),
    Membership(ticker="ZZZ", start=date(2024, 1, 2), end=date(2025, 8, 18)),
]


def test_members_changes_turnover() -> None:
    at = co.as_of_day(MS, date(2026, 12, 18))
    assert at == date(2025, 8, 18)  # il file arriva fin li'
    m = {r["ticker"]: r for r in co.members(MS, at)}
    assert set(m) == {"AAPL", "NEW", "BRK.B", "ZZZ"}
    assert m["NEW"]["dal"] == "2021-06-01"
    ch = co.changes(MS, date(2020, 1, 1), at)
    assert ch[0] == {"data": "2025-08-18", "ticker": "ZZZ", "evento": "uscita"}
    assert {"data": "2020-03-01", "ticker": "OLD", "evento": "uscita"} in ch
    assert all(r["ticker"] != "AAPL" for r in ch)  # inizio dei dati, non un ingresso
    t = co.turnover(MS, at, 10)
    assert t["membri_allora"] == 3 and t["ancora_dentro"] == 2


def test_view_from_file(tmp_path: Path) -> None:
    (tmp_path / "sp500_membri.csv").write_text(
        "ticker,start_date,end_date\nAAPL,1996-01-02,\nBRK.B,2010-02-16,\nOLD,1996-01-02,2020-03-01\n"
    )
    inst = WatchedInstrument(id="AAPL", currency="USD", sources={"yfinance": "AAPL"})
    wl = Watchlist(instruments=[inst])
    v = an.view(tmp_path, wl, wl, {"BRK.B": "Berkshire"}, date(2026, 12, 18), 5)
    rows = {r["id"]: r for r in v["membri"]}
    assert (
        v["al"] == "2020-03-01"
        and v["numero"] == 3
        and rows["AAPL"]["in_watchlist"]
        and not rows["BRK-B"]["pagina"]
    )
    assert rows["BRK-B"]["nome"] == "Berkshire"
