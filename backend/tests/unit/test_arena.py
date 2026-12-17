"""Arena: confronto alla pari con indici e professionisti (ADR 0090)."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from iip.analysis import arena as aa
from iip.core.watchlist import load_watchlist
from iip.engines.arena.compare import (
    CAPITAL,
    STAMP_DUTY,
    TAX_RATE,
    Contender,
    blend,
    compare,
    mix_net,
    month_end_levels,
)

CONFIG = Path(__file__).resolve().parents[3] / "config"


def months(n: int, start: tuple[int, int] = (2014, 1)) -> list[date]:
    out = []
    y, m = start
    for _ in range(n):
        out.append(date(y, m, 28))
        m += 1
        if m > 12:
            y, m = y + 1, 1
    return out


def growth(n: int, annual: float, start: tuple[int, int] = (2014, 1)) -> list[tuple[date, float]]:
    return [(d, 100 * (1 + annual) ** (i / 12)) for i, d in enumerate(months(n, start))]


def test_same_rules_for_everyone() -> None:
    n = 121  # 10 anni
    res = compare(
        [
            Contender(key="REF", nome="Indice", gruppo="indice", levels=growth(n, 0.08)),
            Contender(key="FUND", nome="Fondo", gruppo="professionista", levels=growth(n, 0.06)),
            Contender(key="MODE", nome="Modo", gruppo="modalita", levels=growth(n, 0.10)),
            Contender(
                key="SHORT",
                nome="Corto",
                gruppo="professionista",
                levels=growth(61, 0.2, (2019, 1)),
            ),
            Contender(key="TINY", nome="Pochi", gruppo="professionista", levels=growth(10, 0.1)),
        ],
        "REF",
    )
    assert res.anni == 10.0 and [r.key for r in res.righe] == ["MODE", "REF", "FUND"]
    assert set(res.esclusi) == {"SHORT", "TINY"}
    ref = next(r for r in res.righe if r.key == "REF")
    gross = CAPITAL * 1.08**10 * (1 - STAMP_DUTY) ** 10
    assert ref.finale_eur == pytest.approx(gross - (gross - CAPITAL) * TAX_RATE, rel=1e-9)
    mode = res.righe[0]
    assert mode.vs_riferimento > 0 and mode.batte_riferimento_in_entrambe is True  # type: ignore[operator]
    assert res.righe[2].batte_riferimento_in_entrambe is False and ref.vs_riferimento is None
    # ultimi 5 anni: ora anche SHORT copre il periodo
    res5 = compare(
        [
            Contender(key="REF", nome="Indice", gruppo="indice", levels=growth(n, 0.08)),
            Contender(
                key="SHORT",
                nome="Corto",
                gruppo="professionista",
                levels=growth(61, 0.2, (2019, 1)),
            ),
        ],
        "REF",
        years=4,
    )
    assert "SHORT" not in res5.esclusi and res5.righe[0].key == "SHORT"
    empty = compare([], "REF")
    assert empty.righe == [] and "REF" in empty.esclusi


def test_net_curves_are_not_taxed_twice_and_drawdown() -> None:
    lv = growth(61, 0.0)
    lv[30] = (lv[30][0], 70.0)
    res = compare(
        [
            Contender(key="REF", nome="Indice", gruppo="indice", levels=growth(61, 0.05)),
            Contender(key="NET", nome="Netto", gruppo="strategia", levels=lv, net=True),
        ],
        "REF",
    )
    net = next(r for r in res.righe if r.key == "NET")
    assert net.finale_eur == pytest.approx(CAPITAL)
    assert net.calo_massimo == pytest.approx(-0.3)


def test_blend_and_mix() -> None:
    a = [(date(2020, 1, 31), 100.0), (date(2020, 2, 28), 110.0), (date(2020, 3, 31), 99.0)]
    b = [(date(2020, 1, 31), 50.0), (date(2020, 2, 28), 50.0), (date(2020, 3, 31), 55.0)]
    lv = blend([(a, 0.5), (b, 0.5)])
    assert [round(v, 4) for _, v in lv] == [
        100.0,
        105.0,
        round(105 * (1 + 0.5 * -0.1 + 0.5 * 0.1), 4),
    ]
    mx = mix_net([(a, 0.75), (b, 0.25)])
    assert mx[0][1] == pytest.approx(1.0) and mx[1][1] == pytest.approx(0.75 * 1.1 + 0.25)
    daily = [(date(2020, 1, 2), 1.0), (date(2020, 1, 30), 2.0), (date(2020, 2, 3), 3.0)]
    assert month_end_levels(daily) == [(date(2020, 1, 30), 2.0), (date(2020, 2, 3), 3.0)]
    assert blend([]) == [] and mix_net([]) == []


def test_config_funds_are_in_watchlist() -> None:
    cfg = aa.load_config(CONFIG)
    wl = load_watchlist(CONFIG / "watchlist.json")
    assert len(cfg["professionisti"]) >= 6
    for f in cfg["professionisti"]:
        item = wl.instrument(f["id"])
        assert item is not None and "yfinance" in item.sources
    for r in cfg["spiva"]["righe"]:
        assert 0.5 < r["peggio_dell_indice"] < 1 and r["fonte"].startswith("https://")


class FakeRepo:
    def __init__(self, runs: list[Any]) -> None:
        self.runs = runs

    def calc_runs(self, limit: int = 50, model_name: str | None = None) -> list[Any]:
        return self.runs


def test_arena_from_database(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    (tmp_path / "arena.json").write_text(
        json.dumps(
            {
                "professionisti": [
                    {"id": "FCNTX", "nome": "Contrafund", "tipo": "fondo"},
                    {"id": "NOPE", "nome": "Senza dati"},
                ],
                "spiva": None,
            }
        )
    )
    n = 121
    data = {
        "VWRL": growth(n, 0.08),
        "SPY": growth(n, 0.11),
        "IEF": growth(n, 0.02),
        "GLD": growth(n, 0.05),
        "FCNTX": growth(n, 0.07),
    }

    def fake_levels(repo: Any, wl: Any, iid: str, as_of: Any) -> Any:
        if iid not in data:
            raise LookupError(f"strumento non nella watchlist: {iid}")
        return data[iid], []

    monkeypatch.setattr(aa, "eur_levels", fake_levels)
    pts = [{"as_of": d.isoformat(), "value": v * 100} for d, v in growth(n, 0.12)]
    halves = {"strategia_multifattore": [0.2, 0.2], "indice_SPY": [0.1, 0.1]}

    def run(i: int, years: int) -> Any:
        res = [
            {"key": k, "half_returns": h, "points": pts if k != "indice_SPY" else []}
            for k, h in halves.items()
        ]
        out = {
            "anni": years,
            "imposte": True,
            "simulazione": {
                "risultati": res,
                "prove": {"per_combinazione": {"strategia_multifattore": {"probabilita": 0.99}}},
                "strategie": {
                    "ultimi_pesi": {"multifattore": {"data": "2026-11-30", "pesi": {"A": 1}}}
                },
            },
        }
        return SimpleNamespace(id=i, output=out, params={"universo_storico": True})

    repo = FakeRepo([run(2, 16), run(1, 10)])
    out = aa.arena(repo, None, tmp_path, datetime(2026, 12, 17, tzinfo=UTC))  # type: ignore[arg-type]
    keys = [r["key"] for r in out["righe"]]
    assert keys[0] == "strategia_multifattore"
    assert {"VWRL", "SPY", "modo_pilota", "modo_prudente", "modo_nucleo", "FCNTX"} <= set(keys)
    assert out["senza_dati"] == {"NOPE": "strumento non nella watchlist: NOPE"}
    assert out["professionisti_battuti"]["strategia_multifattore"] == {"battuti": 1, "su": 1}
    assert out["professionisti_battuti"]["modo_prudente"] == {"battuti": 0, "su": 1}
    assert out["nucleo"] is None
    by = {r["key"]: r for r in out["righe"]}
    assert by["modo_pilota"]["finale_eur"] == pytest.approx(by["VWRL"]["finale_eur"])
    # senza tarature: niente strategie e niente nucleo
    out2 = aa.arena(FakeRepo([]), None, tmp_path, datetime(2026, 12, 17, tzinfo=UTC))  # type: ignore[arg-type]
    assert out2["nucleo"] and not any(r["gruppo"] == "strategia" for r in out2["righe"])
