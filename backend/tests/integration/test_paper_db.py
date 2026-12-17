"""Portafoglio simulato e diario sul database (ADR 0028)."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from iip.analysis import paper
from iip.analysis.alerts import run_alerts
from iip.config import Settings
from iip.core.units import Unit, UnitKind
from iip.core.watchlist import WatchedInstrument, Watchlist
from iip.dal.adapters import ecb_fx
from iip.dal.models import PriceAdjustment, PriceBar
from iip.db.repository import Repository
from tests.integration.conftest import URL  # noqa: F401
from tests.integration.test_valuation_db import _prov, _rate

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not URL, reason="IIP_TEST_DATABASE_URL non impostata"),
]

WL = Watchlist(
    instruments=[
        WatchedInstrument(id="AAA", currency="USD", sources={"tiingo": "AAA"}, sector="Tech"),
        WatchedInstrument(id="ITA", currency="EUR", sources={"tiingo": "ITA"},
                          isin="IT0003132476", sector="Energia"),
        WatchedInstrument(id="SPY", currency="USD", sources={"tiingo": "SPY"}),
        WatchedInstrument(id="EXSA", currency="EUR", sources={"tiingo": "EXSA"}),
    ]
)  # fmt: skip
START = date(2025, 1, 2)
ORDER_DAY = date(2025, 12, 1)  # lunedi'
END = datetime(2025, 12, 31, 23, tzinfo=UTC)
SETTINGS = Settings(database_url="postgresql://x", alert_var_threshold=0.005)


def _bars(inst: str, ccy: str, drift: float, swing: float = 0.0) -> list[PriceBar]:
    out, px, d, i = [], 100.0, START, 0
    while d <= END.date():
        if d.weekday() < 5:
            px *= 1 + drift + (swing if i % 2 else -swing)
            out.append(
                PriceBar(
                    instrument=inst,
                    trade_date=d,
                    open=Decimal(str(round(px * 0.99, 4))),
                    high=None,
                    low=None,
                    close=Decimal(str(round(px, 4))),
                    volume=1_000_000,
                    currency=ccy,
                    adjustment=PriceAdjustment.RAW,
                    provenance=_prov("tiingo", d),
                )  # fmt: skip
            )
            i += 1
        d += timedelta(days=1)
    return out


@pytest.fixture
def market(repo: Repository) -> Repository:
    repo.upsert_source(ecb_fx.INFO)
    for inst, ccy, drift, swing in (
        ("AAA", "USD", 0.002, 0.02),
        ("ITA", "EUR", 0.0, 0.0),
        ("SPY", "USD", 0.001, 0.0),
        ("EXSA", "EUR", 0.0005, 0.0),
    ):
        repo.add_bars(_bars(inst, ccy, drift, swing), "single_source")  # fmt: skip
    fx = Unit(kind=UnitKind.FX_RATE, currency="USD", label="USD per 1 EUR")
    repo.add_facts([_rate("FX:EUR/USD", "ecb_reference_rate", "1.25", START, "ecb_exr", fx)])
    return repo


def _at(d: date, hour: int = 20) -> datetime:
    return datetime(d.year, d.month, d.day, hour, tzinfo=UTC)


def test_paper_orders_and_state(market: Repository) -> None:
    assert paper.paper_state(market, WL, END, SETTINGS)["start"] is None
    oid = paper.place_order(market, WL, "AAA", "compra", lambda: _at(ORDER_DAY), 2000.0)
    paper.place_order(market, WL, "ITA", "compra", lambda: _at(ORDER_DAY), 1000.0, note="prova")
    late = paper.place_order(market, WL, "AAA", "compra", lambda: _at(END.date()), 500.0)
    with pytest.raises(ValueError):
        paper.place_order(market, WL, "ZZZ", "compra", lambda: _at(ORDER_DAY), 100.0)
    with pytest.raises(ValueError):
        paper.place_order(market, WL, "AAA", "vendi", lambda: _at(ORDER_DAY))

    st = paper.paper_state(market, WL, END, SETTINGS)
    by = {t["order_id"]: t for t in st["trades"]}
    assert by[oid]["status"] == "eseguito" and by[oid]["executed"] == "2025-12-02"
    assert by[late]["status"] == "in_attesa"
    ita = next(t for t in st["trades"] if t["instrument"] == "ITA")
    # commissione minima 2,50 + mezzo spread 0,50 + imposta italiana 0,10% nel 2025
    assert ita["costs_eur"] == pytest.approx(4.0) and ita["nota_ordine"] == "prova"
    assert {p["instrument"] for p in st["positions"]} == {"AAA", "ITA"}
    assert st["benchmark_return"] is not None and st["curve"]
    assert st["rischio"] is not None and st["rischio"]["var"] > 0
    assert st["settori"]["Tech"] > 0

    # annullare: solo se in attesa
    with pytest.raises(ValueError, match="non annullabile"):
        paper.cancel_order(market, WL, oid, END, SETTINGS, lambda: END)
    paper.cancel_order(market, WL, late, END, SETTINGS, lambda: END)
    st = paper.paper_state(market, WL, END, SETTINGS)
    assert {t["order_id"]: t for t in st["trades"]}[late]["status"] == "annullato"

    stock, sector = paper.holdings_eur(market, WL, END, SETTINGS)
    assert stock["AAA"] > 0 and sector["Energia"] > 0
    with pytest.raises(DBAPIError, match="sola aggiunta"):
        market.s.execute(text("DELETE FROM paper_order"))


def test_journal_reviews_and_alerts(market: Repository) -> None:
    decided = date(2025, 6, 2)
    out = paper.add_decision(market, WL, "AAA", "compro", lambda: _at(decided),
                             thesis="Tesi di prova abbastanza lunga", exit_condition="Se cala",
                             paper_amount_eur=1000.0)  # fmt: skip
    assert out["ordine_simulato"]
    nb = paper.add_decision(market, WL, "ITA", "non_compro", lambda: _at(decided))
    with pytest.raises(ValueError):
        paper.add_decision(market, WL, "AAA", "boh", lambda: _at(decided))

    view = paper.journal_view(market, WL, END, SETTINGS)
    d = next(x for x in view["decisioni"] if x["id"] == out["id"])
    r3 = d["revisioni"][0]
    assert r3["months"] == 3 and r3["reached"] and r3["da_rivedere"]
    assert r3["stock_return"] is not None and r3["benchmark_return"] is not None
    assert not d["revisioni"][2]["reached"]  # 12 mesi non ancora
    assert {x["id"] for x in view["da_rivedere"]} == {out["id"], nb["id"]}

    paper.add_review(market, out["id"], 3, "Andata come previsto", lambda: END)
    paper.add_correction(market, out["id"], lambda: END, thesis="Tesi corretta")
    with pytest.raises(ValueError):
        paper.add_review(market, out["id"], 4, "x", lambda: END)
    with pytest.raises(ValueError):
        paper.add_correction(market, out["id"], lambda: END)
    view = paper.journal_view(market, WL, END, SETTINGS)
    d = next(x for x in view["decisioni"] if x["id"] == out["id"])
    assert d["tesi"] == "Tesi corretta" and d["correzioni"]
    assert d["revisioni"][0]["nota"] == "Andata come previsto"
    assert not d["revisioni"][0]["da_rivedere"]

    # avvisi: revisioni dovute e VaR sopra la soglia (bassa apposta)
    low = SETTINGS.model_copy(update={"alert_var_threshold": 0.001})
    res = run_alerts(market, WL, END, lambda: END, save=False, settings=low)
    kinds = {a["kind"] for a in res["nuovi"]}
    assert {"revisione", "rischio"} <= kinds, res["nuovi"]


def test_thesis_conditions_and_alert(market: Repository, monkeypatch: pytest.MonkeyPatch) -> None:
    """Tesi rotta (ADR 0053): condizioni salvate, correzioni e avviso una volta sola."""
    card = {"id": "AAA", "upside_to_base": 0.10, "quality": {"score": 70.0},
            "facts": {"roic": 0.15, "wacc": 0.09}, "prezzo_quotazione": 120.0}  # fmt: skip
    monkeypatch.setattr(paper, "latest_cards", lambda repo, as_of=None: {"schede": [card]})
    conds = [
        {"metric": "rialzo_base", "op": "min", "threshold": 0.20},
        {"metric": "qualita", "op": "min", "threshold": 60},
        {"metric": "debito_netto_ebitda", "op": "max", "threshold": 3},
    ]
    out = paper.add_decision(market, WL, "AAA", "compro", lambda: _at(date(2025, 6, 2)),
                             thesis="Tesi", conditions=conds)  # fmt: skip
    with pytest.raises(ValueError):
        paper.add_decision(market, WL, "AAA", "compro", lambda: END,
                           conditions=[{"metric": "boh", "op": "min", "threshold": 1}])  # fmt: skip

    view = paper.journal_view(market, WL, END, SETTINGS)
    d = next(x for x in view["decisioni"] if x["id"] == out["id"])
    assert [c["status"] for c in d["condizioni"]] == ["rotta", "regge", "non_misurabile"]
    assert "rialzo_base" in view["metriche_tesi"]

    res = run_alerts(market, WL, END, lambda: END, save=True, settings=SETTINGS)
    thesis = [a for a in res["nuovi"] if a["kind"] == "tesi_rotta"]
    assert len(thesis) == 1 and "almeno 20.0%" in thesis[0]["text"], thesis
    again = run_alerts(market, WL, END, lambda: END, save=True, settings=SETTINGS)
    assert not [a for a in again["nuovi"] if a["kind"] == "tesi_rotta"]

    # correzione: soglia piu' bassa, la tesi regge di nuovo; lista vuota = condizioni tolte
    paper.add_correction(market, out["id"], lambda: END, conditions=conds[1:] + [
        {"metric": "rialzo_base", "op": "min", "threshold": 0.05}])  # fmt: skip
    d = next(x for x in paper.journal_view(market, WL, END, SETTINGS)["decisioni"])
    assert all(c["status"] != "rotta" for c in d["condizioni"])
    paper.add_correction(market, out["id"], lambda: END, conditions=[])
    d = next(x for x in paper.journal_view(market, WL, END, SETTINGS)["decisioni"])
    assert d["condizioni"] == []
    assert not paper.broken_theses(market, END)


def test_cooling_off_for_off_plan_buy(market: Repository, monkeypatch: pytest.MonkeyPatch) -> None:
    """Periodo di riflessione (ADR 0060): fuori piano si aspetta 48 ore, poi si conferma."""
    card = {"id": "AAA", "judgment": "attraente", "prezzo_quotazione": 120.0,
            "piano": {"action": "verifica", "label": "Verifica"}}  # fmt: skip
    monkeypatch.setattr(paper, "latest_cards", lambda repo, as_of=None: {"schede": [card]})
    t0 = _at(date(2025, 6, 2))
    held = paper.add_decision(market, WL, "AAA", "compro", lambda: t0, thesis="Fretta",
                              paper_amount_eur=500.0, cooling_hours=48)  # fmt: skip
    assert held["in_attesa"] and held["motivi"] == ["il piano della scheda dice: Verifica"]
    assert not market.paper_orders()
    view = paper.journal_view(market, WL, t0, SETTINGS)
    assert view["decisioni"] == [] and view["in_attesa"][0]["esito"] == "aperta"
    with pytest.raises(ValueError, match="non finito"):
        paper.confirm_wait(market, WL, held["id"], lambda: t0 + timedelta(hours=47))
    assert paper.ready_waits(market, t0 + timedelta(hours=47)) == []

    later = t0 + timedelta(hours=49)
    res = run_alerts(market, WL, later, lambda: later, save=True, settings=SETTINGS)
    assert [a for a in res["nuovi"] if a["kind"] == "riflessione"]
    done = paper.confirm_wait(market, WL, held["id"], lambda: later)
    assert done["attesa"] == held["id"] and done["ordine_simulato"] is not None
    with pytest.raises(ValueError, match="gia'"):
        paper.cancel_wait(market, held["id"], lambda: later)
    view = paper.journal_view(market, WL, later, SETTINGS)
    assert view["decisioni"][0]["tesi"] == "Fretta"
    assert view["in_attesa"][0]["esito"] == "confermata"

    # nel piano: nessuna attesa; fuori piano e poi lasciato perdere
    card["piano"] = {"action": "compra", "label": "Compra a scaglioni"}
    assert not paper.add_decision(market, WL, "AAA", "compro", lambda: later,
                                  cooling_hours=48)["in_attesa"]  # fmt: skip
    card["piano"] = {"action": "non_comprare", "label": "Non comprare"}
    w = paper.add_decision(market, WL, "AAA", "compro", lambda: later, cooling_hours=48)
    paper.cancel_wait(market, w["id"], lambda: later, "ci ho ripensato")
    assert paper.waits_view(market, later)[0]["esito"] == "annullata"
    assert not paper.add_decision(market, WL, "AAA", "vendo", lambda: later,
                                  cooling_hours=48)["in_attesa"]  # fmt: skip


def test_journal_patterns(market: Repository) -> None:
    """Errori ricorrenti (ADR 0054): rendimenti prima e dopo dai prezzi del database."""
    for i, day in enumerate((date(2025, 5, 2), date(2025, 6, 2), date(2025, 6, 10))):
        paper.add_decision(market, WL, "AAA", "compro", lambda d=day: _at(d), thesis=f"t{i}")
    paper.add_decision(market, WL, "AAA", "vendo", lambda: _at(date(2025, 6, 20)))
    out = paper.journal_patterns(market, WL, END, SETTINGS)
    assert out["decisioni"] == 4
    keys = {p["key"]: p for p in out["abitudini"]}
    assert set(keys) == {"rincorsa", "vendi_presto", "tieni_perdenti", "troppe_operazioni"}
    # AAA batte il benchmark di circa 10 punti in 3 mesi: al massimo un caso, non ripetuto
    assert keys["rincorsa"]["out_of"] == 3 and keys["rincorsa"]["cases"] < 2
    assert not keys["rincorsa"]["found"] and out["trovate"] == [], out
    assert keys["troppe_operazioni"]["out_of"] == 4
    assert keys["vendi_presto"]["out_of"] == 1  # vendita in guadagno, 6 mesi trascorsi


def test_liquidity_view(market: Repository) -> None:
    """Liquidita' (ADR 0061): controvalore mediano in euro e giorni per vendere."""
    from iip.analysis.liquidity import liquidity_view

    v = liquidity_view(market, WL, "ITA", END, SETTINGS)
    assert v["adv_eur"] == pytest.approx(100_000_000, rel=1e-6)
    assert v["position_eur"] == pytest.approx(1_000.0)  # 10.000 x 10%
    assert v["level"] == "alta" and v["spread"] is None  # niente massimi e minimi
    big = liquidity_view(market, WL, "ITA", END, SETTINGS, amount_eur=1e9)
    assert big["days_to_sell"] == pytest.approx(100.0) and big["level"] == "bassa"
    with pytest.raises(LookupError):
        liquidity_view(market, WL, "XXX", END, SETTINGS)


def test_sensitivity_view(market: Repository) -> None:
    """Sensibilita' (ADR 0062): senza Brent la vista lo dice e non si ferma."""
    from iip.analysis.sensitivity import sensitivity_view

    v = sensitivity_view(market, WL, END, SETTINGS, ["AAA", "ITA"])
    assert [t["instrument"] for t in v["titoli"]] == ["AAA", "ITA"]
    assert any("Brent" in n for n in v["note"])
    assert v["benchmark"] == {"SPY": 0.6, "EXSA": 0.4}
    aaa = v["titoli"][0]
    assert aaa["weeks"] >= 52 and "dollaro" in aaa["missing"]  # cambio solo a inizio anno
    assert [i["factor"] for i in aaa["items"]] == ["mercato"]
    with pytest.raises(LookupError):
        sensitivity_view(market, WL, END, SETTINGS, ["XXX"])


class _FakeScenarioClaude:
    def __init__(self) -> None:
        self.calls = 0

    def call(self, req):  # type: ignore[no-untyped-def]
        from iip.ai.llm import Reply, Usage

        self.calls += 1
        out = {"titolo": "Petrolio alle stelle", "mercato_pct": -8, "tassi_pb": None,
               "petrolio_pct": 300, "dollaro_pct": 5, "ipotesi": ["Brent da 75 a 150"],
               "non_traducibile": []}  # fmt: skip
        return Reply(output=out, stop_reason="end_turn", model=req.model,
                     usage=Usage(input_tokens=500, output_tokens=300))  # fmt: skip


def test_scenario_ask_and_reuse(market: Repository) -> None:
    """Scenario a parole (ADR 0063): shock tagliati ai limiti, costo, riuso della frase."""
    from iip.analysis import scenario

    fake = _FakeScenarioClaude()
    s = SETTINGS.model_copy(update={"anthropic_api_key": "x"})
    out = scenario.ask(market, fake, WL, s, "Petrolio a 150 dollari", END, lambda: END)
    assert out["stato"] == "validated" and not out["riusato"] and out["costo_usd"] > 0
    assert out["traduzione"]["petrolio_pct"] == 200  # tagliato al limite
    imp = out["impatto"]
    assert imp["limiti"] == [] and imp["shock"]["petrolio_pct"] == 200
    assert {t["instrument"] for t in imp["titoli"]} >= {"AAA", "ITA"}
    again = scenario.ask(market, fake, WL, s, "  petrolio a 150   DOLLARI ", END, lambda: END)
    assert again["riusato"] and fake.calls == 1
    assert scenario.history(market)[0]["testo"] == "Petrolio a 150 dollari"
    with pytest.raises(ValueError):
        scenario.ask(market, fake, WL, s, "x", END, lambda: END)


def test_emergency_view_without_rate(market: Repository) -> None:
    """Fondo di emergenza (ADR 0064): senza tasso BCE recente niente stima degli interessi."""
    from iip.analysis.emergency import emergency_view
    from iip.engines.goals.emergency import EmergencyInput

    v = emergency_view(market, EmergencyInput(monthly_expenses_eur=1500), END)
    assert v["months"] == 3 and v["target_eur"] == 4500 and v["liquidita"] is None
    assert v["lavori"]["autonomo"].startswith("lavoro autonomo")


def test_year_end_review(market: Repository) -> None:
    """Revisione di fine anno (ADR 0065): voci calcolate e avviso di dicembre una volta."""
    from iip.analysis.year_end import review, year_end_alerts

    dec = _at(date(2025, 12, 15))  # END e' gia' il 1 gennaio a Roma

    empty = {v["chiave"]: v for v in review(market, WL, dec, SETTINGS)["voci"]}
    assert empty["ribilanciamento"]["stato"] == "info"
    assert empty["minusvalenze"]["stato"] == "ok" and empty["ivafe"]["stato"] == "info"
    paper.place_order(market, WL, "AAA", "compra", lambda: _at(ORDER_DAY), 3000.0)
    r = review(market, WL, dec, SETTINGS)
    voci = {v["chiave"]: v for v in r["voci"]}
    assert r["dicembre"] and voci["ribilanciamento"]["stato"] == "da_fare"
    assert "AAA 100%" in voci["ribilanciamento"]["dettaglio"]
    decl = SETTINGS.model_copy(update={"tax_regime": "dichiarativo",
                                       "tax_carry_eur": {"2021": 800.0}})  # fmt: skip
    voci = {v["chiave"]: v for v in review(market, WL, dec, decl)["voci"]}
    assert voci["ivafe"]["stato"] == "da_fare" and "RW" in voci["ivafe"]["dettaglio"]
    assert voci["minusvalenze"]["stato"] == "da_fare"
    (a,) = year_end_alerts(market, WL, dec, SETTINGS)
    assert a.key == "fine_anno:2025" and "Ribilanciamento" in a.text
    assert year_end_alerts(market, WL, _at(date(2025, 6, 2)), SETTINGS) == []


def test_quarter_review(market: Repository) -> None:
    """Bilancio del trimestre (ADR 0085): numeri, testo AI verificato, riuso."""
    from iip.ai.llm import Reply, Request, Usage
    from iip.analysis import quarter

    now = _at(date(2025, 12, 20))
    empty = quarter.view(market, WL, SETTINGS, now)
    assert empty["trimestre"] == "2025-T3" and empty["vuoto"] and not empty["in_corso"]
    with pytest.raises(ValueError, match="nessun ordine"):
        quarter.explain(market, None, WL, SETTINGS, lambda: now)  # type: ignore[arg-type]
    paper.add_decision(market, WL, "AAA", "compro", lambda: _at(date(2025, 10, 6)), thesis="t")
    paper.place_order(market, WL, "AAA", "compra", lambda: _at(date(2025, 10, 6)), 2000.0)
    paper.add_decision(market, WL, "ITA", "non_compro", lambda: _at(date(2025, 11, 3)))
    v = quarter.view(market, WL, SETTINGS, now, 2025, 4)
    assert v["in_corso"] and v["al"] == "2025-12-20" and not v["vuoto"]
    assert v["decisioni"] == 2 and v["decisioni_per_azione"] == {"compro": 1, "non_compro": 1}
    assert v["ordini_eseguiti"] == 1 and v["acquisti"] == 1 and v["costi_eur"] > 0
    assert v["portafoglio"] is not None and v["benchmark"] is not None
    assert v["migliori"][0]["titolo"] in ("AAA", "ITA") and v["decisioni_valutate"] == 1
    with pytest.raises(ValueError, match="futuro"):
        quarter.view(market, WL, SETTINGS, now, 2026, 2)

    class Fake:
        calls = 0

        def call(self, req: Request) -> Reply:
            Fake.calls += 1
            out = {
                "sintesi": "Trimestre con 2 decisioni.",
                "ha_funzionato": "Poco da dire.",
                "non_ha_funzionato": "Campione piccolo.",
                "regola": "Scrivi la tesi.",
            }
            return Reply(output=out, stop_reason="end_turn", model=req.model,
                         usage=Usage(input_tokens=1500, output_tokens=300))  # fmt: skip

    ai_settings = SETTINGS.model_copy(update={"anthropic_api_key": "x",
                                              "ai_monthly_budget_usd": 16.0})  # fmt: skip
    out = quarter.explain(market, Fake(), WL, ai_settings, lambda: now, 2025, 4)  # type: ignore[arg-type]
    assert out["testo"]["sintesi"] == "Trimestre con 2 decisioni." and not out["riusato"]
    again = quarter.explain(market, Fake(), WL, ai_settings, lambda: now, 2025, 4)  # type: ignore[arg-type]
    assert again["riusato"] and Fake.calls == 1
