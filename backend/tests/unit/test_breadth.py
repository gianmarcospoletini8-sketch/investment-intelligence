"""Salute del mercato (ADR 0075): partecipazione, massimi e minimi, segnali."""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from iip.engines.regime import breadth as br

START = date(2020, 1, 1)
DAYS = [START + timedelta(days=i) for i in range(400)]


def path(up: bool, n: int = 400) -> list[tuple[date, float]]:
    return [(DAYS[i], 100 + (i if up else -i * 0.1)) for i in range(n)]


def test_daily_breadth_and_membership() -> None:
    levels = {f"S{i}": path(i < 30) for i in range(40)}
    # S39 esce dall'indice a meta': negli ultimi giorni non conta
    table = br.daily_breadth(levels, lambda k, d: not (k == "S39" and d > DAYS[300]))
    assert table.index[0] == DAYS[br.YEAR_DAYS - 1]
    last = table.iloc[-1]
    assert last["titoli"] == 39 and last["sopra_200"] == pytest.approx(30 / 39)
    assert last["massimi"] == 30 and last["minimi"] == 9
    # pochi titoli: nessun giorno valido
    assert br.daily_breadth({"A": path(True)}, lambda k, d: True).empty
    assert br.daily_breadth({}, lambda k, d: True).empty


def test_summary_signals() -> None:
    levels = {f"S{i}": path(i < 12) for i in range(40)}
    table = br.daily_breadth(levels, lambda k, d: True)
    spy = path(True)
    rsp = [(d, 100.0) for d, _ in spy]
    out = br.summary(table, spy, rsp)
    assert out["stato"] == "stretta" and out["sopra_200"] == pytest.approx(0.3)
    assert out["divergenza"] is True  # indice al massimo, pochi titoli sopra la media
    assert out["trainato_da_pochi"] is True and out["concentrazione"] > 0.05
    assert out["storico"][-1]["giorno"] == DAYS[-1].isoformat()
    wide = br.summary(br.daily_breadth({f"S{i}": path(True) for i in range(40)}, lambda k, d: True))
    assert wide["stato"] == "ampia" and wide["divergenza"] is False
    assert wide["concentrazione"] is None and wide["trainato_da_pochi"] is False
    empty = br.summary(br.daily_breadth({}, lambda k, d: True))
    assert empty["stato"] == "non_valutabile"
