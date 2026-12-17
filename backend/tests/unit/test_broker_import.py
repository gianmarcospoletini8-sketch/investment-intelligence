# ruff: noqa: E501  (righe CSV di esempio come nel file reale)
from datetime import date

import pytest

from iip.engines.broker_import import detect, match, parse, parse_day, parse_number, positions

GENERIC = """data;tipo;isin;ticker;quantita;prezzo;valuta;commissioni
2024-01-10;acquisto;;AAPL;10;180,00;USD;1
2024-03-05;acquisto;;AAPL;10;200,00;USD;1
2024-06-01;vendita;;AAPL;5;220,00;USD;1
05/02/2024;acquisto;IT0003132476;;100;13,50;EUR;2,5
2024-07-01;boh;;MSFT;1;400;USD;0
"""

DEGIRO = """Data,Ora,Prodotto,ISIN,Borsa di riferimento,Sede di esecuzione,Quantità,Quotazione,,Valore locale,,Valore,,Tasso di cambio,Costi di transazione e/o costi di terze parti,,Totale,,ID Ordine
15-03-2024,09:05,ENI SPA,IT0003132476,MIL,MTA,200,"13,9000",EUR,"-2780,00",EUR,"-2780,00",EUR,,"-2,00",EUR,"-2782,00",EUR,abc
20-05-2024,10:00,ENI SPA,IT0003132476,MIL,MTA,-50,"15,0000",EUR,"750,00",EUR,"750,00",EUR,,"-2,00",EUR,"748,00",EUR,def
"""


def test_numbers_and_dates() -> None:
    assert parse_number("1.234,56") == 1234.56
    assert parse_number("1,234.56") == 1234.56
    assert parse_number("-3") == -3
    assert parse_day("05/02/2024") == date(2024, 2, 5)
    assert parse_day("15-03-2024") == date(2024, 3, 15)
    with pytest.raises(ValueError):
        parse_number("")


def test_generic_average_cost() -> None:
    fmt, trades, skipped = parse(GENERIC)
    assert fmt == "generico" and len(trades) == 4
    assert skipped and "tipo" in skipped[0]["motivo"]
    pos = {p["chiave"]: p for p in positions(trades)}
    aapl = pos["AAPL"]
    # costo medio: (1800 + 1 + 2000 + 1) / 20 = 190.1; venduti 5 -> 15 a 190.1
    assert aapl["quantita"] == 15 and aapl["costo_medio"] == pytest.approx(190.1)
    assert aapl["realizzato"] == pytest.approx(5 * (220 - 190.1) - 1)
    assert pos["IT0003132476"]["costo_medio"] == pytest.approx(13.525)


def test_degiro() -> None:
    fmt, trades, skipped = parse(DEGIRO)
    assert fmt == "degiro" and not skipped
    assert trades[0].currency == "EUR" and trades[0].fees == 2.0 and trades[1].quantity == -50
    eni = positions(trades)[0]
    assert eni["quantita"] == 150 and eni["costo_medio"] == pytest.approx((2780 + 2) / 200)


def test_oversell_warns_and_closed() -> None:
    text = "data,tipo,ticker,quantita,prezzo\n2024-01-01,buy,X,1,10\n2024-02-01,sell,X,2,12\n"
    pos = positions(parse(text)[1])[0]
    assert not pos["aperta"] and pos["avvisi"] and pos["costo_medio"] is None


def test_detect_and_unknown() -> None:
    assert detect(["Date", "Product", "ISIN"]) == "degiro"
    assert detect(["foo", "bar"]) is None
    with pytest.raises(ValueError, match="formato"):
        parse("foo,bar\n1,2\n")


def test_match() -> None:
    known = [
        {"id": "ENI", "isin": "IT0003132476", "simboli": ["ENI.MI"]},
        {"id": "AAPL", "isin": None, "simboli": ["AAPL"]},
    ]
    assert match({"isin": "IT0003132476", "ticker": None}, known) == "ENI"
    assert match({"isin": None, "ticker": "ENI.MI"}, known) == "ENI"
    assert match({"isin": None, "ticker": "AAPL"}, known) == "AAPL"
    assert match({"isin": "US0000000000", "ticker": None}, known) is None
