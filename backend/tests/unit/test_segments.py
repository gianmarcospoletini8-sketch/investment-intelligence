# ruff: noqa: E501  (documento XBRL di prova su righe lunghe)
"""Crescita per segmento (ADR 0069): lettura XBRL, scelta dei bilanci, motore."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest

from iip.analysis.segments import to_read
from iip.dal.adapters import sec_segments as ss
from iip.engines.fundamentals import segments as seg

NOW = datetime(2026, 12, 12, 22, 0, tzinfo=UTC)

XML = b"""<?xml version="1.0" encoding="utf-8"?>
<xbrli:xbrl xmlns:xbrli="http://www.xbrl.org/2003/instance"
  xmlns:xbrldi="http://xbrl.org/2006/xbrldi"
  xmlns:us-gaap="http://fasb.org/us-gaap/2024"
  xmlns:aapl="http://www.apple.com/20240928"
  xmlns:iso4217="http://www.xbrl.org/2003/iso4217">
 <xbrli:context id="tot"><xbrli:entity><xbrli:identifier scheme="x">1</xbrli:identifier>
  </xbrli:entity><xbrli:period><xbrli:startDate>2023-10-01</xbrli:startDate>
  <xbrli:endDate>2024-09-28</xbrli:endDate></xbrli:period></xbrli:context>
 <xbrli:context id="am"><xbrli:entity><xbrli:identifier scheme="x">1</xbrli:identifier>
  <xbrli:segment><xbrldi:explicitMember dimension="us-gaap:StatementBusinessSegmentsAxis">aapl:AmericasSegmentMember</xbrldi:explicitMember></xbrli:segment>
  </xbrli:entity><xbrli:period><xbrli:startDate>2023-10-01</xbrli:startDate>
  <xbrli:endDate>2024-09-28</xbrli:endDate></xbrli:period></xbrli:context>
 <xbrli:context id="q"><xbrli:entity><xbrli:identifier scheme="x">1</xbrli:identifier>
  <xbrli:segment><xbrldi:explicitMember dimension="us-gaap:StatementBusinessSegmentsAxis">aapl:AmericasSegmentMember</xbrldi:explicitMember></xbrli:segment>
  </xbrli:entity><xbrli:period><xbrli:startDate>2024-07-01</xbrli:startDate>
  <xbrli:endDate>2024-09-28</xbrli:endDate></xbrli:period></xbrli:context>
 <xbrli:context id="two"><xbrli:entity><xbrli:identifier scheme="x">1</xbrli:identifier>
  <xbrli:segment><xbrldi:explicitMember dimension="us-gaap:StatementBusinessSegmentsAxis">aapl:AmericasSegmentMember</xbrldi:explicitMember>
  <xbrldi:explicitMember dimension="srt:ProductOrServiceAxis">us-gaap:ProductMember</xbrldi:explicitMember></xbrli:segment>
  </xbrli:entity><xbrli:period><xbrli:startDate>2023-10-01</xbrli:startDate>
  <xbrli:endDate>2024-09-28</xbrli:endDate></xbrli:period></xbrli:context>
 <xbrli:context id="ip"><xbrli:entity><xbrli:identifier scheme="x">1</xbrli:identifier>
  <xbrli:segment><xbrldi:explicitMember dimension="srt:ProductOrServiceAxis">aapl:IPhoneMember</xbrldi:explicitMember></xbrli:segment>
  </xbrli:entity><xbrli:period><xbrli:startDate>2023-10-01</xbrli:startDate>
  <xbrli:endDate>2024-09-28</xbrli:endDate></xbrli:period></xbrli:context>
 <xbrli:unit id="usd"><xbrli:measure>iso4217:USD</xbrli:measure></xbrli:unit>
 <us-gaap:RevenueFromContractWithCustomerExcludingAssessedTax contextRef="tot" unitRef="usd" decimals="-6">391035000000</us-gaap:RevenueFromContractWithCustomerExcludingAssessedTax>
 <us-gaap:RevenueFromContractWithCustomerExcludingAssessedTax contextRef="am" unitRef="usd" decimals="-6">167045000000</us-gaap:RevenueFromContractWithCustomerExcludingAssessedTax>
 <us-gaap:OperatingIncomeLoss contextRef="am" unitRef="usd" decimals="-6">67656000000</us-gaap:OperatingIncomeLoss>
 <us-gaap:RevenueFromContractWithCustomerExcludingAssessedTax contextRef="q" unitRef="usd" decimals="-6">41664000000</us-gaap:RevenueFromContractWithCustomerExcludingAssessedTax>
 <us-gaap:RevenueFromContractWithCustomerExcludingAssessedTax contextRef="two" unitRef="usd" decimals="-6">1</us-gaap:RevenueFromContractWithCustomerExcludingAssessedTax>
 <us-gaap:RevenueFromContractWithCustomerExcludingAssessedTax contextRef="ip" unitRef="usd" decimals="-6">201183000000</us-gaap:RevenueFromContractWithCustomerExcludingAssessedTax>
 <aapl:Revenues contextRef="ip" unitRef="usd">5</aapl:Revenues>
 <us-gaap:Revenues contextRef="ip" unitRef="usd">n/a</us-gaap:Revenues>
</xbrli:xbrl>
"""


def test_parse_instance() -> None:
    res = ss.parse_instance(XML, "CIK0000320193", "0000320193-24-000123", "10-K", NOW, False, NOW)
    got = {(f.axis, f.member, f.concept): f.value for f in res.facts}
    assert got == {
        ("us-gaap:StatementBusinessSegmentsAxis", "aapl:AmericasSegmentMember",
         "us-gaap:RevenueFromContractWithCustomerExcludingAssessedTax"): Decimal("167045000000"),
        ("us-gaap:StatementBusinessSegmentsAxis", "aapl:AmericasSegmentMember",
         "us-gaap:OperatingIncomeLoss"): Decimal("67656000000"),
        ("srt:ProductOrServiceAxis", "aapl:IPhoneMember",
         "us-gaap:RevenueFromContractWithCustomerExcludingAssessedTax"): Decimal("201183000000"),
    }  # fmt: skip
    assert all(f.currency == "USD" and f.period_end == date(2024, 9, 28) for f in res.facts)
    assert len(res.quarantined) == 1  # 'n/a' non e' un numero
    assert res.facts[0].provenance.source_ref == "10-K 0000320193-24-000123"


def test_bad_xml() -> None:
    with pytest.raises(ss.ProviderError):
        ss.parse_instance(b"<x", "S", "A", "10-K", NOW, False, NOW)


def filing(accn: str, filed: date, form: str = "10-K") -> dict[str, object]:
    return {"accession": accn, "form": form, "filed": filed, "report_date": None, "accepted": None}


def test_annual_filings_and_history() -> None:
    payload = {
        "filings": {
            "recent": {
                "accessionNumber": ["a", "b", "c", "d"],
                "form": ["10-K", "10-Q", "10-K/A", "20-F"],
                "filingDate": ["2024-11-01", "2024-08-01", "2024-02-01", "2023-11-01"],
                "reportDate": ["2024-09-28", "", "", "2023-09-30"],
                "acceptanceDateTime": ["2024-11-01T06:01:00.000Z", "", "", ""],
            }
        }
    }
    fs = ss.annual_filings(payload)
    assert [f["accession"] for f in fs] == ["a", "d"]
    when, est = ss.known_at(fs[0])
    assert not est and when.hour == 6
    years = [filing(str(y), date(y, 11, 1)) for y in range(2025, 2013, -1)]
    picked = ss.pick_for_history(years, date(2015, 12, 1))
    assert [f["accession"] for f in picked] == ["2025", "2022", "2019", "2016"]


def test_to_read() -> None:
    fs = [filing(str(y), date(y, 11, 1)) for y in range(2026, 2013, -1)]
    first = to_read(fs, set(), date(2026, 12, 1))
    assert [f["accession"] for f in first] == ["2026", "2023", "2020", "2017"]
    assert to_read(fs, {"2026", "2023", "2020", "2017"}, date(2026, 12, 1)) == []
    newer = [filing("2027", date(2027, 11, 1)), *fs]
    assert [f["accession"] for f in to_read(newer, {"2026"}, date(2027, 12, 1))] == ["2027"]


def test_instance_name() -> None:
    def idx(*names: str) -> dict[str, object]:
        return {"directory": {"item": [{"name": n} for n in names]}}

    assert ss.instance_name(idx("a.htm", "aapl-20240928_htm.xml", "a_cal.xml")) == (
        "aapl-20240928_htm.xml"
    )
    assert ss.instance_name(idx("aapl-20180929.xml", "aapl-20180929_lab.xml")) == (
        "aapl-20180929.xml"
    )
    assert ss.instance_name(idx("a.htm", "FilingSummary.xml")) is None


@dataclass(frozen=True)
class R:
    axis: str
    member: str
    concept: str
    period_end: date
    value: Decimal
    currency: str
    known_at: datetime


REV = "us-gaap:Revenues"
OP = "us-gaap:OperatingIncomeLoss"
AX = "us-gaap:StatementBusinessSegmentsAxis"


def r(member: str, year: int, value: float, concept: str = REV, known: int = 2025) -> R:
    return R(AX, member, concept, date(year, 12, 31), Decimal(str(value)), "USD",
             datetime(known, 2, 1, tzinfo=UTC))  # fmt: skip


def test_label() -> None:
    assert seg.label_of("aapl:GreaterChinaSegmentMember") == "Greater China"
    assert seg.label_of("msft:IntelligentCloudMember") == "Intelligent Cloud"
    assert seg.label_of("x:USMember") == "US"


def test_analyse() -> None:
    rows = [
        *[r("x:CloudMember", y, v) for y, v in ((2019, 10), (2021, 16), (2023, 30), (2024, 40))],
        *[r("x:LegacyMember", y, v) for y, v in ((2019, 60), (2021, 55), (2023, 50), (2024, 48))],
        r("x:CloudMember", 2024, 12, OP),
        r("x:IntersegmentEliminationMember", 2024, -5),
        r("x:LegacyMember", 2023, 51, known=2024),  # vecchio deposito: vale quello del 2025
        R("other:Axis", "x:A", REV, date(2024, 12, 31), Decimal(1), "USD", NOW),
    ]
    out = seg.analyse(rows)
    (ax,) = out["assi"]
    assert ax["asse"] == "segmenti" and ax["concetto_utile"] == OP and ax["valuta"] == "USD"
    names = [m["nome"] for m in ax["membri"]]
    assert names == ["Legacy", "Cloud"]  # eliminazioni escluse, ordinati per ricavi
    cloud = ax["membri"][1]
    assert cloud["peso"] == pytest.approx(40 / 88)
    assert cloud["crescita_ultimo_anno"] == pytest.approx(40 / 30 - 1)
    assert cloud["crescita_media_annua"] == pytest.approx((40 / 10) ** (1 / 5) - 1)
    assert cloud["margine_operativo"] == pytest.approx(12 / 40)
    assert ax["membri"][0]["ricavi"]["2023-12-31"] == 50
    assert ax["piu_veloce"] == "Cloud" and ax["in_calo"] == ["Legacy"]
    assert seg.analyse([])["assi"] == []
