"""Statistiche, regressioni a fattori e punteggi letti dal database (ADR 0015)."""

from __future__ import annotations

from calendar import monthrange
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import numpy as np
import pytest

from iip.analysis.quant import factor_scores, monthly_returns, quant_report
from iip.analysis.series import load_series
from iip.core.periods import Period, PeriodType
from iip.core.provenance import Nature, Provenance
from iip.core.units import Unit, UnitKind
from iip.core.watchlist import WatchedInstrument, Watchlist
from iip.dal.adapters import fred, french
from iip.dal.models import Fact, PriceAdjustment, PriceBar
from iip.db.repository import Repository
from tests.integration.conftest import URL  # noqa: F401

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not URL, reason="IIP_TEST_DATABASE_URL non impostata"),
]

AS_OF = datetime(2026, 11, 30, 23, tzinfo=UTC)
DAYS = [d for d in (date(2023, 11, 1) + timedelta(days=i) for i in range(1126)) if d.weekday() < 5]
DAYS = [d for d in DAYS if d <= AS_OF.date()]
PCT = Unit(kind=UnitKind.PERCENT, label="Percent")


def _t(d: date) -> datetime:
    return datetime(d.year, d.month, d.day, 22, tzinfo=UTC)


def _months() -> list[tuple[date, date]]:
    out, y, m = [], 2023, 11
    while (y, m) < (2026, 11):
        out.append((date(y, m, 1), date(y, m, monthrange(y, m)[1])))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


@pytest.fixture
def loaded(repo: Repository) -> Repository:
    repo.upsert_source(fred.INFO)
    repo.upsert_source(french.INFO)
    rng = np.random.default_rng(5)
    months = _months()
    mkt = {end: rng.normal(0.008, 0.04) for _, end in months}
    # Rendimento giornaliero = beta 1,3 x quota giornaliera del mercato del mese + rumore.
    closes, level = [], 50.0
    for d in DAYS:
        end = date(d.year, d.month, monthrange(d.year, d.month)[1])
        n = sum(1 for x in DAYS if x.year == d.year and x.month == d.month)
        level *= (1 + 0.0001 + 1.3 * mkt.get(end, 0.0)) ** (1 / n) * (1 + rng.normal(0, 0.002))
        closes.append((d, level))
    repo.add_bars(
        [
            PriceBar(
                instrument="EXMPL", trade_date=d, open=None, high=None, low=None,
                close=Decimal(str(round(c, 4))), volume=None, currency="USD",
                adjustment=PriceAdjustment.RAW,
                provenance=Provenance(source_id="tiingo", nature=Nature.OBSERVED,
                                      known_at=_t(d), retrieved_at=_t(d)),
            )
            for d, c in closes
        ],
        "single_source",
    )  # fmt: skip
    facts = [
        Fact(
            subject="FRED:DTB3", metric="DTB3", value=Decimal("4.00"), unit=PCT,
            period=Period(type=PeriodType.DAY, start=d, end=d),
            provenance=Provenance(source_id="fred", source_ref="DTB3", nature=Nature.OFFICIAL,
                                  known_at=_t(d), retrieved_at=_t(d)),
        )
        for d in DAYS
    ]  # fmt: skip
    for start, end in months:
        known = datetime.combine(end + timedelta(days=60), datetime.min.time(), tzinfo=UTC)
        vals = {"Mkt-RF": mkt[end] - 0.003, "RF": 0.003, "SMB": rng.normal(0, 0.02),
                "HML": rng.normal(0, 0.02), "RMW": rng.normal(0, 0.01),
                "CMA": rng.normal(0, 0.01), "Mom": rng.normal(0, 0.03)}  # fmt: skip
        for name, v in vals.items():
            facts.append(
                Fact(
                    subject="FF:US", metric=name, value=Decimal(str(round(v * 100, 4))), unit=PCT,
                    period=Period(type=PeriodType.MONTH, start=start, end=end),
                    provenance=Provenance(source_id="french", source_ref="test",
                                          nature=Nature.OBSERVED, known_at=known,
                                          known_at_is_estimated=True, retrieved_at=known),
                )
            )  # fmt: skip
    repo.add_facts(facts)
    return repo


WL = Watchlist(
    instruments=[WatchedInstrument(id="EXMPL", currency="USD", sources={"tiingo": "EXMPL"})]
)


def test_quant_report(loaded: Repository) -> None:
    rep = quant_report(loaded, WL, "EXMPL", AS_OF, years=3)
    st = rep["statistiche"]
    assert "DTB3" in st["risk_free_used"]
    assert st["sharpe"]["low"] < st["sharpe"]["value"] < st["sharpe"]["high"]
    f = rep["fattori"]
    assert f["regione"] == "US"
    capm = f["regressioni"]["capm"]
    # i fattori sono noti 60 giorni dopo il mese: a fine novembre fino a settembre
    assert f["ultimo_mese"] == "2026-09-30"
    assert capm["betas"][0]["value"] == pytest.approx(1.3, abs=0.15)
    assert "motivo" in f["regressioni"]["ff5_mom"] or f["regressioni"]["ff5_mom"]["months"] >= 24


def test_monthly_returns_skip_incomplete_month(loaded: Repository) -> None:
    s, _ = load_series(loaded, "EXMPL", ["tiingo"], datetime(2026, 11, 18, tzinfo=UTC), 3)
    m = monthly_returns(s, datetime(2026, 11, 18, tzinfo=UTC))
    assert m[-1][0] == date(2026, 10, 31) and m[0][0] == date(2023, 12, 31)


def test_factor_scores(loaded: Repository) -> None:
    rep = factor_scores(loaded, WL, AS_OF)
    row = rep["titoli"][0]
    assert row["id"] == "EXMPL" and row["grezzi"]["momentum"] is not None
    assert row["compared_with"].startswith("intero universo")
    assert any("subject" in n for n in row["note"])
