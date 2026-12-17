# ruff: noqa: E501  (documento XBRL di prova su righe lunghe)
"""Compensi contro risultati (ADR 0074): lettura XBRL ecd, scelta delle deleghe, motore."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest

from iip.analysis.pay import to_read
from iip.dal.adapters import sec_pay as sp
from iip.dal.contracts import ProviderError
from iip.engines.fundamentals import pay

NOW = datetime(2026, 12, 12, 22, 0, tzinfo=UTC)


def ctx(cid: str, year: int, member: str | None = None) -> str:
    seg = (
        f'<xbrli:segment><xbrldi:explicitMember dimension="ecd:IndividualAxis">{member}</xbrldi:explicitMember></xbrli:segment>'
        if member
        else ""
    )
    return (
        f'<xbrli:context id="{cid}"><xbrli:entity><xbrli:identifier scheme="x">1</xbrli:identifier>{seg}'
        f"</xbrli:entity><xbrli:period><xbrli:startDate>{year}-01-01</xbrli:startDate>"
        f"<xbrli:endDate>{year}-12-31</xbrli:endDate></xbrli:period></xbrli:context>"
    )


XML = f"""<?xml version="1.0" encoding="utf-8"?>
<xbrli:xbrl xmlns:xbrli="http://www.xbrl.org/2003/instance"
  xmlns:xbrldi="http://xbrl.org/2006/xbrldi"
  xmlns:ecd="http://xbrl.sec.gov/ecd/2024"
  xmlns:us-gaap="http://fasb.org/us-gaap/2024"
  xmlns:dei="http://xbrl.sec.gov/dei/2024">
 {ctx("c23", 2023)}{ctx("c24", 2024)}{ctx("p24", 2024, "x:SmithMember")}
 <ecd:PeoTotalCompAmt contextRef="c23" unitRef="usd" decimals="0">10000000</ecd:PeoTotalCompAmt>
 <ecd:PeoTotalCompAmt contextRef="c24" unitRef="usd" decimals="0">12000000</ecd:PeoTotalCompAmt>
 <ecd:PeoTotalCompAmt contextRef="p24" unitRef="usd" decimals="0">99</ecd:PeoTotalCompAmt>
 <ecd:PeoActuallyPaidCompAmt contextRef="c24" unitRef="usd" decimals="0">15000000</ecd:PeoActuallyPaidCompAmt>
 <ecd:TotalShareholderRtnAmt contextRef="c24" unitRef="usd" decimals="2">130.5</ecd:TotalShareholderRtnAmt>
 <ecd:TotalShareholderRtnAmt contextRef="c24" unitRef="usd" decimals="2">999</ecd:TotalShareholderRtnAmt>
 <us-gaap:NetIncomeLoss contextRef="c24" unitRef="usd" decimals="-6">5000000000</us-gaap:NetIncomeLoss>
 <us-gaap:Revenues contextRef="c24" unitRef="usd" decimals="-6">7</us-gaap:Revenues>
 <dei:NetIncomeLoss contextRef="c24">1</dei:NetIncomeLoss>
 <ecd:PeoName contextRef="c24">Jane Smith</ecd:PeoName>
 <ecd:PeerGroupTotalShareholderRtnAmt contextRef="c24" unitRef="usd">n/a</ecd:PeerGroupTotalShareholderRtnAmt>
</xbrli:xbrl>""".encode()


def test_parse_pay() -> None:
    res = sp.parse_pay(XML, "CIK1", "0001-24-1", NOW, False, NOW)
    got = {(f.concept, f.period_end.year): f.value for f in res.facts}
    assert got == {
        ("peo_totale", 2023): Decimal("10000000"),
        ("peo_totale", 2024): Decimal("12000000"),  # il contesto con dimensione e' ignorato
        ("peo_pagato", 2024): Decimal("15000000"),
        ("tsr", 2024): Decimal("130.5"),  # il doppione e' ignorato
        ("utile_netto", 2024): Decimal("5000000000"),
    }
    assert res.note == "" and res.facts[0].provenance.source_ref == "DEF 14A 0001-24-1"
    empty = sp.parse_pay(b"<x/>", "CIK1", "a", NOW, False, NOW)
    assert empty.facts == [] and "non trovata" in empty.note
    with pytest.raises(ProviderError):
        sp.parse_pay(b"<x", "CIK1", "a", NOW, False, NOW)


def test_filings_filter() -> None:
    payload = {
        "filings": {
            "recent": {
                "accessionNumber": ["a", "b", "c"],
                "form": ["DEF 14A", "DEF 14A", "10-K"],
                "filingDate": ["2024-03-01", "2021-03-01", "2024-02-01"],
                "reportDate": ["", "", "2023-12-31"],
                "acceptanceDateTime": ["2024-03-01T16:00:00.000Z", "", ""],
                "primaryDocument": ["d.htm", "e.htm", "f.htm"],
            }
        }
    }

    class Client:
        def get(self, url: str) -> object:
            class R:
                def json(self) -> object:
                    return payload

            return R()

    ad = sp.SecPayAdapter("test test@example.com", client=Client())  # type: ignore[arg-type]
    assert [f["accession"] for f in ad.filings("1")] == ["a"]
    with pytest.raises(ValueError, match="User-Agent"):
        sp.SecPayAdapter("nobody")


def test_to_read() -> None:
    fs = [
        {"accession": "a", "filed": date(2023, 3, 1)},
        {"accession": "b", "filed": date(2024, 3, 1)},
        {"accession": "c", "filed": date(2025, 3, 1)},
    ]
    assert to_read([], set()) == []
    assert [f["accession"] for f in to_read(fs, set())] == ["c"]
    assert to_read(fs, {"c"}) == []
    assert [f["accession"] for f in to_read(fs, {"b"})] == ["c"]


@dataclass
class F:
    concept: str
    period_end: date
    value: Decimal


def table(rows: dict[int, dict[str, float]]) -> list[F]:
    return [
        F(k, date(y, 12, 31), Decimal(str(v))) for y, vals in rows.items() for k, v in vals.items()
    ]


def test_analyse_aligned_and_attention() -> None:
    facts = table(
        {
            2020: {"peo_totale": 10, "peo_pagato": 8, "tsr": 100, "tsr_concorrenti": 100},
            2021: {"peo_totale": 10, "peo_pagato": 12, "tsr": 120, "tsr_concorrenti": 130},
            2022: {"peo_totale": 10, "peo_pagato": 6, "tsr": 90, "tsr_concorrenti": 120},
            2023: {"peo_totale": 10, "peo_pagato": 14, "tsr": 110, "tsr_concorrenti": 140},
        }
    )
    # una correzione successiva dello stesso anno vince
    facts.append(F("peo_pagato", date(2023, 12, 31), Decimal("15")))
    out = pay.analyse(facts)
    assert out["giudizio"] == "allineati" and out["anni_confrontati"] == 3
    assert out["anni"][1]["rendimento_anno"] == pytest.approx(0.2)
    assert out["anni"][3]["peo_pagato"] == 15
    assert out["batte_concorrenti"] is False
    assert out["pagato_su_totale_cumulato"] == pytest.approx(41 / 40)
    assert out["attenzione"] is True


def test_analyse_misaligned_and_short() -> None:
    out = pay.analyse(
        table(
            {
                2021: {"peo_totale": 10, "peo_pagato": 5, "tsr": 100},
                2022: {"peo_totale": 10, "peo_pagato": 9, "tsr": 80},
                2023: {"peo_totale": 10, "peo_pagato": 4, "tsr": 95},
            }
        )
    )
    assert out["giudizio"] == "disallineati" and out["attenzione"] is False
    short = pay.analyse(
        table({2023: {"peo_pagato": 1, "tsr": 100}, 2024: {"peo_pagato": 2, "tsr": 110}})
    )
    assert short["giudizio"] == "non_valutabile" and "1 variazioni" in short["motivo"]
    assert pay.analyse([])["giudizio"] == "non_valutabile"
