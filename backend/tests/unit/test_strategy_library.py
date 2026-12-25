"""Modalita' Strategie d'investimento (ADR 0100): strategie nuove, seconda prova, schede."""

from __future__ import annotations

import math
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from iip.analysis import strategy_library as lib
from iip.engines.decision.strategies import STRATEGY_LABELS, Factors
from iip.engines.decision.strategies_ext import (
    above_trend,
    blend,
    conservative,
    dual_momentum,
    low_volatility,
    magic_formula,
    realized_vol,
    risk_parity,
    trend_following,
    trend_gate,
    volatilities,
    volatility_target,
)
from iip.engines.modes.promotion import CANDIDATES, annual_volatility, evaluate, summarize

CONFIG = Path(__file__).resolve().parents[3] / "config"


def _dates(n: int) -> list[date]:
    out = []
    y, m = 2015, 1
    for _ in range(n):
        nxt = date(y + (m == 12), m % 12 + 1, 1)
        out.append(nxt - timedelta(days=1))
        y, m = y + (m == 12), m % 12 + 1
    return out


D = _dates(30)


def _daily(
    sigma: float, start: date = date(2014, 1, 1), days: int = 900
) -> list[tuple[date, float]]:
    """Prezzi giornalieri che alternano +sigma e -sigma: volatilita' nota."""
    out, p = [], 100.0
    for k in range(days):
        p *= math.exp(sigma if k % 2 else -sigma)
        out.append((start + timedelta(days=k), p))
    return out


def test_realized_vol_scales_with_daily_moves() -> None:
    lo, hi = realized_vol(_daily(0.005), D[20]), realized_vol(_daily(0.02), D[20])
    assert lo is not None and hi is not None and hi == pytest.approx(4 * lo, rel=1e-6)
    assert realized_vol(_daily(0.01, days=50), D[20]) is None  # meno di 200 giorni
    short = realized_vol(_daily(0.01), D[20], last=21)
    assert short == pytest.approx(0.01 * math.sqrt(252), rel=0.05)


def test_low_volatility_and_conservative_choose_calm_stocks() -> None:
    daily = {f"S{k}": _daily(0.002 * (k + 1)) for k in range(10)}
    members = {d: list(daily) for d in D}
    vols = volatilities(D, members, daily)
    assert set(vols) == {d for n, d in enumerate(D) if n == 0 or d.month in (3, 6, 9, 12)}
    w = low_volatility(D, vols, top=3)
    assert set(w[D[0]]) == {"S0", "S1", "S2"} and sum(w[D[0]].values()) == pytest.approx(1)
    # conservativa: fra i 5 piu' calmi, momentum e valore
    levels = {
        s: {d: 100 * (1 + 0.01 * k) ** i for i, d in enumerate(D)} for k, s in enumerate(daily)
    }
    factors = {d: {s: Factors(None, 10.0 + k, 0.05) for k, s in enumerate(daily)} for d in D}
    c = conservative(D, levels, vols, factors, top=2)
    first = min(c)
    assert first.month in (3, 6, 9, 12) and set(c[first]) <= {"S0", "S1", "S2", "S3", "S4"}


def test_magic_formula_yearly_cheap_and_good() -> None:
    names = [f"S{k}" for k in range(6)]
    members = {d: names for d in D}
    factors = {d: {s: Factors(float(k), 5.0 + k, None) for k, s in enumerate(names)} for d in D}
    factors[D[0]]["S5"] = Factors(9.0, -3.0, None)  # utili negativi: il meno economico
    w = magic_formula(D, members, factors, top=2)
    assert all(d == D[0] or d.month == 12 for d in w)
    assert len(w[D[0]]) == 2


def test_trend_and_dual_momentum_rules() -> None:
    up = {d: 100 * 1.01**i for i, d in enumerate(D)}
    down = {d: 100 * 0.98**i for i, d in enumerate(D)}
    flat = {d: 100 * 1.001**i for i, d in enumerate(D)}
    assert above_trend(up, D, 8) is None and above_trend(up, D, 9) is True
    assert trend_following(D, {"SPY": down, "SHY": flat})[D[12]] == {"SHY": 1.0}
    assert trend_following(D, {"SPY": up})[D[12]] == {"SPY": 1.0}
    lv = {"SPY": up, "EFA": {d: 100 * 1.02**i for i, d in enumerate(D)}, "SHY": flat, "AGG": flat}
    assert dual_momentum(D, lv)[D[12]] == {"EFA": 1.0}
    lv2 = {"SPY": down, "EFA": up, "SHY": flat, "IEF": flat}
    assert dual_momentum(D, lv2)[D[12]] == {"IEF": 1.0}  # azioni USA sotto la liquidita'
    assert min(dual_momentum(D, lv)) == D[12]


def test_volatility_target_and_risk_parity() -> None:
    daily = {"SPY": _daily(0.02), "TLT": _daily(0.005), "GLD": _daily(0.01), "SHY": _daily(0.001)}
    lv = {k: {d: 100.0 for d in D} for k in ("SPY", "TLT", "GLD", "SHY")}
    w = volatility_target(D, daily, lv)[D[20]]
    # volatilita' circa 0,02*sqrt(252)=31,7%: 15/31,7 = 0,47 -> 0,45 o 0,50
    assert w["SPY"] in (pytest.approx(0.45), pytest.approx(0.5))
    assert w["SPY"] + w["SHY"] == pytest.approx(1)
    calm = volatility_target(D, {"SPY": _daily(0.001)}, lv)[D[20]]
    assert calm == {"SPY": 1.0}  # mai leva
    rp = risk_parity(D, daily, lv)[D[20]]
    assert set(rp) == {"SPY", "TLT", "GLD"}  # DBC manca, 3 bastano
    assert rp["TLT"] == pytest.approx(4 * rp["SPY"], rel=1e-6)
    assert sum(rp.values()) == pytest.approx(1)


def test_trend_gate_and_blend() -> None:
    up = {d: 100 * 1.01**i for i, d in enumerate(D)}
    crash = dict(up)
    for i, d in enumerate(D[15:], start=15):
        crash[d] = up[D[14]] * 0.9 ** (i - 14)
    inner = {D[10]: {"A": 0.5, "B": 0.5}}
    g = trend_gate(D, inner, {"SPY": crash, "SHY": up})
    assert g[D[10]] == {"A": 0.5, "B": 0.5}
    assert any(w == {"SHY": 1.0} for w in g.values())
    assert len(g) == 2  # una data solo quando cambia
    b = blend([({D[0]: {"X": 1.0}}, 0.5), ({D[2]: {"Y": 1.0}, D[5]: {"X": 1.0}}, 0.5)])
    assert D[0] not in b and b[D[2]] == {"X": 0.5, "Y": 0.5} and b[D[5]] == {"X": 1.0}


def test_all_new_strategies_have_labels_and_are_candidates() -> None:
    new = [
        "bassa_volatilita",
        "conservativa",
        "formula_magica",
        "tendenza_10_mesi",
        "momentum_doppio",
        "volatilita_obiettivo",
        "parita_rischio",
        "fattori_con_tendenza",
        "difesa_attiva",
        "bilanciere",
    ]
    assert all(k in STRATEGY_LABELS and k in CANDIDATES for k in new)


# --- seconda prova: pari con meno rischio -----------------------------------------------


def _points(vol: float, n: int = 60) -> list[dict[str, Any]]:
    v, out = 100.0, []
    for k in range(n):
        v *= 1 + (vol if k % 2 else -vol) + 0.008
        out.append({"as_of": f"d{k}", "value": v})
    return out


def _run(years: int, rows: dict[str, tuple[list[float], float]]) -> dict[str, Any]:
    return {
        "anni": years,
        "imposte": True,
        "simulazione": {
            "risultati": [
                {
                    "key": k,
                    "half_returns": h,
                    "annual_return": sum(h) / 2,
                    "max_drawdown": -0.2,
                    "points": _points(vol),
                }
                for k, (h, vol) in rows.items()
            ]
        },
    }


ROWS = {
    "indice_SPY": ([0.12, 0.12], 0.04),
    "strategia_bassa_volatilita": ([0.115, 0.118], 0.03),  # -0,5 punti, piu' calma: pari
    "strategia_momentum": ([0.10, 0.13], 0.03),  # -2 punti in una meta': no
    "strategia_bilanciere": ([0.12, 0.12], 0.039),  # stessa resa ma rischio quasi uguale: no
}


def test_annual_volatility() -> None:
    assert annual_volatility(_points(0.04)) == pytest.approx(0.04 * math.sqrt(12), rel=0.05)
    assert annual_volatility(_points(0.04, 5)) is None


def test_defensive_test_needs_both_runs() -> None:
    p = {"universo_storico": True}
    runs = [summarize(1, _run(10, ROWS), p), summarize(2, _run(16, ROWS), p)]
    by = {v.strategia: v for v in evaluate(runs).verdetti}
    assert by["bassa_volatilita"].pari_meno_rischio is True
    assert by["bassa_volatilita"].promossa is False
    assert by["momentum"].pari_meno_rischio is False
    assert by["bilanciere"].pari_meno_rischio is False
    only_short = {v.strategia: v for v in evaluate(runs[:1]).verdetti}
    assert only_short["bassa_volatilita"].pari_meno_rischio is None


# --- schede ------------------------------------------------------------------------------


def test_every_card_is_valid_and_points_to_real_rows() -> None:
    cat = lib.load_catalog(CONFIG)
    assert len(cat) >= 30
    ids = [m["id"] for m, _ in cat]
    assert len(ids) == len(set(ids))
    for meta, body in cat:
        assert meta["titolo"] and meta["famiglia"] in lib.FAMILIES, meta["id"]
        assert meta["esito"] in lib.OUTCOMES, meta["id"]
        assert "## In breve" in body and lib.summary_of(body), meta["id"]
        for k in meta["prova"]:
            if k.startswith("strategia_"):
                assert k.removeprefix("strategia_") in STRATEGY_LABELS, k
            else:
                assert k.split("_")[0] in ("indice", "etf", "classico", "pesi"), k


def test_parse_rejects_bad_cards() -> None:
    with pytest.raises(ValueError):
        lib.parse("senza intestazione")
    with pytest.raises(ValueError):
        lib.parse("---\nid: ../x\n---\ntesto")
    meta, body = lib.parse("---\nid: ok\nprova: a, b\n---\n## In breve\n\nCiao **mondo**.\n")
    assert meta["prova"] == ["a", "b"] and lib.summary_of(body) == "Ciao mondo."


class _Repo:
    def __init__(self, rows: list[Any]) -> None:
        self.rows = rows

    def calc_runs(self, limit: int, model_name: str) -> list[Any]:
        return self.rows


def test_overview_and_detail_with_runs() -> None:
    p = {"universo_storico": True}
    repo = _Repo(
        [
            SimpleNamespace(id=1, output=_run(10, ROWS), params=p),
            SimpleNamespace(id=2, output=_run(16, ROWS), params=p),
        ]
    )
    ov = lib.overview(repo, CONFIG)  # type: ignore[arg-type]
    assert ov["tarature"]["dieci_anni"]["id"] == 1 and ov["famiglie"][0] == "guida"
    low = next(s for s in ov["schede"] if s["id"] == "bassa-volatilita")
    test = next(t for t in low["prove"] if t["chiave"] == "strategia_bassa_volatilita")
    assert test["esito"] == "pari_meno_rischio"
    assert test["sedici_anni"]["indice"]["volatilita"] is not None
    spy = next(s for s in ov["schede"] if s["id"] == "indice-basso-costo")["prove"][0]
    assert spy["esito"] == "riferimento"
    d = lib.detail(repo, CONFIG, "momentum")  # type: ignore[arg-type]
    assert d["testo"].startswith("## In breve")
    assert next(t for t in d["prove"])["esito"] == "non_supera"
    with pytest.raises(LookupError):
        lib.detail(repo, CONFIG, "../etc")  # type: ignore[arg-type]
    empty = lib.overview(_Repo([]), CONFIG)  # type: ignore[arg-type]
    assert all(
        t["esito"] in ("non_provata", "riferimento") for s in empty["schede"] for t in s["prove"]
    )


# --- correzioni dopo la prima taratura a 16 anni (strategie 2.1, simulazione 2.5) --------


def test_small_new_positions_are_bought_despite_band() -> None:
    from iip.engines.decision.simulation import simulate_signal

    dates = D[:6]
    lv = {f"S{k}": {d: 100.0 for d in dates} for k in range(40)} | {
        "SPY": {d: 100.0 for d in dates}
    }
    w = {f"S{k}": 0.3 / 40 for k in range(40)} | {"SPY": 0.7}  # 0,75% a titolo, banda 1%
    r = simulate_signal("x", "x", dates, {}, lv, lv, 100_000.0, core={dates[0]: w}, band=0.01)
    assert r.trades + r.core_switches >= 41


def test_coverage_gaps_flag_late_fx_and_reference() -> None:
    from iip.analysis.calibration import coverage_gaps

    dates = D[:24]
    late = [(D[12], 1.0)]
    series = {"SPY": (late, "USD")}
    gaps = coverage_gaps(dates, series, {"USD": late}, {D[12]: 0.02}, {"SPY": "S&P 500"})
    assert len(gaps) == 3 and "EUR/USD" in gaps[0]
    ok = [(D[0], 1.0)]
    assert coverage_gaps(dates, {"SPY": (ok, "USD")}, {"USD": ok}, {D[0]: 0.02}, {"SPY": "x"}) == []


def test_incomplete_runs_are_ignored_by_the_tests() -> None:
    p = {"universo_storico": True}
    bad = _run(16, ROWS) | {"dati_incompleti": ["cambio EUR/USD solo dal 2016-12-01"]}
    runs = [summarize(1, _run(10, ROWS), p), summarize(2, bad, p)]
    ev = evaluate(runs)
    assert ev.taratura_lunga is None
    assert any("va rifatta" in a for a in ev.avvisi)


# --- strategie 2.2: soglia fra comprare e tenere, leva con tendenza ---------------------


def test_hold_threshold_keeps_stocks_that_slip_a_little() -> None:
    from iip.engines.decision.strategies import stock_momentum

    dates = _dates(30)
    names = [f"S{k:02d}" for k in range(50)]
    members = dict.fromkeys(dates, names)
    # i primi 12 mesi: S00 il piu' forte, S49 il piu' debole
    lv: dict[str, dict[date, float]] = {
        s: {d: 100.0 * (1 + 0.001 * (50 - k)) ** i for i, d in enumerate(dates)}
        for k, s in enumerate(names)
    }
    first = stock_momentum(dates, members, lv, top=20, hold=40)
    plain = stock_momentum(dates, members, lv, top=20)
    start = min(first)
    assert set(first[start]) == {f"S{k:02d}" for k in range(20)} == set(plain[start])
    # da qui S00-S04 rallentano e scivolano verso il 25esimo-30esimo posto
    for k in range(5):
        s = names[k]
        base = lv[s][dates[12]]
        for i, d in enumerate(dates[13:], start=13):
            lv[s][d] = base * (1 + 0.001 * 22) ** (i - 12)
    held = stock_momentum(dates, members, lv, top=20, hold=40)
    plain = stock_momentum(dates, members, lv, top=20)
    later = max(held)
    assert {"S00", "S01"} <= set(held[later])  # tenuti: ancora fra i primi 40
    assert "S00" not in plain[later]  # senza soglia escono subito
    assert len(held[later]) == 20 and sum(held[later].values()) == pytest.approx(1.0)


def test_leveraged_trend_follows_the_200_day_average() -> None:
    from iip.engines.decision.strategies_ext import above_sma, leveraged_trend

    start = date(2014, 1, 1)
    up = [(start + timedelta(days=k), 100.0 * 1.001**k) for k in range(600)]
    days = [x[0] for x in up]
    assert above_sma(up, days, start + timedelta(days=100)) is None  # meno di 200 prezzi
    assert above_sma(up, days, start + timedelta(days=400)) is True
    assert above_sma(up, days, start + timedelta(days=700)) is None  # prezzo troppo vecchio
    down = [(d, 100.0 * 0.999**k) for k, (d, _) in enumerate(up)]
    when = [d for d in D if start + timedelta(days=250) < d < start + timedelta(days=590)]
    grid = {"SSO": dict.fromkeys(when, 1.0), "SHY": dict.fromkeys(when, 1.0)}
    assert all(w == {"SSO": 1.0} for w in leveraged_trend(when, {"SPY": up}, grid).values())
    assert all(w == {"SHY": 1.0} for w in leveraged_trend(when, {"SPY": down}, grid).values())
    no_sso = leveraged_trend(when, {"SPY": up}, {"SHY": grid["SHY"]})
    assert no_sso == {}  # senza prezzi dell'ETF a leva non si sceglie


def test_leverage_is_tested_but_never_a_satellite_candidate() -> None:
    assert "leva_con_tendenza" in STRATEGY_LABELS and "leva_con_tendenza" not in CANDIDATES
    assert "qualita_momentum_soglia" in STRATEGY_LABELS
    assert "qualita_momentum_soglia" in CANDIDATES


def test_a_reference_born_later_does_not_invalidate_the_run() -> None:
    """VWRL quota dal 2012: a 16 anni manca la sua riga, ma la taratura resta valida."""
    from iip.analysis.calibration import REFERENCES, coverage_gaps, judged_references

    dates = D[:24]
    early, late = [(D[0], 1.0)], [(D[12], 1.0)]
    series = {"SPY": (early, "USD"), "VWRL": (late, "EUR")}
    judged = judged_references(REFERENCES)
    assert list(judged) == ["SPY"]
    assert coverage_gaps(dates, series, {"USD": early}, {D[0]: 0.02}, judged) == []
    assert coverage_gaps(dates, series, {"USD": early}, {D[0]: 0.02}, REFERENCES) != []
