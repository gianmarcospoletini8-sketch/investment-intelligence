"""Scaricamento a rate dell'universo storico sul database reale (ADR 0032)."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from iip.analysis.calibration import load_historical, load_historical_plan
from iip.core.provenance import Nature, Provenance
from iip.dal.adapters import tiingo, yahoo
from iip.dal.contracts import ProviderInfo
from iip.dal.models import FetchResult, PriceAdjustment, PriceBar
from iip.db.repository import Repository
from iip.jobs.historical import HistoricalDownloader
from iip.jobs.watchlist import WatchedInstrument, Watchlist
from tests.integration.conftest import URL
from tests.unit.engines_helpers import us_year

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not URL, reason="IIP_TEST_DATABASE_URL non impostata"),
]

NOW = datetime(2026, 12, 11, 20, 0, tzinfo=UTC)
WL = Watchlist(
    instruments=[
        WatchedInstrument(
            id="AAPL", currency="USD", sources={"tiingo": "AAPL"}, subject="CIK0000320193"
        ),
        WatchedInstrument(id="SPY", currency="USD", sources={"tiingo": "SPY"}),
    ]
)


def weekly(start: date, end: date) -> list[date]:
    d, out = start, []
    while d <= end:
        out.append(d)
        d += timedelta(days=7)
    return out


class FakePrices:
    """Prezzi settimanali per simbolo, tra le date indicate; conta i simboli chiesti."""

    def __init__(self, info: ProviderInfo, spans: dict[str, tuple[date, date]]):
        self._info, self.spans = info, spans
        self.asked: list[str] = []
        self.metas: dict[str, dict[str, Any]] = {}

    @property
    def info(self) -> ProviderInfo:
        return self._info

    def meta(self, symbol: str) -> dict[str, Any] | None:
        self.asked.append(symbol)
        return self.metas.get(symbol)

    def daily_bars(self, symbol: str, start: date, end: date, **kw: Any) -> FetchResult:
        self.asked.append(symbol)
        span = self.spans.get(symbol)
        if span is None:
            return FetchResult()
        days = [d for d in weekly(*span) if start <= d <= end]
        return FetchResult(
            bars=[
                PriceBar(
                    instrument=kw["instrument"],
                    trade_date=d,
                    open=None,
                    high=None,
                    low=None,
                    close=Decimal("10") + Decimal(i) / 100,
                    volume=None,
                    currency="USD",
                    adjustment=PriceAdjustment.RAW
                    if self._info.source_id == "tiingo"
                    else PriceAdjustment.SPLIT,
                    provenance=Provenance(
                        source_id=self._info.source_id,
                        nature=Nature.OBSERVED,
                        known_at=datetime(d.year, d.month, d.day, 23, tzinfo=UTC),
                        retrieved_at=NOW,
                    ),
                )
                for i, d in enumerate(days)
            ]
        )


class FakeSec:
    def __init__(self, years: dict[str, list[int]]):
        self.years = years
        self.asked: list[str] = []

    def company_facts(self, entity_id: str) -> FetchResult:
        self.asked.append(entity_id)
        facts = [f for fy in self.years.get(entity_id, []) for f in us_year(fy, subject=entity_id)]
        return FetchResult(facts=facts)


class FakeListings:
    def ticker_ciks(self) -> dict[str, str]:
        return {"LIVE": "CIK0000000001", "AAPL": "CIK0000320193"}

    def cik_lookup_text(self) -> str:
        return "DEAD CORP /DE/:0000000002:\nREUSE INC:0000000003:\n"


def write_config(tmp: Path) -> tuple[Path, Path]:
    membri = tmp / "sp500_membri.csv"
    membri.write_text(
        "ticker,start_date,end_date\n"
        "AAPL,1996-01-02,\n"
        "LIVE,2012-03-01,\n"
        "DEAD,2005-01-03,2015-06-30\n"
        "REUSE,2008-01-02,2013-01-02\n"
        "NONAME,2009-01-02,2014-01-02\n"
        "OLD,1996-01-02,2004-01-02\n"
    )
    etf = tmp / "etf.json"
    etf.write_text(
        json.dumps(
            {
                "etf": [
                    {"id": "XLK", "nome": "Tecnologia", "categoria": "Settori USA"},
                    {"id": "NOPE", "nome": "Senza prezzi", "categoria": "Temi"},
                ]
            }
        )
    )
    return membri, etf


def test_downloader_resolves_checks_coverage_and_resumes(repo: Repository, tmp_path: Path) -> None:
    repo.upsert_source(yahoo.INFO)
    membri, etf = write_config(tmp_path)
    today = NOW.date()
    ti = FakePrices(
        tiingo.INFO,
        {
            "LIVE": (date(2009, 1, 5), today),
            "DEAD": (date(2004, 1, 5), date(2015, 7, 10)),
            "REUSE": (date(2020, 1, 6), today),  # ticker riusato: prezzi di un'altra societa'
            "NONAME": (date(2008, 1, 7), date(2014, 2, 3)),
        },
    )
    ti.metas = {
        "DEAD": {"ticker": "dead", "name": "Dead Corp."},
        "REUSE": {"ticker": "reuse", "name": "Reuse Inc"},
        "NONAME": {"ticker": "noname", "name": "Nobody Knows Ltd"},
    }
    yf = FakePrices(
        yahoo.INFO, {"LIVE": (date(2009, 1, 5), today), "XLK": (date(2009, 1, 5), today)}
    )
    sec = FakeSec(
        {
            "CIK0000000001": list(range(2010, 2026)),
            "CIK0000000002": list(range(2008, 2016)),
        }
    )
    lines: list[str] = []
    dl = HistoricalDownloader(
        repo,
        WL,
        {"tiingo": ti, "yfinance": yf},
        sec,
        FakeListings(),
        lambda: NOW,
        480,
        lines.append,
    )  # type: ignore[arg-type]
    out = dl.run(membri, etf, sample=10)
    plan = load_historical_plan(repo)
    assert plan is not None
    st = {s.ticker: s for s in plan.stocks}
    assert set(st) == {"AAPL", "LIVE", "DEAD", "REUSE", "NONAME"}  # OLD uscito prima del 2010
    assert st["AAPL"].status == "watchlist"
    assert st["LIVE"].status == "pronto" and st["LIVE"].listed is True
    assert st["LIVE"].sources == {"tiingo": "LIVE", "yfinance": "LIVE"}
    assert st["DEAD"].status == "pronto" and st["DEAD"].cik == "CIK0000000002"
    assert st["DEAD"].listed is False and st["DEAD"].name == "Dead Corp."
    assert st["REUSE"].status == "senza_prezzi"
    assert st["NONAME"].status == "senza_cik"
    assert plan.etfs == ["XLK"]
    assert set(out["motivi"]) == {"REUSE", "NONAME"}
    assert out["stati"] == {"watchlist": 1, "pronto": 2, "senza_prezzi": 1, "senza_cik": 1}
    # simboli Tiingo del mese: i 4 titoli (meta e prezzi dello stesso simbolo contano una volta)
    assert sorted(plan.tiingo_symbols) == ["DEAD", "LIVE", "NONAME", "REUSE"]
    assert out["tiingo_rimasti"] == 480 - 4 - 2  # meno i 2 della watchlist
    # i bilanci della societa' sbagliata non si scaricano: nessun CIK per REUSE
    assert "CIK0000000003" not in sec.asked or st["REUSE"].status == "senza_prezzi"
    # Rilancio: i titoli scartati non si richiedono, quelli pronti si aggiornano soltanto.
    ti.asked.clear()
    dl.run(membri, etf, sample=10)
    assert "NONAME" not in ti.asked and "REUSE" not in ti.asked
    hist = load_historical(repo, tmp_path)
    assert hist is not None and [e.id for e in hist[1]] == ["XLK", "NOPE"]


def test_downloader_respects_tiingo_monthly_limit(repo: Repository, tmp_path: Path) -> None:
    repo.upsert_source(yahoo.INFO)
    membri, etf = write_config(tmp_path)
    today = NOW.date()
    ti = FakePrices(tiingo.INFO, {"DEAD": (date(2004, 1, 5), date(2015, 7, 10))})
    ti.metas = {"DEAD": {"ticker": "dead", "name": "Dead Corp."}}
    yf = FakePrices(yahoo.INFO, {"LIVE": (date(2009, 1, 5), today)})
    sec = FakeSec(
        {"CIK0000000001": list(range(2010, 2026)), "CIK0000000002": list(range(2008, 2016))}
    )
    # limite 3: 2 simboli della watchlist, ne resta 1
    dl = HistoricalDownloader(
        repo,
        WL,
        {"tiingo": ti, "yfinance": yf},
        sec,
        FakeListings(),
        lambda: NOW,
        3,
        lambda _: None,
    )  # type: ignore[arg-type]
    out = dl.run(membri, etf, sample=10)
    assert len(set(ti.asked)) == 1
    plan = load_historical_plan(repo)
    assert plan is not None
    st = {s.ticker: s for s in plan.stocks}
    # i quotati senza posto su Tiingo usano solo Yahoo; gli altri restano da fare
    assert st["LIVE"].status == "pronto"
    assert sum(1 for s in plan.stocks if s.status == "da_fare") >= 2
    assert out["da_rifare"]
    assert "limite mensile di Tiingo" in out["motivi"][out["da_rifare"][0]]
