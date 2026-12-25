"""Elenco dei 100 ETF europei (ADR 0151)."""

from __future__ import annotations

from datetime import date
from pathlib import Path

from iip.analysis.calibration import simulations
from iip.core.ucits_catalog import load_ucits_catalog, with_ucits
from iip.core.watchlist import Watchlist, load_watchlist
from iip.dal.historical_universe import load_etfs

CONFIG = Path(__file__).resolve().parents[3] / "config"


def _isin_ok(isin: str) -> bool:
    """Cifra di controllo dell'ISIN (Luhn sulle cifre, lettere = 10-35)."""
    digits = "".join(str(int(c, 36)) for c in isin)
    total = 0
    for k, c in enumerate(reversed(digits)):
        n = int(c) * (2 if k % 2 else 1)
        total += n // 10 + n % 10
    return total % 10 == 0


def test_catalog_follows_its_own_criteria() -> None:
    cat = load_ucits_catalog(CONFIG)
    assert len(cat.etf) == 100 and cat.criteri
    for field in ("id", "isin", "indice", "yahoo"):
        values = [getattr(e, field) for e in cat.etf]
        assert len(set(values)) == len(values), field  # un solo fondo per indice
    for e in cat.etf:
        assert _isin_ok(e.isin), e.isin
        assert e.ter <= 0.0075 and e.dimensione_mln_eur >= 400, e.id
        assert e.borsa_italiana or e.xetra, e.id
        assert e.isin in e.fonte and e.dal < e.dati_al


def test_catalog_does_not_clash_with_other_lists() -> None:
    cat = load_ucits_catalog(CONFIG)
    wl = load_watchlist(CONFIG / "watchlist.json")
    ids = {e.id for e in cat.etf}
    assert not ids & {e.id for e in load_etfs(CONFIG / "storico" / "etf.json")}
    for e in cat.etf:  # stesso id nella watchlist = stesso fondo e stessa quotazione
        w = wl.instrument(e.id)
        if w is None:
            continue
        assert w.isin in (None, e.isin) and w.currency == e.valuta
        assert w.sources["yfinance"] == e.yahoo


def test_with_ucits_keeps_watchlist_definitions(tmp_path: Path) -> None:
    cat = load_ucits_catalog(CONFIG)
    wl = load_watchlist(CONFIG / "watchlist.json")
    out = with_ucits(wl, cat.etf)
    assert out.instrument("SXR8") == wl.instrument("SXR8")
    added = out.instrument("VWCE")
    assert added is not None and added.riferimento and added.sources == {"yfinance": "VWCE.DE"}
    assert len({i.id for i in out.instruments}) == len(out.instruments)
    assert load_ucits_catalog(tmp_path).etf == [] and with_ucits(Watchlist(), []) == Watchlist()


def test_model_chooses_only_among_the_given_etfs() -> None:
    days = [date(2020 + k // 12, k % 12 + 1, 28) for k in range(30)]
    levels = {
        iid: ([(d, 100 * (1 + g) ** k) for k, d in enumerate(days)], "EUR")
        for iid, g in {"SPY": 0.03, "QQQ": 0.02, "VWCE": 0.01, "LYP6": 0.005}.items()
    }
    names = {"VWCE": "FTSE All-World", "LYP6": "STOXX Europe 600"}
    core = {"SPY": "S&P 500", "QQQ": "Nasdaq-100"}
    _, info = simulations(
        [], days, levels, {}, {"SPY": "S&P 500"}, 10_000.0, etf_names=core, model_etfs=names
    )
    assert info["etf_candidati"] == names
    used = {k for w in info["pesi_modello"] for k in w["pesi"]}
    assert used and used <= set(names)
    _, usual = simulations([], days, levels, {}, {"SPY": "S&P 500"}, 10_000.0, etf_names=core)
    assert usual["etf_candidati"] == core
