"""Screener sul database: campi as-of, valutazione salvata, tre esiti (ADR 0017)."""

from __future__ import annotations

from datetime import date

import pytest

from iip.analysis.screener import run_screener, snapshot
from iip.analysis.valuation import run_valuation
from iip.core.units import Unit, UnitKind
from iip.core.watchlist import WatchedInstrument, Watchlist
from iip.db.repository import Repository
from iip.engines.screener.spec import ScreenSpec
from tests.integration.conftest import URL  # noqa: F401
from tests.integration.test_valuation_db import (  # noqa: F401
    AS_OF,
    _bars,
    _rate,
    _req,
    _series,
    loaded,
)
from tests.unit.engines_helpers import US, fact

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not URL, reason="IIP_TEST_DATABASE_URL non impostata"),
]

WL = Watchlist(
    instruments=[
        WatchedInstrument(id="EXMPL", currency="USD", sources={"tiingo": "EXMPL"}, subject=US,
                          benchmark="BENCH", sector="Industria"),
        WatchedInstrument(id="BENCH", currency="USD", sources={"tiingo": "BENCH"}),
        WatchedInstrument(id="NOSUB", currency="USD", sources={"tiingo": "NOSUB"}),
    ]
)  # fmt: skip


@pytest.fixture
def screened(loaded: Repository) -> Repository:  # noqa: F811
    shares = fact("dei:EntityCommonStockSharesOutstanding", 100, 2024, instant=True)
    loaded.add_facts(
        [shares.model_copy(update={"unit": Unit(kind=UnitKind.SHARES, label="shares")})]
    )
    fx = Unit(kind=UnitKind.FX_RATE, currency="USD", label="USD per 1 EUR")
    loaded.add_facts(
        [_rate("FX:EUR/USD", "ecb_reference_rate", "1.25", date(2025, 12, 30), "ecb_exr", fx)]
    )
    loaded.add_bars(_bars("NOSUB", _series()[1]), "single_source")
    run_valuation(loaded, _req(), lambda: AS_OF)  # valutazione salvata usata dallo screen
    return loaded


def test_snapshot_fields(screened: Repository) -> None:
    s = snapshot(screened, WL, WL.instruments[0], AS_OF)
    f = s.fields
    assert f["roic"].value is not None and f["margine_operativo"].value == pytest.approx(0.2)
    cap = f["capitalizzazione"].value
    assert cap is not None
    cap_usd = cap * 1.25  # euro -> dollari al cambio BCE
    assert f["pe"].value == pytest.approx(cap_usd / 158.4, rel=1e-3)  # utile 2024 = 144 x 1,1
    assert f["sconto_dcf"].value is not None
    assert f["rsi_14"].value is not None and 0 <= f["rsi_14"].value <= 100
    assert f["volume_medio"].value is None and "volumi" in (f["volume_medio"].reason or "")
    assert s.data_quality["bilancio"].quality == 1.0  # bilancio 2024: 12 mesi prima
    assert s.data_quality["prezzi"].quality < 1  # una sola fonte
    assert f["rsi_14"].quality == s.data_quality["prezzi"].quality
    late = snapshot(screened, WL, WL.instruments[0], AS_OF.replace(year=2026, month=6, day=30))
    assert late.data_quality["bilancio"].quality == pytest.approx(0.8)
    nosub = snapshot(screened, WL, WL.instruments[2], AS_OF)
    assert nosub.fields["roic"].value is None and "subject" in (nosub.fields["roic"].reason or "")


def test_screen_three_states(screened: Repository) -> None:
    spec = ScreenSpec.model_validate(
        {
            "nome": "integrazione",
            "universo": ["EXMPL", "NOSUB"],
            "filtri": [
                {"campo": "roic", "op": ">", "valore": 1, "unita": "%"},
                {"campo": "rsi_14", "op": "tra", "valore": [0, 100]},
            ],
            "pesi": {"qualita": 1},
        }
    )
    out = run_screener(screened, WL, spec, AS_OF, lambda: AS_OF)
    assert [r["id"] for r in out["passed"]] == ["EXMPL"]
    assert [r["id"] for r in out["not_evaluable"]] == ["NOSUB"]
    assert out["calc_run_id"] and "EXMPL" in out["dettaglio"]
    tight = spec.model_copy(update={"filtri": [spec.filtri[0].model_copy(update={"valore": 99.0})]})
    out2 = run_screener(screened, WL, tight, AS_OF, lambda: AS_OF)
    assert out2["failed"][0]["id"] == "EXMPL" and "roic > 99 %" in out2["failed"][0]["failed"][0]
    with pytest.raises(ValueError, match="watchlist"):
        run_screener(
            screened, WL, spec.model_copy(update={"universo": ["ZZZ"]}), AS_OF, lambda: AS_OF
        )
