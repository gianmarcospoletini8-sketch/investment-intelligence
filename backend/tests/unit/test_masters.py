"""Copia i maestri: moduli 13F, CUSIP -> ticker, strategia senza senno di poi (ADR 0091)."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import httpx
import pytest

from iip.analysis import masters as am
from iip.dal.adapters import openfigi, sec_13f
from iip.dal.contracts import ProviderError
from iip.dal.http import SourceClient
from iip.engines.decision.strategies import copy_masters
from iip.jobs import masters as jm

CONFIG = Path(__file__).resolve().parents[3] / "config"

INFOTABLE = b"""<?xml version="1.0" encoding="UTF-8"?>
<informationTable xmlns="http://www.sec.gov/edgar/document/thirteenf/informationtable">
  <infoTable><nameOfIssuer>APPLE INC</nameOfIssuer><titleOfClass>COM</titleOfClass>
    <cusip>037833100</cusip><value>600</value>
    <shrsOrPrnAmt><sshPrnamt>10</sshPrnamt><sshPrnamtType>SH</sshPrnamtType></shrsOrPrnAmt>
  </infoTable>
  <infoTable><nameOfIssuer>APPLE INC</nameOfIssuer><titleOfClass>COM</titleOfClass>
    <cusip>037833100</cusip><value>400</value>
    <shrsOrPrnAmt><sshPrnamt>5</sshPrnamt><sshPrnamtType>SH</sshPrnamtType></shrsOrPrnAmt>
  </infoTable>
  <infoTable><nameOfIssuer>BANK AMER CORP</nameOfIssuer><titleOfClass>COM</titleOfClass>
    <cusip>060505104</cusip><value>500</value>
    <shrsOrPrnAmt><sshPrnamt>7</sshPrnamt><sshPrnamtType>SH</sshPrnamtType></shrsOrPrnAmt>
  </infoTable>
  <infoTable><nameOfIssuer>APPLE INC</nameOfIssuer><titleOfClass>CALL</titleOfClass>
    <cusip>037833100</cusip><value>900</value><putCall>Call</putCall>
    <shrsOrPrnAmt><sshPrnamt>1</sshPrnamt><sshPrnamtType>SH</sshPrnamtType></shrsOrPrnAmt>
  </infoTable>
  <infoTable><nameOfIssuer>X CONV NOTE</nameOfIssuer><titleOfClass>NOTE</titleOfClass>
    <cusip>123456AB1</cusip><value>800</value>
    <shrsOrPrnAmt><sshPrnamt>800</sshPrnamt><sshPrnamtType>PRN</sshPrnamtType></shrsOrPrnAmt>
  </infoTable>
</informationTable>"""


def test_parse_infotable() -> None:
    pos = sec_13f.parse_infotable(INFOTABLE)
    assert [(p.cusip, p.value, p.shares) for p in pos] == [
        ("037833100", 1000, 15),
        ("060505104", 500, 7),
    ]
    with pytest.raises(ProviderError):
        sec_13f.parse_infotable(b"<broken")


def test_parse_filings_and_index() -> None:
    payload = {
        "filings": {
            "recent": {
                "form": ["13F-HR", "4", "13F-HR/A", "13F-HR"],
                "accessionNumber": ["a-1", "b-2", "c-3", "d-4"],
                "filingDate": ["2025-05-15", "2025-05-01", "2025-06-01", "2012-02-14"],
                "reportDate": ["2025-03-31", "", "2025-03-31", "2011-12-31"],
                "acceptanceDateTime": ["2025-05-15T16:03:24.000Z", "", "", ""],
            },
            "files": [
                {"name": "CIK0001067983-submissions-001.json", "filingTo": "2019-01-01"},
                {"name": "CIK0001067983-submissions-002.json", "filingTo": "2008-01-01"},
            ],
        }
    }
    rows, older = sec_13f.parse_filings(payload)
    assert [r.accession for r in rows] == ["a-1", "c-3"]  # 2012 prima della tabella XML
    assert rows[0].accepted.hour == 16 and rows[0].period == date(2025, 3, 31)
    assert rows[1].accepted.hour == 0
    assert older == ["CIK0001067983-submissions-001.json"]
    with pytest.raises(ProviderError):
        sec_13f.parse_filings({})
    index = {
        "directory": {
            "item": [
                {"name": "primary_doc.xml", "size": "2193"},
                {"name": "infotable.xml", "size": "5563"},
                {"name": "0001172661-25-002315.txt", "size": "8983"},
            ]
        }
    }
    assert sec_13f.infotable_name(index) == "infotable.xml"
    other = {"directory": {"item": [{"name": "primary_doc.xml"}, {"name": "42.xml", "size": "9"}]}}
    assert sec_13f.infotable_name(other) == "42.xml"
    assert sec_13f.infotable_name({"directory": {"item": [{"name": "primary_doc.xml"}]}}) is None


def test_adapter_reads_filing() -> None:
    calls: list[str] = []

    def handler(req: httpx.Request) -> httpx.Response:
        calls.append(str(req.url))
        if "submissions/CIK" in str(req.url) and req.url.path.endswith("1067983.json"):
            return httpx.Response(
                200,
                json={
                    "filings": {
                        "recent": {
                            "form": ["13F-HR"],
                            "accessionNumber": ["0000950123-25-000001"],
                            "filingDate": ["2025-05-15"],
                            "reportDate": ["2025-03-31"],
                            "acceptanceDateTime": [""],
                        },
                        "files": [],
                    }
                },
            )
        if req.url.path.endswith("index.json"):
            return httpx.Response(
                200, json={"directory": {"item": [{"name": "it.xml", "size": "1"}]}}
            )
        return httpx.Response(200, content=INFOTABLE)

    client = SourceClient(
        "sec_13f", 1000, client=httpx.Client(transport=httpx.MockTransport(handler))
    )
    ad = sec_13f.Sec13fAdapter("test test@example.com", client)
    f = ad.filings("1067983")
    assert len(f) == 1 and ad.info.source_id == "sec_13f"
    assert len(ad.positions("1067983", f[0])) == 2
    assert calls[-1].endswith("/1067983/000095012325000001/it.xml")
    with pytest.raises(ValueError):
        sec_13f.Sec13fAdapter("senza contatto")


def test_openfigi() -> None:
    assert openfigi.yahoo_symbol("BRK/B") == "BRK-B"
    assert openfigi.pick_ticker([{"ticker": "AAPL", "securityType": "Common Stock"}]) == "AAPL"
    assert (
        openfigi.pick_ticker(
            [
                {"ticker": "ZZ", "securityType": "Option"},
                {"ticker": "BAC", "securityType": "Common Stock"},
            ]
        )
        == "BAC"
    )
    assert openfigi.pick_ticker([]) is None
    seen: list[Any] = []

    def handler(req: httpx.Request) -> httpx.Response:
        body = json.loads(req.content)
        seen.append(body)
        out = [
            {"data": [{"ticker": "T" + j["idValue"][:2], "securityType": "Common Stock"}]}
            if j["idValue"] != "000000000"
            else {"warning": "No identifier found."}
            for j in body
        ]
        return httpx.Response(200, json=out)

    client = SourceClient(
        "openfigi", 1000, client=httpx.Client(transport=httpx.MockTransport(handler))
    )
    ad = openfigi.OpenFigiAdapter(client)
    cusips = [f"{i:02d}0000000" for i in range(12)] + ["000000000"]
    res = ad.tickers(cusips)
    assert len(seen) == 2 and len(seen[0]) == 10 and seen[0][0]["exchCode"] == "US"
    assert res["010000000"] == "T01" and res["000000000"] is None

    def bad(req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"error": "x"})

    client2 = SourceClient(
        "openfigi", 1000, client=httpx.Client(transport=httpx.MockTransport(bad))
    )
    with pytest.raises(ProviderError):
        openfigi.OpenFigiAdapter(client2).tickers(["037833100"])


def ends(n: int) -> list[date]:
    out, y, m = [], 2020, 1
    for _ in range(n):
        out.append(date(y, m, 28))
        m += 1
        if m > 12:
            y, m = y + 1, 1
    return out


def test_copy_masters_uses_only_published_filings() -> None:
    ds = ends(12)
    tickers = [f"S{i:02d}" for i in range(30)]
    levels = {t: {d: 10.0 for d in ds} for t in tickers}
    a = {t: 1.0 / 12 for t in tickers[:12]}  # gestore A: 12 titoli, si tengono i primi 10
    b = {t: (0.5 if t == "S20" else 0.05) for t in tickers[20:30]}
    filings = {
        "A": [(date(2020, 2, 14), a)],
        "B": [(date(2020, 5, 15), b)],  # pubblicato a meta' maggio
    }
    w = copy_masters(ds, filings, levels)
    assert min(w) == date(2020, 2, 28)  # gennaio: nessun deposito noto
    assert set(w[date(2020, 2, 28)]) == set(tickers[:10])
    may = w[date(2020, 5, 28)]
    assert len(may) == 20 and "S20" in may and "S10" not in may
    assert sum(may.values()) == pytest.approx(1.0)
    assert date(2020, 4, 28) not in w  # lista invariata: nessuna operazione
    # 9 mesi dopo il deposito di A non conta piu'
    late = copy_masters(ends(24), filings, {t: {d: 10.0 for d in ends(24)} for t in tickers})
    assert set(late[max(late)]) == set(tickers[20:30])
    # senza prezzi quel giorno un titolo non si puo' scegliere
    no_price = {t: ({} if t == "S00" else v) for t, v in levels.items()}
    assert "S00" not in copy_masters(ds, filings, no_price)[date(2020, 2, 28)]


def data() -> am.MastersData:
    t0 = datetime(2026, 11, 14, 16, tzinfo=UTC)
    pos = [am.SavedPosition(cusip=f"C{i:08d}", name=f"N{i}", value=100 - i) for i in range(12)]
    return am.MastersData(
        managers=[
            am.SavedManager(
                cik="1",
                nome="Uno",
                persona="P",
                filings=[
                    am.SavedFiling(
                        accession="x",
                        filed=t0.date(),
                        accepted=t0,
                        period=date(2026, 9, 30),
                        total_value=2000,
                        positions=pos,
                    )
                ],
            ),
            am.SavedManager(cik="2", nome="Due", error="HTTP 500"),
        ],
        cusip_tickers={f"C{i:08d}": (f"T{i}" if i != 3 else None) for i in range(12)},
        price_status={f"T{i}": ("ok" if i != 5 else "senza_prezzi") for i in range(12)},
    )


def test_saved_data_to_strategy_and_today() -> None:
    d = data()
    f = am.filings_for_strategy(d)
    day, w = f["1"][0]
    assert day == date(2026, 11, 14) and "T3" not in w and "T5" not in w
    assert w["T0"] == pytest.approx(100 / 2000) and f["2"] == []
    picks = am.current_picks(d, date(2026, 12, 17))
    assert [x["ticker"] for x in picks["lista"]][:2] == ["T0", "T1"] and len(picks["lista"]) == 10
    assert picks["lista"][0]["gestori"] == ["Uno"]
    assert picks["gestori"][0]["ultimo_deposito"] == "2026-11-14"
    assert picks["gestori"][1]["errore"] == "HTTP 500"
    old = am.current_picks(d, date(2027, 12, 1))
    assert old["lista"] == [] and old["gestori"][0]["ultimo_deposito"] is None
    from iip.core.watchlist import load_watchlist

    wl = load_watchlist(CONFIG / "watchlist.json")
    ext = am.with_masters(wl, d)
    added = {i.id for i in ext.instruments} - {i.id for i in wl.instruments}
    assert "T5" not in added and "T1" in added and ext.instrument("T1").riferimento  # type: ignore[union-attr]
    cfg = am.load_config(CONFIG)
    assert len(cfg) >= 5 and all(c["cik"].isdigit() for c in cfg)


class FakeRepo:
    def __init__(self) -> None:
        self.runs: list[Any] = []
        self.bars: dict[str, tuple[date | None, date | None]] = {}

    def calc_runs(self, limit: int = 50, model_name: str | None = None) -> list[Any]:
        return list(reversed(self.runs))[:limit]

    def save_calc_run(
        self,
        model: str,
        version: str,
        params: Any,
        inputs: Any,
        output: Any,
        started: Any,
        finished: Any,
    ) -> int:
        self.runs.append(
            SimpleNamespace(id=len(self.runs) + 1, output=json.loads(json.dumps(output)))
        )
        return len(self.runs)

    def bar_date_range(self, instrument: str, source_id: str | None = None) -> Any:
        return self.bars.get(instrument, (None, None))


class FakeSec:
    def __init__(self) -> None:
        self.read = 0

    def filings(self, cik: str) -> list[sec_13f.Filing]:
        if cik == "2":
            raise ProviderError("sec_13f: HTTP 500")
        t = datetime(2026, 11, 14, 16, tzinfo=UTC)
        return [
            sec_13f.Filing(accession="a", form="13F-HR", filed=t.date(), period=None, accepted=t),
            sec_13f.Filing(accession="b", form="13F-HR/A", filed=t.date(), period=None, accepted=t),
        ]

    def positions(self, cik: str, filing: sec_13f.Filing) -> list[sec_13f.Position]:
        self.read += 1
        return sec_13f.parse_infotable(INFOTABLE)


class FakeFigi:
    def tickers(self, cusips: Any) -> dict[str, str | None]:
        return {"037833100": "AAPL", "060505104": None}


def test_downloader(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    (tmp_path / "maestri.json").write_text(
        json.dumps({"gestori": [{"cik": "1", "nome": "Uno"}, {"cik": "2", "nome": "Due"}]})
    )
    repo = FakeRepo()
    got: list[str] = []

    def fake_ingest(r: Any, item: Any, prices: Any, start: date, end: date, now: Any) -> Any:
        got.append(item.id)
        repo.bars[item.id] = (date(2012, 1, 3), end)
        return {}

    monkeypatch.setattr(jm, "ingest_prices", fake_ingest)
    sec = FakeSec()
    now = lambda: datetime(2026, 12, 17, 12, tzinfo=UTC)  # noqa: E731
    lines: list[str] = []
    out = jm.MastersDownloader(repo, sec, FakeFigi(), {}, now, lines.append).run(tmp_path)  # type: ignore[arg-type]
    assert got == ["AAPL"] and sec.read == 1  # la rettifica non si legge
    assert out["gestori"][1]["errore"] == "sec_13f: HTTP 500"
    assert out["cusip_senza_ticker"] == 1 and out["titoli_con_prezzi"] == 1
    assert "Uno" in jm.format_summary(out)
    saved = am.load_data(repo)  # type: ignore[arg-type]
    assert saved is not None and saved.price_status == {"AAPL": "ok"}
    # secondo lancio: niente da rileggere
    jm.MastersDownloader(repo, sec, FakeFigi(), {}, now, lines.append).run(tmp_path)  # type: ignore[arg-type]
    assert sec.read == 1
    ov = am.overview(repo, now())  # type: ignore[arg-type]
    assert ov["dati"] and ov["lista"][0]["ticker"] == "AAPL" and ov["cusip"]["con_ticker"] == 1
    assert am.overview(FakeRepo(), now())["dati"] is False  # type: ignore[arg-type]


def test_calibration_builds_masters_strategy() -> None:
    from iip.analysis.calibration import build_strategies, month_ends
    from iip.dal.historical_universe import HistoricalPlan

    today = date(2026, 12, 17)
    ext = [x.date() for x in month_ends(today, 3)]
    tickers = [f"S{i:02d}" for i in range(12)]
    series = {t: ([(d, 10.0 + i) for i, d in enumerate(ext)], "USD") for t in tickers}
    filings = {"A": [(ext[13], {t: 1 / 12 for t in tickers})]}
    out = build_strategies(
        HistoricalPlan(since=date(2010, 1, 1)), series, [], today, 2, [], filings
    )
    assert "maestri" in out and "nucleo_maestri" in out
    first = min(d for d, w in out["maestri"].items() if "SPY" not in w)
    assert first == ext[13] and len(out["maestri"][first]) == 10
    assert "maestri" not in build_strategies(
        HistoricalPlan(since=date(2010, 1, 1)), series, [], today, 2, []
    )
