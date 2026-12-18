"""Look-through del portafoglio (ADR 0135)."""

# ruff: noqa: E501
from __future__ import annotations

import pytest

from iip.analysis import look_through as an
from iip.core.watchlist import WatchedInstrument, Watchlist
from iip.engines import look_through as lt

ISHARES = """iShares Core MSCI World UCITS ETF
Fondo al:,"16/dic/2026"
Azioni in circolazione,"1.000.000"
 
Ticker,Nome,Settore,Asset Class,Valore di mercato,Ponderazione (%),Area geografica
"AAPL","APPLE INC","IT","Azionario","1.000,00","5,10","Stati Uniti"
"MSFT","MICROSOFT CORP","IT","Azionario","900,00","4,50","Stati Uniti"
"NESN","NESTLE SA","Beni di consumo","Azionario","100,00","0,40","Svizzera"
"EUR","EUR CASH","Liquidità","Contanti","10,00","0,05","Europa"
 
"Le informazioni contenute..."
"""

GENERIC = (
    "ticker;nome;settore;paese;peso\nAAPL;Apple;IT;Stati Uniti;10\nNVDA;Nvidia;IT;Stati Uniti;8\n"
)


def test_parse_ishares_and_generic() -> None:
    p = lt.parse_holdings(ISHARES)
    assert p.formato == "ishares" and [h.ticker for h in p.holdings][:2] == ["AAPL", "MSFT"]
    assert p.holdings[0].peso == pytest.approx(0.051) and p.holdings[0].paese == "Stati Uniti"
    g = lt.parse_holdings(GENERIC)
    assert g.formato == "generico" and g.somma == pytest.approx(0.18)
    bad = lt.parse_holdings("a,b\n1,2\n")
    assert not bad.holdings and "intestazione" in bad.scartate[0]


def test_combine_direct_plus_etfs() -> None:
    world = tuple(lt.parse_holdings(ISHARES).holdings)
    tech = tuple(lt.parse_holdings(GENERIC).holdings)
    out = lt.combine(
        [
            lt.Position(id="AAPL", valore=1000, settore="IT", paese="Stati Uniti"),
            lt.Position(id="SWDA", valore=10000, composizione=world),
            lt.Position(id="TECH", valore=5000, composizione=tech),
        ]
    )
    top = out["titoli"][0]
    assert top["ticker"] == "AAPL" and top["valore"] == pytest.approx(1000 + 510 + 500)
    assert set(top["via"]) == {"diretto", "SWDA", "TECH"}
    assert out["non_attribuito"] == pytest.approx(10000 * (1 - 0.1005) + 5000 * 0.82)
    ov = out["sovrapposizioni"][0]
    assert ov["titoli_comuni"] == 1 and ov["sovrapposizione"] == pytest.approx(0.051)
    with pytest.raises(ValueError):
        lt.combine([lt.Position(id="X", valore=0)])


def test_view_uses_watchlist_sector() -> None:
    wl = Watchlist(
        instruments=[
            WatchedInstrument(
                id="AAPL",
                currency="USD",
                sources={"yfinance": "AAPL"},
                sector="Tecnologia",
                country="US",
            )
        ]
    )
    out = an.view(
        wl,
        [{"id": "aapl", "valore": 100}, {"id": "TECH", "valore": 100, "composizione_csv": GENERIC}],
    )
    assert out["settori"][0]["nome"] in {"Tecnologia", "IT"} and out["file"][0]["righe"] == 2
    with pytest.raises(ValueError, match="composizione non letta"):
        an.view(wl, [{"id": "X", "valore": 1, "composizione_csv": "nulla"}])
