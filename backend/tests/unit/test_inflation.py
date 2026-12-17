"""Inflazione personale (ADR 0079): lettura HICP della BCE e paniere personale."""

from __future__ import annotations

from datetime import UTC, date, datetime

import pytest

from iip.dal.adapters import ecb_hicp as eh
from iip.dal.contracts import ProviderError
from iip.engines.goals import inflation as inf

NOW = datetime(2026, 12, 17, tzinfo=UTC)
CSV = """KEY,FREQ,REF_AREA,ADJUSTMENT,ICP_ITEM,STS_INSTITUTION,ICP_SUFFIX,TIME_PERIOD,OBS_VALUE
HICP.M.IT.N.000000.4D0.INX,M,IT,N,000000,4D0,INX,2026-10,101.5
HICP.M.IT.N.010000.4D0.INX,M,IT,N,010000,4D0,INX,2026-10,102.0
HICP.M.IT.N.070000.4D0.INX,M,IT,N,,4D0,INX,2026-12,99.0
HICP.M.IT.N.070000.4D0.INX,M,IT,N,070000,4D0,INX,2026-11,
HICP.M.IT.N.070000.4D0.INX,M,IT,N,070000,4D0,INX,bad,1
"""


def test_parse_csv() -> None:
    res = eh.parse_csv(CSV, "IT", lambda: NOW)
    got = {(f.metric, f.period.end): float(f.value) for f in res.facts}
    assert got == {
        ("000000", date(2026, 10, 31)): 101.5,
        ("010000", date(2026, 10, 31)): 102.0,
        ("070000", date(2026, 12, 31)): 99.0,  # voce letta dalla chiave
    }
    f = res.facts[0]
    assert f.subject == "HICP:IT" and f.provenance.known_at_is_estimated
    assert f.provenance.known_at.date() == date(2026, 11, 20)
    assert eh.known_at(2026, 12).date() == date(2027, 1, 20)
    assert res.missing == 1 and len(res.quarantined) == 1
    # dicembre scaricato prima del 20 gennaio: noto dal download
    dec = next(f for f in res.facts if f.metric == "070000")
    assert dec.provenance.known_at == NOW
    assert eh.parse_csv("", "IT").facts == []
    with pytest.raises(ProviderError):
        eh.parse_csv("A,B\n1,2\n", "IT")


def months(n: int, start: float, monthly: float) -> list[tuple[date, float]]:
    out = []
    v = start
    for k in range(n):
        y, m = 2020 + k // 12, k % 12 + 1
        out.append((date(y, m, 28), v))
        v *= 1 + monthly
    return out


def test_personal() -> None:
    names = {"010000": "Alimentari", "070000": "Trasporti", "060000": "Salute"}
    total = months(72, 100, 0.002)
    divs = {"010000": months(72, 100, 0.004), "070000": months(72, 100, 0.0), "060000": []}
    only = inf.personal(total, divs, {}, names)
    assert only["stato"] == "solo_ufficiale" and only["mese"] == "2025-12"
    assert only["ufficiale_12m"] == pytest.approx(1.002**12 - 1)
    out = inf.personal(total, divs, {"010000": 3, "070000": 1, "060000": 1}, names)
    assert out["stato"] == "ok"
    food = 1.004**12 - 1
    assert out["personale_12m"] == pytest.approx(0.75 * food)
    assert out["differenza_12m"] == pytest.approx(0.75 * food - (1.002**12 - 1))
    assert out["pesi_senza_dati"] == ["060000"]
    assert out["dal"] == "2021-01" and len(out["serie"]) == 60
    assert out["capitoli"][0]["peso"] == pytest.approx(0.75)  # la salute non ha dati
    assert inf.personal([], {}, {}, names)["stato"] == "non_valutabile"
