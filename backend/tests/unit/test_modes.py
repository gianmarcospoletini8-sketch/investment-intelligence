"""Modalita' guidate: domande, promozione delle strategie, piano del mese (ADR 0055)."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from iip.analysis import modes as ma
from iip.core.watchlist import load_watchlist
from iip.engines.modes.monthly import Holding, Target, monthly_plan
from iip.engines.modes.profile import Mode, Profile, Time, sleeves, suggest
from iip.engines.modes.promotion import evaluate, summarize

CONFIG = Path(__file__).resolve().parents[3] / "config"


def profile(**kw: Any) -> Profile:
    base: dict[str, Any] = {"anni": 20, "calo_massimo": 0.5, "tempo": Time.POCO}
    return Profile(**(base | kw))


# --- domande ----------------------------------------------------------------------------


def test_default_is_core_satellite() -> None:
    s = suggest(profile(), factors_promoted=False)
    assert s.consigliata == Mode.NUCLEO
    assert Mode.NUCLEO not in s.alternative and len(s.alternative) == 4


@pytest.mark.parametrize(
    ("kw", "promoted", "mode"),
    [
        ({"anni": 3}, False, Mode.PRUDENTE),
        ({"calo_massimo": 0.2}, False, Mode.PRUDENTE),
        ({"tempo": Time.MINIMO}, False, Mode.PILOTA),
        ({"aziende": True, "tempo": Time.MEDIO}, False, Mode.CACCIATORE),
        ({"aziende": True, "tempo": Time.POCO}, False, Mode.NUCLEO),
        ({"tempo": Time.MOLTO}, True, Mode.FATTORI),
        ({"tempo": Time.MOLTO}, False, Mode.NUCLEO),
        ({"tempo": Time.MOLTO, "anni": 8}, True, Mode.NUCLEO),
    ],
)
def test_rules(kw: dict[str, Any], promoted: bool, mode: Mode) -> None:
    assert suggest(profile(**kw), promoted).consigliata == mode


def test_prudent_equity_follows_drop_and_warnings() -> None:
    assert sleeves(Mode.PRUDENTE, profile(calo_massimo=0.1)) == {
        "mondo": 0.25,
        "obbligazioni": 0.65,
        "oro": 0.10,
    }
    assert sleeves(Mode.PRUDENTE, profile(calo_massimo=0.2))["mondo"] == 0.45
    assert sleeves(Mode.PRUDENTE, profile(calo_massimo=0.35))["mondo"] == 0.60
    assert suggest(profile(calo_massimo=0.1), False).avvisi  # conto deposito
    assert suggest(profile(calo_massimo=0.35), False).avvisi  # le azioni perdono la meta'
    assert not suggest(profile(), False).avvisi
    for m in Mode:
        assert sum(sleeves(m, profile()).values()) == pytest.approx(1.0)


# --- promozione -------------------------------------------------------------------------


def run_output(
    years: int, strat_halves: dict[str, list[float]], prob: float = 0.97
) -> dict[str, Any]:
    res = [
        {
            "key": "indice_SPY",
            "half_returns": [0.10, 0.12],
            "annual_return": 0.11,
            "max_drawdown": -0.3,
        }
    ]
    res += [
        {
            "key": f"strategia_{k}",
            "half_returns": h,
            "annual_return": sum(h) / 2,
            "max_drawdown": -0.35,
        }
        for k, h in strat_halves.items()
    ]
    return {
        "creata": "2026-12-15T10:00:00",
        "anni": years,
        "imposte": True,
        "simulazione": {
            "risultati": res,
            "prove": {
                "per_combinazione": {f"strategia_{k}": {"probabilita": prob} for k in strat_halves}
            },
            "strategie": {
                "ultimi_pesi": {
                    "multifattore": {"data": "2026-11-30", "pesi": {"AAPL": 0.5, "MSFT": 0.5}},
                    "rotazione_etf": {"data": "2026-11-30", "pesi": {"QQQ": 0.5, "IEF": 0.5}},
                }
            },
        },
    }


def runs(prob: float = 0.97) -> list[Any]:
    halves = {"multifattore": [0.13, 0.14], "momentum": [0.15, 0.11], "rotazione_etf": [0.11, 0.13]}
    params = {"universo_storico": True}
    return [
        summarize(1, run_output(10, halves, prob), params),
        summarize(2, run_output(16, halves, prob), params),
        summarize(3, run_output(16, {"multifattore": [0.2, 0.2]}), {"universo_storico": False}),
    ]


def test_promotion_needs_both_runs_both_halves_and_merit() -> None:
    p = evaluate(runs())
    by = {v.strategia: v for v in p.verdetti}
    assert by["multifattore"].promossa and by["rotazione_etf"].promossa
    assert not by["momentum"].promossa  # seconda meta' sotto l'S&P 500
    assert not by["qualita_momentum"].promossa  # mai provata
    assert p.scelta == "multifattore"  # margine minimo +2 punti contro +1
    assert p.taratura_breve == 1 and p.taratura_lunga == 2  # la 3 non e' storica
    assert p.pesi == {"data": "2026-11-30", "pesi": {"AAPL": 0.5, "MSFT": 0.5}}
    assert evaluate(runs(prob=0.80)).scelta is None  # fortuna, non merito
    none = evaluate(runs()[:1])
    assert none.scelta is None and len(none.avvisi) == 1
    assert any(c.superata is None for c in none.verdetti[0].controlli)


# --- piano del mese ---------------------------------------------------------------------


T = [
    Target(id="VWCE", nome="Mondo", quota=0.75, gruppo="mondo"),
    Target(id="AAPL", nome="AAPL", quota=0.125, gruppo="satellite"),
    Target(id="MSFT", nome="MSFT", quota=0.125, gruppo="satellite"),
]


def test_contribution_goes_to_underweight_first() -> None:
    p = monthly_plan(T, {"VWCE": Holding(valore_eur=9000)}, 1000)
    assert [o.azione for o in p.ordini] == ["vendi", "compra", "compra"]  # un ordine a testa
    sell = p.ordini[0]
    assert sell.id == "VWCE" and sell.importo_eur == pytest.approx(1500)
    buys = {o.id: o.importo_eur for o in p.ordini[1:]}
    assert buys == pytest.approx({"AAPL": 1250, "MSFT": 1250})  # 500 dal versamento + 750
    assert "ricavato" in p.ordini[1].motivo and "versamento" in p.ordini[1].motivo
    assert sell.imposta_stimata_eur is None and any("versato" in a for a in p.avvisi)
    assert any("circa 2 mesi" in a for a in p.avvisi)  # 1.500 mancanti / 1.000 al mese
    assert p.totale_dopo_eur == pytest.approx(10000)
    assert {w.id: round(w.dopo, 4) for w in p.pesi} == {"VWCE": 0.75, "AAPL": 0.125, "MSFT": 0.125}


def test_no_sales_when_within_band_and_tax_estimate() -> None:
    h = {
        "VWCE": Holding(valore_eur=7600),
        "AAPL": Holding(valore_eur=1200),
        "MSFT": Holding(valore_eur=1200),
        "ENI": Holding(valore_eur=500),
    }
    p = monthly_plan(T, h, 300)
    assert not p.ribilanciamento_con_vendite
    assert all(o.azione == "compra" for o in p.ordini)
    assert p.fuori_modalita == {"ENI": 500}
    assert p.totale_attuale_eur == 10000
    h2 = {"VWCE": Holding(valore_eur=10000, versato_eur=8000)}
    p2 = monthly_plan(T, h2, 0)
    sell = next(o for o in p2.ordini if o.azione == "vendi")
    assert sell.imposta_stimata_eur == pytest.approx(2500 * 0.2 * 0.26)
    assert not monthly_plan(T, h2, 0, allow_sales=False).ribilanciamento_con_vendite


def test_small_orders_are_merged() -> None:
    p = monthly_plan(T, {}, 200, commission_eur=2.0)  # minimo 400 EUR per ordine
    assert [(o.id, o.importo_eur) for o in p.ordini] == [("VWCE", 200)]
    assert "rimandati" in p.avvisi[0]
    with pytest.raises(ValueError):
        monthly_plan([], {}, 100)


# --- dagli strati agli strumenti --------------------------------------------------------


def cfg() -> dict[str, Any]:
    return ma.load_config(CONFIG)


def saved(mode: Mode, **kw: Any) -> ma.Saved:
    return ma.Saved(profilo=profile(mensile_eur=500), modalita=mode, **kw)


def test_config_products_exist_in_watchlist() -> None:
    c = cfg()
    wl = load_watchlist(CONFIG / "watchlist.json")
    assert set(c["modalita"]) == {m.value for m in Mode}
    for p in c["prodotti"].values():
        assert p["isin"] and len(p["isin"]) == 12 and p["fonte"].startswith("https://")
        assert wl.instrument(p["dati"]) is not None


def test_satellite_targets_from_promoted_strategy() -> None:
    promo = evaluate(runs())
    t, notes, info = ma.build_targets(
        cfg(), saved(Mode.NUCLEO), promo, [], ma._ucits_map(CONFIG), 50_000, date(2026, 12, 17)
    )
    q = {x.id: x.quota for x in t}
    assert q == {"VWCE": 0.75, "AAPL": 0.125, "MSFT": 0.125}
    assert info["satellite"]["strategia"] == "multifattore" and not notes
    # troppo poco capitale: 12.500 EUR / 2 = 6.250 a posizione va bene, 1.000 no
    t2, notes2, _ = ma.build_targets(
        cfg(), saved(Mode.NUCLEO), promo, [], {}, 1000, date(2026, 12, 17)
    )
    assert [(x.id, x.quota) for x in t2] == [("VWCE", 1.0)] and "ETF mondiale" in notes2[0]
    # lista vecchia
    _, notes3, _ = ma.build_targets(
        cfg(), saved(Mode.NUCLEO), promo, [], {}, 50_000, date(2027, 6, 1)
    )
    assert "rifai la taratura" in notes3[0]


def test_etf_strategy_maps_to_ucits_and_fallbacks() -> None:
    promo = evaluate(runs()).model_copy(
        update={
            "scelta": "rotazione_etf",
            "pesi": {"data": "2026-11-30", "pesi": {"QQQ": 0.5, "VWRL": 0.5}},
        }
    )
    t, _, _ = ma.build_targets(
        cfg(), saved(Mode.NUCLEO), promo, [], ma._ucits_map(CONFIG), 50_000, date(2026, 12, 17)
    )
    q = {x.id: round(x.quota, 4) for x in t}
    assert q == {"VWCE": 0.875, "SXRV": 0.125}
    none = evaluate([])
    t2, notes, _ = ma.build_targets(
        cfg(), saved(Mode.FATTORI), none, [], {}, 50_000, date(2026, 12, 17)
    )
    assert [(x.id, x.quota) for x in t2] == [("VWCE", 1.0)] and notes
    occ = [
        {"id": "KO", "evaluable": True, "piano": {"action": "compra"}},
        {"id": "PEP", "evaluable": True, "piano": {"action": "verifica"}},
    ]
    t3, _, info = ma.build_targets(
        cfg(), saved(Mode.CACCIATORE), none, occ, {}, 50_000, date(2026, 12, 17)
    )
    assert {x.id: round(x.quota, 4) for x in t3} == {"VWCE": 0.9, "KO": 0.1}
    assert info["occasioni"] == ["KO"]
    t4, _, _ = ma.build_targets(
        cfg(), saved(Mode.PRUDENTE), none, [], {}, 50_000, date(2026, 12, 17)
    )
    assert [x.id for x in t4] == ["VWCE", "IEGS", "SGLN"]


class FakeRepo:
    def __init__(self, items: list[Any]) -> None:
        self.items = items

    def calc_runs(self, limit: int = 50, model_name: str | None = None) -> list[Any]:
        return self.items


def test_saved_roundtrip_and_plan(tmp_path: Path) -> None:
    (tmp_path / "modalita.json").write_text((CONFIG / "modalita.json").read_text())
    (tmp_path / "ucits.json").write_text((CONFIG / "ucits.json").read_text())
    assert ma.load_saved(tmp_path) is None
    s = saved(
        Mode.NUCLEO,
        posizioni={"VWCE": Holding(valore_eur=40_000, versato_eur=30_000)},
        commissione_eur=2.0,
    )
    now = datetime(2026, 12, 17, 12, tzinfo=UTC)
    ma.save_saved(tmp_path, s, lambda: now)
    back = ma.load_saved(tmp_path)
    assert back is not None and back.posizioni["VWCE"].versato_eur == 30_000
    assert back.aggiornato == now.isoformat()
    assert json.loads((tmp_path / "profilo_investitore.json").read_text())["modalita"] == (
        "nucleo_satellite"
    )
    items = [
        SimpleNamespace(id=r.run_id, output=out, params={"universo_storico": True})
        for r, out in (
            (SimpleNamespace(run_id=1), run_output(10, {"multifattore": [0.13, 0.14]})),
            (SimpleNamespace(run_id=2), run_output(16, {"multifattore": [0.13, 0.14]})),
        )
    ]
    out = ma.plan(FakeRepo(items), tmp_path, back, [], now)  # type: ignore[arg-type]
    assert out["nome"] == "Nucleo + satellite" and out["mese"] == "2026-12"
    ids = {o["id"] for o in out["piano"]["ordini"]}
    assert {"AAPL", "MSFT"} <= ids
    ov = ma.overview(FakeRepo(items), tmp_path)  # type: ignore[arg-type]
    assert ov["promozione"]["scelta"] == "multifattore" and ov["salvato"]["modalita"]
