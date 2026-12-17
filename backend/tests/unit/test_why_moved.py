"""Perche' si e' mosso (ADR 0082): scomposizione in mercato, settore e titolo."""

from __future__ import annotations

from datetime import date, timedelta

import numpy as np
import pytest

from iip.ai import move_ai
from iip.engines.news import why_moved as wm

DAYS = [date(2025, 1, 1) + timedelta(days=i) for i in range(300)]


def levels(rets: np.ndarray) -> dict[date, float]:
    return dict(zip(DAYS, 100 * np.cumprod(np.concatenate([[1.0], 1 + rets])), strict=False))


def test_decompose() -> None:
    rng = np.random.default_rng(3)
    rm = rng.normal(0, 0.01, 299)
    rx = 0.8 * rm + rng.normal(0, 0.008, 299)
    noise = rng.normal(0, 0.004, 299)
    rs = 1.2 * rm + 0.9 * (rx - 0.8 * rm) + noise
    rs[-1] += 0.06  # notizia propria nell'ultimo giorno
    out = wm.decompose(levels(rs), levels(rm), levels(rx))
    assert out["stato"] == "ok"
    assert out["beta_mercato"] == pytest.approx(1.2, abs=0.1)
    assert out["beta_settore"] == pytest.approx(0.9, abs=0.15)
    one = out["periodi"][0]
    assert one["giorni"] == 1 and one["insolito"] and one["causa_principale"] == "titolo"
    assert one["mercato"] + one["settore"] + one["titolo"] == pytest.approx(one["movimento"])
    no_sector = wm.decompose(levels(rs), levels(rm), None)
    assert no_sector["beta_settore"] is None and no_sector["periodi"][2]["settore"] is None
    short = wm.decompose({d: 1.0 for d in DAYS[:50]}, {d: 1.0 for d in DAYS[:50]}, None)
    assert short["stato"] == "non_valutabile"


def test_move_facts_and_numbers() -> None:
    period = {"giorni": 5, "dal": "2026-12-10", "movimento": -0.0423, "mercato": -0.01,
              "settore": None, "titolo": -0.0323, "insolito": True}  # fmt: skip
    facts = move_ai.facts_for("AAA", period, ["Utili sotto le attese"])
    assert facts["movimento"] == "-4,2%" and facts["parte_settore"] is None
    assert move_ai.check_numbers("Il titolo ha perso il 4,2%, di cui 3,2% suo.", facts) == []
    assert move_ai.check_numbers("Perde il 4,5%.", facts) == ["4,5"]
