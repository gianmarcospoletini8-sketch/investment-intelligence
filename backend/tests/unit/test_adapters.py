from datetime import UTC, date, datetime
from decimal import Decimal

import httpx
import pytest
import respx

from iip.core.periods import PeriodType
from iip.core.provenance import Nature
from iip.core.units import UnitKind
from iip.dal.adapters import ecb_fx, eodhd, fred, sec_edgar, tiingo
from iip.dal.contracts import FundamentalsProvider, ProviderError
from iip.dal.http import SourceClient
from iip.dal.models import CorporateActionKind, PriceAdjustment
from tests.conftest import FIXED_NOW, FIXTURES, load_json


def fast_client(source_id: str, **kw: object) -> SourceClient:
    return SourceClient(source_id, 1000.0, sleep=lambda _: None, **kw)  # type: ignore[arg-type]


class TestSecEdgar:
    def test_parse(self, clock: object) -> None:
        res = sec_edgar.parse_company_facts(load_json("sec_companyfacts_example.json"), clock)  # type: ignore[arg-type]
        assert len(res.facts) == 7
        # Il 10-K/A senza data di deposito non e' utilizzabile: in quarantena, non scartato.
        assert len(res.quarantined) == 1
        assert "filed" in res.quarantined[0].reason
        rev = [f for f in res.facts if f.metric == "us-gaap:Revenues"]
        fy23 = [f for f in rev if f.period.end == date(2023, 12, 31)]
        assert sorted(f.value for f in fy23) == [Decimal(1000000), Decimal(1010000)]
        q3 = next(f for f in rev if f.period.type is PeriodType.QUARTER)
        assert q3.provenance.source_ref == "10-Q 0000000001-24-000009"
        assets = next(f for f in res.facts if f.metric == "us-gaap:Assets")
        assert assets.period.type is PeriodType.INSTANT
        assert assets.unit.currency == "USD"
        eps = next(f for f in res.facts if f.metric == "us-gaap:EarningsPerShareDiluted")
        assert eps.unit.kind is UnitKind.MONEY_PER_SHARE
        assert all(f.subject == "CIK0000000001" for f in res.facts)
        assert all(f.provenance.nature is Nature.OFFICIAL for f in res.facts)

    def test_known_at_is_day_after_filing(self, clock: object) -> None:
        res = sec_edgar.parse_company_facts(load_json("sec_companyfacts_example.json"), clock)  # type: ignore[arg-type]
        f = next(f for f in res.facts if f.provenance.source_ref == "10-K 0000000001-24-000001")
        assert f.provenance.known_at.date() == date(2024, 2, 2)

    def test_user_agent_requires_contact(self) -> None:
        with pytest.raises(ValueError):
            sec_edgar.SecEdgarAdapter(user_agent="anonimo")

    def test_normalize_cik(self) -> None:
        assert sec_edgar.normalize_cik("CIK0000320193") == 320193
        with pytest.raises(ValueError):
            sec_edgar.normalize_cik("AAPL")

    @respx.mock
    def test_http_and_contract(self, clock: object) -> None:
        respx.get("https://data.sec.gov/api/xbrl/companyfacts/CIK0000000001.json").mock(
            return_value=httpx.Response(200, json=load_json("sec_companyfacts_example.json"))
        )
        a = sec_edgar.SecEdgarAdapter(
            "test test@example.com",
            client=fast_client("sec_edgar"),
            clock=clock,  # type: ignore[arg-type]
        )
        assert isinstance(a, FundamentalsProvider)
        assert len(a.company_facts("1").facts) == 7

    @respx.mock
    def test_unexpected_format_is_provider_error(self) -> None:
        respx.get("https://data.sec.gov/api/xbrl/companyfacts/CIK0000000001.json").mock(
            return_value=httpx.Response(200, json={"oops": 1})
        )
        a = sec_edgar.SecEdgarAdapter("t t@example.com", client=fast_client("sec_edgar"))
        with pytest.raises(ProviderError, match="formato"):
            a.company_facts("1")


class TestFred:
    def test_parse_vintages(self, clock: object) -> None:
        meta = load_json("fred_series_example.json")["seriess"][0]
        res = fred.parse_observations(
            "EXAMPLEGDP",
            meta,
            load_json("fred_observations_example.json"),
            clock,  # type: ignore[arg-type]
        )
        assert res.missing == 1
        assert len(res.quarantined) == 1
        q1 = [f for f in res.facts if f.period.start == date(2024, 1, 1)]
        assert [f.value for f in q1] == [Decimal("100.0"), Decimal("101.5")]  # due vintage
        assert q1[0].unit.scale == 1e9 and q1[0].unit.currency == "USD"
        assert q1[0].period.end == date(2024, 3, 31)

    @respx.mock
    def test_http(self, clock: object) -> None:
        respx.get("https://api.stlouisfed.org/fred/series").mock(
            return_value=httpx.Response(200, json=load_json("fred_series_example.json"))
        )
        obs = respx.get("https://api.stlouisfed.org/fred/series/observations").mock(
            return_value=httpx.Response(200, json=load_json("fred_observations_example.json"))
        )
        a = fred.FredAdapter("k", client=fast_client("fred"), clock=clock)  # type: ignore[arg-type]
        assert len(a.series("EXAMPLEGDP").facts) == 3
        assert obs.calls.last.request.url.params["realtime_start"] == "1776-07-04"

    @respx.mock
    def test_missing_series(self) -> None:
        respx.get("https://api.stlouisfed.org/fred/series").mock(
            return_value=httpx.Response(200, json={"seriess": []})
        )
        with pytest.raises(ProviderError):
            fred.FredAdapter("k", client=fast_client("fred")).series("NOPE")

    @respx.mock
    def test_daily_series_falls_back_without_vintages(self) -> None:
        # ALFRED rifiuta tutte le versioni di una serie giornaliera come DGS10 (HTTP 400):
        # si ripiega sui valori attuali, con known_at = giorno dopo l'osservazione (stima).
        meta = {
            "seriess": [{"id": "DGS10", "frequency_short": "D", "units": "Percent", "title": "10Y"}]
        }
        respx.get("https://api.stlouisfed.org/fred/series").mock(
            return_value=httpx.Response(200, json=meta)
        )
        current = {
            "observations": [
                {"date": "2026-12-03", "realtime_start": "2026-12-06", "value": "4.10"},
                {"date": "2026-12-04", "realtime_start": "2026-12-06", "value": "4.15"},
            ]
        }
        obs = respx.get("https://api.stlouisfed.org/fred/series/observations").mock(
            side_effect=[httpx.Response(400), httpx.Response(200, json=current)]
        )
        clock = lambda: datetime(2026, 12, 6, 20, 0, tzinfo=UTC)  # noqa: E731
        res = fred.FredAdapter("k", client=fast_client("fred"), clock=clock).series("DGS10")
        assert obs.call_count == 2
        assert "realtime_start" not in obs.calls.last.request.url.params
        assert [f.value for f in res.facts] == [Decimal("4.10"), Decimal("4.15")]
        first = res.facts[0].provenance
        assert first.known_at_is_estimated
        assert first.known_at.astimezone(UTC) == datetime(2026, 12, 4, 5, 0, tzinfo=UTC)

    @respx.mock
    def test_other_errors_are_not_hidden(self) -> None:
        respx.get("https://api.stlouisfed.org/fred/series").mock(
            return_value=httpx.Response(200, json=load_json("fred_series_example.json"))
        )
        respx.get("https://api.stlouisfed.org/fred/series/observations").mock(
            return_value=httpx.Response(403)
        )
        with pytest.raises(ProviderError, match="403"):
            fred.FredAdapter("k", client=fast_client("fred")).series("EXAMPLEGDP")


class TestEcbFx:
    def test_parse(self, clock: object) -> None:
        text = (FIXTURES / "ecb_exr_example.csv").read_text()
        res = ecb_fx.parse_csv(text, "USD", clock)  # type: ignore[arg-type]
        assert [f.value for f in res.facts] == [Decimal("1.1000"), Decimal("1.1050")]
        assert res.missing == 1 and len(res.quarantined) == 1
        f = res.facts[0]
        assert f.subject == "FX:EUR/USD" and f.unit.kind is UnitKind.FX_RATE
        assert f.provenance.known_at.astimezone(UTC) == datetime(2026, 11, 30, 15, 0, tzinfo=UTC)

    def test_bad_header(self) -> None:
        with pytest.raises(ProviderError, match="colonne"):
            ecb_fx.parse_csv("A,B\n1,2\n", "USD")

    def test_empty_body_means_no_data(self) -> None:
        # Nel fine settimana la BCE risponde senza righe: non e' un errore.
        res = ecb_fx.parse_csv("", "USD")
        assert res.facts == [] and res.missing == 0

    @respx.mock
    def test_404_means_no_data(self) -> None:
        respx.get(url__startswith="https://data-api.ecb.europa.eu/").mock(
            return_value=httpx.Response(404, text="No results found.")
        )
        a = ecb_fx.EcbFxAdapter(client=fast_client("ecb_exr"))
        assert a.rates("USD", date(2026, 12, 5), date(2026, 12, 6)).facts == []

    def test_rejects_eur_quote(self) -> None:
        with pytest.raises(ValueError):
            ecb_fx.EcbFxAdapter().rates("EUR", date(2026, 1, 1), date(2026, 1, 2))


class TestTiingo:
    def test_parse(self, clock: object) -> None:
        res = tiingo.parse_prices("EXMPL", load_json("tiingo_prices_example.json"), "USD", clock)  # type: ignore[arg-type]
        assert len(res.bars) == 3 and len(res.quarantined) == 1
        assert res.bars[0].close == Decimal("200.0")  # non rettificato
        kinds = {(a.kind, a.value) for a in res.actions}
        assert kinds == {
            (CorporateActionKind.SPLIT, Decimal("2.0")),
            (CorporateActionKind.CASH_DIVIDEND, Decimal("0.5")),
        }
        assert all(b.provenance.nature is Nature.OBSERVED for b in res.bars)

    @respx.mock
    def test_auth_header(self, clock: object) -> None:
        route = respx.get("https://api.tiingo.com/tiingo/daily/exmpl/prices").mock(
            return_value=httpx.Response(200, json=load_json("tiingo_prices_example.json"))
        )
        a = tiingo.TiingoAdapter(
            "secret",
            client=fast_client("tiingo", headers={"Authorization": "Token secret"}),
            clock=clock,  # type: ignore[arg-type]
        )
        a.daily_bars("EXMPL", date(2026, 11, 1), date(2026, 12, 2))
        assert route.calls.last.request.headers["Authorization"] == "Token secret"

    @respx.mock
    def test_meta_of_delisted_ticker(self, clock: object) -> None:
        respx.get("https://api.tiingo.com/tiingo/daily/dead").mock(
            return_value=httpx.Response(
                200,
                json={
                    "ticker": "DEAD",
                    "name": "Dead Corp",
                    "startDate": "1990-01-02",
                    "endDate": "2015-07-10",
                },
            )
        )
        respx.get("https://api.tiingo.com/tiingo/daily/zzzz").mock(
            return_value=httpx.Response(404, json={"detail": "Not found."})
        )
        a = tiingo.TiingoAdapter("secret", client=fast_client("tiingo"), clock=clock)  # type: ignore[arg-type]
        meta = a.meta("DEAD")
        assert meta is not None and meta["name"] == "Dead Corp"
        assert meta["endDate"] == "2015-07-10"
        assert a.meta("ZZZZ") is None


class TestEodhd:
    def test_parse_raw_close(self, clock: object) -> None:
        rows = load_json("eodhd_prices_example.json")
        res = eodhd.parse_prices("SAP", "SAP.XETRA", rows, "EUR", clock)  # type: ignore[arg-type]
        assert len(res.bars) == 2 and len(res.quarantined) == 1  # riga senza 'close'
        b = res.bars[0]
        assert b.close == Decimal("101.0")  # 'close' come scambiato, non 'adjusted_close'
        assert b.adjustment is PriceAdjustment.RAW and b.currency == "EUR"
        assert b.instrument == "SAP" and b.provenance.source_ref == "SAP.XETRA 2026-11-02"

    @respx.mock
    def test_free_plan_asks_one_year_at_most(self, clock: object) -> None:
        route = respx.get("https://eodhd.com/api/eod/SAP.XETRA").mock(
            return_value=httpx.Response(200, json=load_json("eodhd_prices_example.json"))
        )
        a = eodhd.EodhdAdapter("secret", client=fast_client("eodhd"), clock=clock)  # type: ignore[arg-type]
        res = a.daily_bars("SAP.XETRA", date(2021, 12, 1), date(2026, 12, 2), instrument="SAP")
        params = route.calls.last.request.url.params
        assert params["from"] == "2025-12-02" and params["to"] == "2026-12-02"
        assert params["api_token"] == "secret" and params["fmt"] == "json"  # noqa: S105
        assert len(res.bars) == 2

    def test_requires_key(self) -> None:
        with pytest.raises(ValueError):
            eodhd.EodhdAdapter("")


class TestHttpClient:
    @respx.mock
    def test_retries_then_succeeds(self) -> None:
        route = respx.get("https://example.test/x").mock(
            side_effect=[httpx.Response(503), httpx.Response(200, json={})]
        )
        waits: list[float] = []
        c = SourceClient("t", 1000.0, sleep=waits.append)
        assert c.get("https://example.test/x").status_code == 200
        assert route.call_count == 2 and waits == [2.0]

    @respx.mock
    def test_client_error_not_retried(self) -> None:
        route = respx.get("https://example.test/x").mock(return_value=httpx.Response(404))
        with pytest.raises(ProviderError, match="404"):
            SourceClient("t", 1000.0, sleep=lambda _: None).get("https://example.test/x")
        assert route.call_count == 1

    @respx.mock
    def test_gives_up(self) -> None:
        respx.get("https://example.test/x").mock(return_value=httpx.Response(429))
        with pytest.raises(ProviderError, match="fallita"):
            SourceClient("t", 1000.0, sleep=lambda _: None).get("https://example.test/x")


def test_fixed_now_is_after_all_fixture_dates() -> None:
    assert FIXED_NOW.year == 2026
