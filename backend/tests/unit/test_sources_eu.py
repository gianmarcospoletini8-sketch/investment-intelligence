from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import httpx
import pandas as pd
import pytest
import respx

from iip.core.periods import PeriodType
from iip.core.provenance import Nature, Provenance
from iip.core.units import UnitKind
from iip.dal.adapters import esef, esma_firds, sec_listings, stooq, yahoo
from iip.dal.contracts import PriceProvider, ProviderError
from iip.dal.http import SourceClient
from iip.dal.models import CorporateActionKind, PriceAdjustment
from iip.dal.universe import ListingEvent, ListingEventType, diff_snapshots, universe_as_of
from tests.conftest import FIXED_NOW, FIXTURES, load_json


def fast_client(source_id: str) -> SourceClient:
    return SourceClient(source_id, 1000.0, sleep=lambda _: None)


class TestStooq:
    def test_parse(self, clock: object) -> None:
        text = (FIXTURES / "stooq_example.csv").read_text()
        res = stooq.parse_csv(text, "ISIN:XX0000000001@XMIL", "EUR", clock)  # type: ignore[arg-type]
        assert [b.close for b in res.bars] == [Decimal("10.2"), Decimal("10.1")]
        assert res.bars[1].volume is None
        assert len(res.quarantined) == 1
        assert all(b.adjustment is PriceAdjustment.UNKNOWN for b in res.bars)

    @pytest.mark.parametrize("body", ["<html>Access denied</html>", "Access denied"])
    def test_html_is_provider_error(self, body: str) -> None:
        with pytest.raises(ProviderError, match="HTML"):
            stooq.parse_csv(body, "X", "EUR")

    def test_no_data(self) -> None:
        assert stooq.parse_csv("No data", "X", "EUR").bars == []

    def test_currency_from_suffix(self) -> None:
        assert stooq.currency_for("eni.it") == "EUR"
        assert stooq.currency_for("aapl.us") == "USD"
        with pytest.raises(ValueError):
            stooq.currency_for("vod.uk")

    @respx.mock
    def test_http_sends_key(self, clock: object) -> None:
        route = respx.get("https://stooq.com/q/d/l/").mock(
            return_value=httpx.Response(200, text=(FIXTURES / "stooq_example.csv").read_text())
        )
        a = stooq.StooqAdapter("k", client=fast_client("stooq"), clock=clock)  # type: ignore[arg-type]
        assert isinstance(a, PriceProvider)
        a.daily_bars("eni.it", date(2026, 12, 1), date(2026, 12, 3), instrument="ENI")
        params = route.calls.last.request.url.params
        assert params["apikey"] == "k" and params["d1"] == "20261201" and params["s"] == "eni.it"


def yahoo_frame() -> pd.DataFrame:
    idx = pd.DatetimeIndex(
        [pd.Timestamp("2026-12-01", tz="Europe/Rome"), pd.Timestamp("2026-12-02", tz="Europe/Rome")]
    )
    return pd.DataFrame(
        {
            "Open": [10.0, 10.2],
            "High": [10.5, 10.4],
            "Low": [9.8, 10.0],
            "Close": [10.2, 10.1],
            "Adj Close": [10.0, 10.1],
            "Volume": [1000, 1200],
            "Dividends": [0.0, 0.25],
            "Stock Splits": [0.0, 0.0],
        },
        index=idx,
    )


class TestYahoo:
    def test_parse(self, clock: object) -> None:
        res = yahoo.parse_history(yahoo_frame(), {"currency": "EUR"}, "ENI", clock)  # type: ignore[arg-type]
        assert [b.trade_date for b in res.bars] == [date(2026, 12, 1), date(2026, 12, 2)]
        assert all(b.adjustment is PriceAdjustment.SPLIT for b in res.bars)
        assert [(a.kind, a.value) for a in res.actions] == [
            (CorporateActionKind.CASH_DIVIDEND, Decimal("0.25"))
        ]

    def test_pence_rejected(self) -> None:
        with pytest.raises(ProviderError, match="valuta"):
            yahoo.parse_history(yahoo_frame(), {"currency": "GBp"}, "X")

    def test_adapter_uses_injected_history(self, clock: object) -> None:
        calls = []

        def fake(symbol: str, start: date, end: date) -> tuple[pd.DataFrame, dict[str, str]]:
            calls.append((symbol, start, end))
            return yahoo_frame(), {"currency": "EUR"}

        a = yahoo.YahooAdapter(history_fn=fake, clock=clock)  # type: ignore[arg-type]
        res = a.daily_bars("ENI.MI", date(2026, 12, 1), date(2026, 12, 2), instrument="ENI")
        assert calls == [("ENI.MI", date(2026, 12, 1), date(2026, 12, 3))]  # fine esclusiva
        assert res.bars[0].instrument == "ENI"


class TestEsef:
    def test_parse(self, clock: object) -> None:
        known = datetime(2025, 4, 30, tzinfo=UTC)
        res = esef.parse_xbrl_json(load_json("esef_example.json"), known, True, "fxo-1", clock)  # type: ignore[arg-type]
        by_metric = {(f.metric, f.period.end): f for f in res.facts}
        assert len(res.facts) == 4
        rev24 = by_metric[("ifrs-full:Revenue", date(2024, 12, 31))]
        assert rev24.value == Decimal(5000000)
        assert rev24.period.type is PeriodType.YEAR and rev24.period.start == date(2024, 1, 1)
        assert rev24.subject == "LEI:EXAMPLE0000000000LEI"
        assert rev24.provenance.known_at_is_estimated is True
        assets = by_metric[("ifrs-full:Assets", date(2024, 12, 31))]
        assert assets.period.type is PeriodType.INSTANT
        eps = by_metric[("ifrs-full:BasicEarningsLossPerShare", date(2024, 12, 31))]
        assert eps.unit.kind is UnitKind.MONEY_PER_SHARE and eps.unit.currency == "EUR"
        reasons = sorted(q.reason for q in res.quarantined)
        assert len(reasons) == 3  # entita' non LEI + due valori discordanti di ProfitLoss
        assert sum("discordanti" in r for r in reasons) == 2

    def test_entity_prefix_from_namespaces(self, clock: object) -> None:
        # formato reale OIM: QName con prefisso dichiarato in documentInfo.namespaces
        doc = {
            "documentInfo": {"namespaces": {"scheme": "http://standards.iso.org/iso/17442"}},
            "facts": {
                "f1": {
                    "value": "100",
                    "dimensions": {
                        "concept": "ifrs-full:Revenue",
                        "entity": "scheme:BUCRF72VH5RBN7X3VL35",  # come nei depositi di ENI
                        "period": "2024-01-01T00:00:00/2025-01-01T00:00:00",
                        "unit": "iso4217:EUR",
                    },
                }
            },
        }
        known = datetime(2025, 4, 30, tzinfo=UTC)
        res = esef.parse_xbrl_json(doc, known, False, "fxo-2", clock)  # type: ignore[arg-type]
        assert not res.quarantined
        assert res.facts[0].subject == "LEI:BUCRF72VH5RBN7X3VL35"
        with pytest.raises(ValueError):
            esef.lei_from_entity("scheme:BUCRF72VH5RBN7X3VL35")  # prefisso non dichiarato

    def test_filing_dates(self) -> None:
        assert esef._filing_dates({"published": "2025-04-01T10:00:00Z"})[1] is False
        known, est = esef._filing_dates({"date_added": "2025-05-01"})
        assert est is True and known == datetime(2025, 5, 1, tzinfo=UTC)
        with pytest.raises(ProviderError):
            esef._filing_dates({})

    @respx.mock
    def test_company_facts(self, clock: object) -> None:
        index = respx.get("https://filings.xbrl.org/api/filings").mock(
            return_value=httpx.Response(
                200,
                json={
                    "data": [
                        {
                            "id": "1",
                            "attributes": {
                                "json_url": "/x/report.json",
                                "fxo_id": "fxo-1",
                                "date_added": "2025-05-01",
                            },
                        },
                        {"id": "2", "attributes": {"json_url": None, "date_added": "2025-05-02"}},
                    ]
                },
            )
        )
        respx.get("https://filings.xbrl.org/x/report.json").mock(
            return_value=httpx.Response(200, json=load_json("esef_example.json"))
        )
        res = esef.EsefAdapter(client=fast_client("xbrl_filings"), clock=clock).company_facts(  # type: ignore[arg-type]
            "LEI:EXAMPLE0000000000LEI"
        )
        assert len(res.facts) == 4 and res.missing == 1
        assert "entity.identifier" in index.calls.last.request.url.params["filter"]


class TestFirds:
    def test_parse_zip(self) -> None:
        content = (FIXTURES / "FULINS_E_20261205_01of01.zip").read_bytes()
        recs = list(esma_firds.records_from_zip(content))
        assert [r.isin for r in recs] == ["XX0000000001", "XX0000000002", "XX0000000003"]
        assert recs[0].mic == "XMIL" and recs[0].first_trade_date == date(2010, 5, 4)
        assert recs[1].termination_date == date(2026, 6, 30)
        assert [r.is_share for r in recs] == [True, True, False]

    def test_events(self, clock: object) -> None:
        content = (FIXTURES / "FULINS_E_20261205_01of01.zip").read_bytes()
        events = esma_firds.events_from_records(
            list(esma_firds.records_from_zip(content)),
            date(2026, 12, 5),
            "FULINS_E_x",
            clock,  # type: ignore[arg-type]
        )
        kinds = [(e.instrument, e.event_type) for e in events]
        assert kinds == [
            ("ISIN:XX0000000001", ListingEventType.LISTED),
            ("ISIN:XX0000000002", ListingEventType.LISTED),
            ("ISIN:XX0000000002", ListingEventType.DELISTED),
        ]  # l'obbligazione e' esclusa
        assert all(e.provenance.nature is Nature.OFFICIAL for e in events)

    def test_bad_zip(self) -> None:
        with pytest.raises(ProviderError):
            list(esma_firds.records_from_zip(b"not a zip"))

    def test_published_from_name(self) -> None:
        assert esma_firds.published_from_name("FULINS_E_20241207_01of02.zip") == date(2024, 12, 7)

    @respx.mock
    def test_list_files(self) -> None:
        respx.get(esma_firds.SOLR).mock(
            return_value=httpx.Response(
                200,
                json={
                    "response": {
                        "docs": [
                            {
                                "file_type": "FULINS",
                                "file_name": "FULINS_E_20261205_01of01.zip",
                                "download_link": "https://example.test/f.zip",
                            },
                            {
                                "file_type": "DLTINS",
                                "file_name": "DLTINS_20261205_01of01.zip",
                                "download_link": "https://example.test/d.zip",
                            },
                        ]
                    }
                },
            )
        )
        respx.get("https://example.test/f.zip").mock(
            return_value=httpx.Response(
                200, content=(FIXTURES / "FULINS_E_20261205_01of01.zip").read_bytes()
            )
        )
        a = esma_firds.FirdsAdapter(client=fast_client("esma_firds"))
        assert len(a.equity_listing_events(date(2026, 12, 5))) == 3


class TestSecListings:
    def test_snapshot(self) -> None:
        keys, tickers = sec_listings.parse_tickers(load_json("sec_tickers_example.json"))
        assert keys == {("CIK0000000001", "Nasdaq"), ("CIK0000000002", "NYSE")}
        assert tickers[("CIK0000000002", "NYSE")] == "SMPL"

    def test_bad_format(self) -> None:
        with pytest.raises(ProviderError):
            sec_listings.parse_tickers({"oops": []})

    def test_delistings(self, clock: object) -> None:
        ev = sec_listings.delisting_events(load_json("sec_submissions_example.json"), clock)  # type: ignore[arg-type]
        assert [(e.instrument, e.venue, e.event_date) for e in ev] == [
            ("CIK0000000002", "NYSE", date(2026, 10, 15))
        ]
        assert ev[0].provenance.source_ref == "25-NSE 0000000002-26-000003"


def prov(known: datetime, estimated: bool = False) -> Provenance:
    return Provenance(
        source_id="s",
        nature=Nature.OFFICIAL,
        known_at=known,
        known_at_is_estimated=estimated,
        retrieved_at=FIXED_NOW,
    )


def ev(inst: str, kind: ListingEventType, d: date, known: date | None = None) -> ListingEvent:
    k = datetime.combine(known or d, datetime.min.time(), tzinfo=UTC) + timedelta(days=1)
    return ListingEvent(
        instrument=inst, venue="V", event_type=kind, event_date=d, provenance=prov(k)
    )


class TestUniverse:
    """Prevenzione del survivorship bias."""

    def test_delisted_company_is_in_past_universe(self) -> None:
        events = [
            ev("A", ListingEventType.LISTED, date(2010, 1, 4)),
            ev("B", ListingEventType.LISTED, date(2012, 1, 4)),
            ev("B", ListingEventType.DELISTED, date(2020, 3, 1)),
        ]
        t2019 = datetime(2019, 6, 1, tzinfo=UTC)
        t2021 = datetime(2021, 6, 1, tzinfo=UTC)
        assert universe_as_of(events, t2019) == {("A", "V"), ("B", "V")}
        assert universe_as_of(events, t2021) == {("A", "V")}

    def test_future_listing_and_late_knowledge_invisible(self) -> None:
        events = [
            ev("A", ListingEventType.LISTED, date(2010, 1, 4)),
            ev("C", ListingEventType.LISTED, date(2022, 1, 4)),
            # delisting del 2018 scoperto solo nel 2024: nel 2019 non si sapeva
            ev("A", ListingEventType.DELISTED, date(2018, 1, 1), known=date(2024, 1, 1)),
        ]
        assert universe_as_of(events, datetime(2019, 1, 1, tzinfo=UTC)) == {("A", "V")}
        assert universe_as_of(events, datetime(2025, 1, 1, tzinfo=UTC)) == {("C", "V")}

    def test_snapshots(self) -> None:
        p = prov(FIXED_NOW - timedelta(days=1))
        events = diff_snapshots(
            {("A", "V"), ("B", "V")}, {("A", "V"), ("C", "V")}, date(2026, 12, 5), p
        )
        got = {(e.instrument, e.event_type) for e in events}
        assert got == {("C", ListingEventType.SEEN), ("B", ListingEventType.MISSING)}
        missing = next(e for e in events if e.event_type is ListingEventType.MISSING)
        assert missing.provenance.known_at_is_estimated is True

    def test_official_beats_snapshot_on_same_day(self) -> None:
        d = date(2026, 10, 15)
        events = [ev("B", ListingEventType.SEEN, d), ev("B", ListingEventType.DELISTED, d)]
        assert universe_as_of(events, datetime(2026, 11, 1, tzinfo=UTC)) == set()
