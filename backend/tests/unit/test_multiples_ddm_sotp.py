from __future__ import annotations

import json
from pathlib import Path

import pytest

from iip.core.provenance import Nature
from iip.engines.fundamentals.statements import build_history
from iip.engines.valuation.ddm import gordon, h_model, sustainable_growth, two_stage
from iip.engines.valuation.inputs import Input, assumption
from iip.engines.valuation.multiples import (
    Multiple,
    company_multiples,
    implied_values,
    peer_stats,
)
from iip.engines.valuation.sotp import Segment, SegmentMethod, SotpInput, run_sotp
from tests.unit.engines_helpers import NOW, US, us_year

ROOT = Path(__file__).resolve().parents[3]


def stmt(**over: float):  # type: ignore[no-untyped-def]
    return build_history(us_year(2024, **over), US, NOW).years[-1]


class TestMultiples:
    def test_company(self) -> None:
        # bilancio 2024: utile 158,4; EBITDA 270; ricavi 1100; patrimonio 800; FCF 172;
        # debito netto 300; 100 azioni
        c = company_multiples("X", stmt(), price=20.0, shares=100)
        assert c.market_cap == 2000 and c.enterprise_value == 2300
        v = {m: c.values[m].value for m in Multiple}
        assert v[Multiple.PE] == pytest.approx(2000 / 158.4)
        assert v[Multiple.PB] == pytest.approx(2.5)
        assert v[Multiple.P_FCF] == pytest.approx(2000 / 172)
        assert v[Multiple.EV_EBITDA] == pytest.approx(2300 / 270)
        assert v[Multiple.EV_SALES] == pytest.approx(2300 / 1100)

    def test_not_meaningful(self) -> None:
        c = company_multiples("X", stmt(**{"us-gaap:NetIncomeLoss": -5}), 20.0, 100)
        assert c.values[Multiple.PE].value is None
        assert "non positivo" in (c.values[Multiple.PE].reason or "")
        with pytest.raises(ValueError):
            company_multiples("X", stmt(), 0, 100)

    def test_missing_net_debt_blocks_ev(self) -> None:
        facts = [f for f in us_year(2024) if "Cash" not in f.metric]
        s = build_history(facts, US, NOW).years[-1]
        c = company_multiples("X", s, 20.0, 100)
        assert c.enterprise_value is None
        assert c.values[Multiple.EV_EBITDA].value is None
        assert c.values[Multiple.PE].value is not None

    def test_peer_stats_and_implied(self) -> None:
        peers = [company_multiples(f"P{i}", stmt(), p, 100) for i, p in enumerate((10, 20, 30, 40))]
        st = peer_stats(peers)
        pb = st[Multiple.PB]
        assert pb.n == 4 and pb.median == pytest.approx(3.125)  # P/B = prezzo / 8
        assert pb.q1 == pytest.approx(2.1875) and pb.q3 == pytest.approx(4.0625)
        imp = implied_values(stmt(), 100, st)
        assert imp[Multiple.PB].mid == pytest.approx(800 * 3.125 / 100)
        # multiplo sull'EV: si sottraggono debito netto 300
        ev_mult = st[Multiple.EV_EBITDA].median
        assert ev_mult is not None
        assert imp[Multiple.EV_EBITDA].mid == pytest.approx((270 * ev_mult - 300) / 100)
        # con prezzo mediano 25 il valore implicito ritorna circa 25
        assert imp[Multiple.EV_EBITDA].mid == pytest.approx(25.0)

    def test_too_few_peers(self) -> None:
        st = peer_stats([company_multiples("P", stmt(), 10, 100)] * 2)
        assert st[Multiple.PE].median is None and st[Multiple.PE].reason
        imp = implied_values(stmt(), 100, st)
        assert imp[Multiple.PE].mid is None and imp[Multiple.PE].reason


class TestDdm:
    def test_gordon(self) -> None:
        r = gordon(2.0, 0.08, 0.03)
        assert r.value_per_share == pytest.approx(2.06 / 0.05)

    def test_two_stage_hand_computed(self) -> None:
        r = two_stage(1.0, 0.10, 0.10, 2, 0.02)
        pv = 1.1 / 1.1 + 1.21 / 1.21
        tv = 1.21 * 1.02 / 0.08 / 1.21
        assert r.pv_explicit == pytest.approx(pv)
        assert r.pv_terminal == pytest.approx(tv)
        assert r.value_per_share == pytest.approx(pv + tv)

    def test_two_stage_equals_gordon_with_same_growth(self) -> None:
        assert two_stage(1.0, 0.09, 0.03, 5, 0.03).value_per_share == pytest.approx(
            gordon(1.0, 0.09, 0.03).value_per_share
        )

    def test_h_model(self) -> None:
        r = h_model(1.0, 0.10, 0.08, 0.02, 5)
        assert r.value_per_share == pytest.approx((1.02 + 5 * 0.06) / 0.08)

    def test_validation(self) -> None:
        with pytest.raises(ValueError, match="dividendo"):
            gordon(0, 0.08, 0.02)
        with pytest.raises(ValueError, match="inferiore"):
            gordon(1, 0.05, 0.048)
        with pytest.raises(ValueError, match="stadio"):
            two_stage(1, 0.1, 0.05, 0, 0.02)
        assert sustainable_growth(0.15, 0.4) == pytest.approx(0.09)
        with pytest.raises(ValueError):
            sustainable_growth(0.15, 1.2)
        assert two_stage(1, 0.1, 0.25, 5, 0.02).warnings
        assert gordon(1, 0.1, 0.05).warnings


def inp(v: float) -> Input:
    return Input(value=v, nature=Nature.OFFICIAL, source="bilancio")


class TestSotp:
    def make(self, **over: object) -> SotpInput:
        data: dict[str, object] = dict(
            company="X",
            currency="EUR",
            segments=(
                Segment(
                    name="A",
                    method=SegmentMethod.MULTIPLE,
                    metric=inp(100),
                    multiple=assumption(8, "comparabili"),
                ),
                Segment(name="B", method=SegmentMethod.VALUE, value=inp(200)),
            ),
            net_debt=inp(300),
            shares=inp(10),
        )
        data.update(over)
        return SotpInput.model_validate(data)

    def test_values(self) -> None:
        r = run_sotp(self.make(holding_discount=assumption(0.1, "holding"), price=inp(50)))
        assert r.gross_value == 1000
        assert r.holding_discount_amount == pytest.approx(100)
        assert r.equity_value == pytest.approx(600)
        assert r.value_per_share == pytest.approx(60)
        assert r.upside == pytest.approx(0.2)
        assert [s.share_of_gross for s in r.segments] == pytest.approx([0.8, 0.2])

    def test_validation(self) -> None:
        with pytest.raises(ValueError, match="richiede metric"):
            Segment(name="A", method=SegmentMethod.MULTIPLE, metric=inp(1))
        with pytest.raises(ValueError, match="duplicati"):
            seg = Segment(name="B", method=SegmentMethod.VALUE, value=inp(1))
            self.make(segments=(seg, seg))
        with pytest.raises(ValueError, match="sconto"):
            self.make(holding_discount=assumption(1.5, "x"))

    def test_warns_on_unexplained_assumption(self) -> None:
        seg = Segment(
            name="A",
            method=SegmentMethod.MULTIPLE,
            metric=inp(10),
            multiple=Input(value=5, nature=Nature.ASSUMPTION, source="ipotesi"),
        )
        r = run_sotp(self.make(segments=(seg,), net_debt=inp(100)))
        assert any("senza motivazione" in w for w in r.warnings)
        assert any("non positivo" in w for w in r.warnings)

    def test_example_file_is_valid(self) -> None:
        data = json.loads((ROOT / "config" / "sotp_esempio.json").read_text())
        r = run_sotp(SotpInput.model_validate(data))
        assert r.value_per_share == pytest.approx(7.69)
