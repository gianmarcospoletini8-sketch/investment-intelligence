"""Stabilita' della redditivita' (ADR 0068)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from iip.engines.fundamentals import stability as st
from iip.engines.fundamentals.ratios import Ratio


def rows(name: str, values: list[float | None], start: int = 2015) -> list[Ratio]:
    return [
        Ratio(
            name=name,
            fiscal_year_end=date(start + i, 12, 31),
            value=None if v is None else Decimal(str(v)),
            formula="x",
            inputs=(),
        )
        for i, v in enumerate(values)
    ]


def test_stable_roic() -> None:
    s = st.stability(rows("roic", [0.20, 0.21, 0.19, 0.22, 0.20, 0.21]), "roic")
    assert s.verdict == "stabile" and s.years == 6 and s.negative_years == 0
    assert s.median == pytest.approx(0.205) and s.trend is not None and abs(s.trend) < 0.01


def test_unstable_and_negative() -> None:
    s = st.stability(rows("roic", [0.30, -0.05, 0.25, 0.02, 0.18, 0.10]), "roic")
    assert s.verdict == "instabile" and s.negative_years == 1 and "negativi" in s.reason
    assert st.stability(rows("roic", [-0.1, -0.2, -0.1, -0.15, -0.1]), "roic").verdict == (
        "instabile"
    )


def test_variable_and_trend() -> None:
    s = st.stability(rows("operating_margin", [0.10, 0.12, 0.15, 0.18, 0.20]), "operating_margin")
    assert s.verdict == "variabile" and s.trend == pytest.approx(0.026)


def test_few_years_and_last_ten() -> None:
    few = st.stability(rows("roic", [0.1, None, 0.2, 0.1]), "roic")
    assert few.verdict == "pochi_anni" and few.years == 3
    many = st.stability(rows("roic", [0.5] * 3 + [0.2] * 10, start=2010), "roic")
    assert many.years == 10 and many.first == date(2013, 12, 31) and many.verdict == "stabile"


def test_overview_falls_back_to_margin() -> None:
    o = st.overview(rows("operating_margin", [0.2] * 6))
    assert o["giudizio"] == "stabile" and o["guida"] == "operating_margin"
    assert st.overview([])["giudizio"] == "pochi_anni"
