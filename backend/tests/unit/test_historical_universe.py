"""Universo storico per la taratura (ADR 0032): campione, periodi, nomi, piano."""

from datetime import date
from pathlib import Path

from iip.core.watchlist import WatchedInstrument, Watchlist
from iip.dal.adapters import sec_listings
from iip.dal.historical_universe import (
    HistoricalEtf,
    HistoricalPlan,
    HistoricalStock,
    Membership,
    covers,
    excluded_at,
    extended_watchlist,
    instrument_id,
    last_known_date,
    load_etfs,
    load_membership,
    members_at,
    name_key,
    parse_cik_lookup,
    required_window,
    sample_tickers,
)
from iip.jobs.historical import facts_cover

CONFIG = Path(__file__).resolve().parents[3] / "config" / "storico"


def m(t: str, a: str, b: str | None = None) -> Membership:
    return Membership(
        ticker=t, start=date.fromisoformat(a), end=date.fromisoformat(b) if b else None
    )


def test_membership_file_is_complete() -> None:
    ms = load_membership(CONFIG / "sp500_membri.csv")
    assert len(ms) > 1200
    now = members_at(ms, date(2026, 8, 18))
    assert 495 <= len(now) <= 510
    assert {"AAPL", "MSFT", "XOM"} <= now
    # Lehman Brothers (ticker dopo il fallimento) era nell'indice a inizio 2008, non a fine
    assert "LEHMQ" in members_at(ms, date(2008, 1, 2))
    assert "LEHMQ" not in members_at(ms, date(2008, 12, 31))


def test_last_known_date() -> None:
    ms = load_membership(CONFIG / "sp500_membri.csv")
    assert last_known_date(ms) == date(2026, 8, 18)
    assert last_known_date([m("A", "2020-01-01", "2021-05-03"), m("B", "2021-02-01")]) == date(
        2021, 5, 3
    )


def test_sample_is_fixed_and_independent_of_order() -> None:
    ms = load_membership(CONFIG / "sp500_membri.csv")
    a = sample_tickers(ms, 300)
    b = sample_tickers(list(reversed(ms)), 300)
    assert a == b and len(a) == 300 and len(set(a)) == 300
    # solo ticker presenti nell'indice dal 2010 in poi
    by = {x.ticker for x in ms if x.overlaps(date(2010, 1, 1))}
    assert set(a) <= by
    # con un seme diverso il campione cambia
    assert sample_tickers(ms, 300, seed="altro") != a


def test_sample_excludes_members_gone_before_since() -> None:
    ms = [
        m("OLD", "1996-01-02", "2005-03-01"),
        m("NEW", "2012-01-03"),
        m("MID", "2001-01-01", "2011-06-30"),
    ]
    assert sorted(sample_tickers(ms, 10)) == ["MID", "NEW"]


def test_windows_and_coverage() -> None:
    periods = [m("X", "2005-01-01", "2012-06-30"), m("X", "2015-01-01", "2016-12-31")]
    w = required_window(periods, date(2010, 1, 1), date(2026, 12, 11))
    assert w == (date(2010, 1, 1), date(2016, 12, 31))
    assert covers((date(2009, 12, 20), date(2016, 12, 20)), w)
    assert not covers((date(2013, 5, 1), date(2026, 12, 10)), w)  # ticker riusato dopo
    assert not covers((None, None), w)
    still = required_window([m("Y", "2020-03-01")], date(2010, 1, 1), date(2026, 12, 11))
    assert still == (date(2020, 3, 1), date(2026, 12, 11))


def test_facts_cover_needs_history_before_entry() -> None:
    w = (date(2012, 1, 1), date(2020, 6, 30))
    assert facts_cover((date(2010, 12, 31), date(2020, 3, 31)), w)
    assert not facts_cover((date(2014, 12, 31), date(2020, 3, 31)), w)
    assert not facts_cover((date(2010, 12, 31), date(2015, 12, 31)), w)


def test_name_key_and_cik_lookup() -> None:
    assert name_key("Alpha Natural Resources, Inc.") == "ALPHA NATURAL RESOURCES"
    assert name_key("ALPHA NATURAL RESOURCES INC/DE/") == "ALPHA NATURAL RESOURCES"
    assert name_key("The Procter & Gamble Company") == "PROCTER AND GAMBLE"
    text = (
        "ALPHA NATURAL RESOURCES INC/DE/:0001301063:\n"
        "ALPHA NATURAL RESOURCES, INC.:0001528129:\n"
        "riga senza codice\n"
    )
    out = parse_cik_lookup(text)
    assert out["ALPHA NATURAL RESOURCES"] == {"CIK0001301063", "CIK0001528129"}


def test_sec_ticker_ciks_keeps_all_share_classes() -> None:
    payload = {
        "fields": ["cik", "name", "ticker", "exchange"],
        "data": [
            [1067983, "BERKSHIRE HATHAWAY INC", "BRK-B", "NYSE"],
            [1067983, "BERKSHIRE HATHAWAY INC", "BRK-A", "NYSE"],
            [320193, "Apple Inc.", "AAPL", "Nasdaq"],
        ],
    }
    out = sec_listings.parse_ticker_ciks(payload)
    assert out == {
        "BRK-B": "CIK0001067983",
        "BRK-A": "CIK0001067983",
        "AAPL": "CIK0000320193",
    }
    assert instrument_id("BRK.B") == "BRK-B"
    assert sec_listings.parse_cik_names(payload) == {
        "CIK0001067983": "BERKSHIRE HATHAWAY INC",
        "CIK0000320193": "Apple Inc.",
    }


def test_etf_list_is_valid_and_has_no_watchlist_duplicates() -> None:
    etfs = load_etfs(CONFIG / "etf.json")
    ids = [e.id for e in etfs]
    assert len(ids) == len(set(ids)) >= 100
    assert not {"SPY", "QQQ", "IWM", "IEF", "GLD", "EEM"} & set(ids)
    assert {"Obbligazioni", "Settori USA", "Paesi sviluppati"} <= {e.categoria for e in etfs}


def _wl() -> Watchlist:
    return Watchlist(
        instruments=[
            WatchedInstrument(
                id="AAPL", currency="USD", sources={"tiingo": "AAPL"}, subject="CIK0000320193"
            ),
            WatchedInstrument(id="SPY", currency="USD", sources={"tiingo": "SPY"}),
        ]
    )


def test_extended_watchlist_by_date() -> None:
    plan = HistoricalPlan(
        stocks=[
            HistoricalStock(
                ticker="LEHX",
                id="LEHX",
                status="pronto",
                listed=False,
                cik="CIK0000000001",
                sources={"tiingo": "LEHX"},
                periods=[m("LEHX", "2005-01-01", "2012-09-15")],
            ),
            HistoricalStock(
                ticker="NEWX",
                id="NEWX",
                status="pronto",
                listed=True,
                cik="CIK0000000002",
                sources={"tiingo": "NEWX", "yfinance": "NEWX"},
                periods=[m("NEWX", "2018-01-01")],
            ),
            HistoricalStock(
                ticker="GONE",
                id="GONE",
                status="senza_prezzi",
                listed=False,
                periods=[m("GONE", "2005-01-01", "2014-01-01")],
            ),
            HistoricalStock(
                ticker="AAPL", id="AAPL", status="watchlist", periods=[m("AAPL", "1996-01-02")]
            ),
        ],
        etfs=["XLK"],
    )
    etfs = [
        HistoricalEtf(id="XLK", nome="Tecnologia", categoria="Settori USA"),
        HistoricalEtf(id="XLF", nome="Finanza", categoria="Settori USA"),
    ]
    full = extended_watchlist(_wl(), plan, etfs)
    assert [i.id for i in full.instruments] == ["AAPL", "SPY", "LEHX", "NEWX", "XLK"]
    xlk = full.instrument("XLK")
    assert xlk is not None and xlk.riferimento and xlk.sources == {"yfinance": "XLK"}
    lehx = full.instrument("LEHX")
    assert lehx is not None and lehx.subject == "CIK0000000001" and lehx.benchmark == "SPY"
    in_2011 = extended_watchlist(_wl(), plan, [], on=date(2011, 6, 30))
    assert [i.id for i in in_2011.instruments] == ["AAPL", "SPY", "LEHX"]
    in_2020 = extended_watchlist(_wl(), plan, [], on=date(2020, 6, 30))
    assert [i.id for i in in_2020.instruments] == ["AAPL", "SPY", "NEWX"]
    assert excluded_at(_wl(), plan, date(2011, 6, 30)) == ["GONE"]
    assert excluded_at(_wl(), plan, date(2020, 6, 30)) == []
