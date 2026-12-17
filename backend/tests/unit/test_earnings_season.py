"""Stagione delle trimestrali (ADR 0078): frames SEC, trimestri, confronto con l'anno prima."""

from __future__ import annotations

from datetime import date

import pytest

from iip.dal.adapters import sec_frames as sf
from iip.dal.contracts import ProviderError
from iip.engines.fundamentals import earnings_season as es


def test_parse_frame() -> None:
    payload = {
        "ccp": "CY2026Q3",
        "data": [
            {"accn": "0000320193-26-000001", "cik": 320193, "entityName": "Apple",
             "loc": "US-CA", "start": "2026-06-28", "end": "2026-09-27", "val": 25000000000},
            {"cik": "bad", "end": "2026-09-30", "val": 1},
            {"cik": 1, "end": "2026-09-30"},
        ],
    }  # fmt: skip
    out = sf.parse_frame(payload)
    assert list(out) == ["CIK0000320193"]
    assert out["CIK0000320193"].value == 25e9 and out["CIK0000320193"].end == date(2026, 9, 27)
    with pytest.raises(ProviderError):
        sf.parse_frame({})
    assert sf.period_code(2026, 3) == "CY2026Q3"


def test_frame_404_is_empty() -> None:
    class Resp:
        status_code = 404

    class Client:
        def get(self, url: str, not_found_ok: bool = False) -> Resp:
            assert "frames/us-gaap/NetIncomeLoss/USD/CY2027Q1.json" in url and not_found_ok
            return Resp()

    ad = sf.SecFramesAdapter("t t@example.com", client=Client())  # type: ignore[arg-type]
    assert ad.frame("NetIncomeLoss", "USD", 2027, 1) == {}


def test_recent_quarters() -> None:
    assert es.recent_quarters(date(2026, 12, 17), 3) == [(2026, 1), (2026, 2), (2026, 3)]
    assert es.recent_quarters(date(2027, 1, 5), 1) == [(2026, 4)]
    assert es.quarter_end(2026, 3) == date(2026, 9, 30)
    assert es.quarter_end(2026, 4) == date(2026, 12, 31)


def test_quarter_stats() -> None:
    uni = {"CIK1": "AAA", "CIK2": "BBB", "CIK3": "CCC", "CIK4": "DDD"}
    cur = {
        "utile": {"CIK1": 120.0, "CIK2": 80.0, "CIK3": 50.0, "CIK9": 1.0},
        "eps": {"CIK1": 1.2},
        "ricavi": {"CIK1": 1100.0, "CIK2": 900.0},
    }
    prev = {
        "utile": {"CIK1": 100.0, "CIK2": 100.0},
        "eps": {"CIK1": 1.3},  # l'EPS conta prima dell'utile (riacquisti, emissioni)
        "ricavi": {"CIK1": 1000.0, "CIK2": 1000.0},
    }
    out = es.quarter_stats(cur, prev, uni, 2026, 3, date(2026, 10, 20))
    assert out["trimestre"] == "2026Q3" and out["in_corso"] is True
    assert out["universo"] == 4 and out["riportati"] == 3 and out["confrontabili"] == 2
    assert out["quota_utile_in_crescita"] == 0  # AAA: EPS in calo; BBB: utile in calo
    assert out["quota_ricavi_in_crescita"] == 0.5
    assert out["crescita_utili_aggregata"] == pytest.approx(200 / 200 - 1)
    assert out["crescita_ricavi_aggregata"] == pytest.approx(0)
    ccc = next(r for r in out["titoli"] if r["id"] == "CCC")
    assert ccc["utile_sopra_anno_prima"] is None and ccc["crescita_utile"] is None
    late = es.quarter_stats({}, {}, uni, 2026, 2, date(2026, 12, 1))
    assert late["in_corso"] is False and late["quota_utile_in_crescita"] is None
