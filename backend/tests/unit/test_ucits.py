"""Equivalenti europei degli ETF americani (ADR 0045)."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pytest

from iip.analysis.ucits import load_pairs
from iip.core.watchlist import load_watchlist
from iip.engines.etf.equivalents import compare

CONFIG = Path(__file__).resolve().parents[3] / "config"


def _months(n: int, start: int = 2020) -> list[date]:
    return [date(start + k // 12, k % 12 + 1, 28) for k in range(n)]


def test_compare_costs_show_as_negative_difference() -> None:
    ds = _months(36)
    us = {d: 0.01 + (0.02 if k % 2 else -0.02) for k, d in enumerate(ds)}
    eu = {d: r - 0.0005 for d, r in us.items()}  # circa -0,6% l'anno di costi
    out = compare(us, eu)
    assert out is not None
    assert out["mesi"] == 36 and out["dal"] == "2020-01" and out["al"] == "2022-12"
    assert out["differenza_annua"] == pytest.approx(-0.0063, abs=0.0005)
    assert out["scarto_di_inseguimento"] == pytest.approx(0, abs=1e-12)
    assert out["correlazione"] == pytest.approx(1.0)
    assert [y["anno"] for y in out["per_anno"]] == [2020, 2021, 2022]
    assert all(y["differenza"] < 0 for y in out["per_anno"])


def test_compare_uses_common_months_only() -> None:
    us = dict.fromkeys(_months(24), 0.01)
    eu = dict.fromkeys(_months(10, 2021), 0.01)
    assert compare(us, eu) is None  # 10 mesi in comune
    eu = dict.fromkeys(_months(24, 2021), 0.0)
    out = compare(us, eu)
    assert out is not None and out["mesi"] == 12 and out["dal"] == "2021-01"


def test_config_pairs_are_in_watchlist() -> None:
    cfg = load_pairs(CONFIG)
    wl = load_watchlist(CONFIG / "watchlist.json")
    assert len(cfg["coppie"]) >= 6
    for p in cfg["coppie"]:
        assert wl.instrument(p["usa"]) is not None, p["usa"]
        eu = wl.instrument(p["ucits"])
        assert eu is not None and eu.riferimento and eu.isin == p["isin"]
        assert eu.fiscale == p["fiscale"]
        assert len(p["isin"]) == 12 and 0 < p["ter"] < 0.01
    raw = json.loads((CONFIG / "ucits.json").read_text(encoding="utf-8"))
    assert raw["verificato"]
