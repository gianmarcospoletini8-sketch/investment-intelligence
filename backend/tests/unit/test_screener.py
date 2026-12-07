"""Screener: validazione delle regole, tre esiti, punteggi e confidenza (ADR 0017)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from iip.engines.screener.evaluate import FieldValue, RowState, Snapshot, evaluate
from iip.engines.screener.spec import FIELDS, Filter, ScreenSpec


def spec(**kw: object) -> ScreenSpec:
    base: dict[str, object] = {"nome": "prova", "filtri": []}
    base.update(kw)
    return ScreenSpec.model_validate(base)


def fv(v: float | None, q: float = 1.0, why: str | None = None, notes: tuple[str, ...] = ()):
    return FieldValue(value=v, quality=q, reason=why, notes=notes)


def test_example_file_is_valid() -> None:
    path = Path(__file__).resolve().parents[3] / "config" / "screener_esempio.json"
    s = ScreenSpec.model_validate(json.loads(path.read_text()))
    assert len(s.filtri) == 4 and s.pesi["qualita"] == pytest.approx(0.4)


def test_units_are_required_and_converted() -> None:
    f = Filter(campo="capitalizzazione", op=">", valore=2, unita="mld EUR")
    assert f.bounds() == 2e9 and f.test(2.5e9) and not f.test(1e9)
    assert Filter(campo="roic", op=">=", valore=10, unita="%").bounds() == pytest.approx(0.1)
    assert Filter(campo="roic", op="tra", valore=[0.05, 0.3], unita="frazione").test(0.1)
    with pytest.raises(ValidationError, match="unita'"):
        Filter(campo="capitalizzazione", op=">", valore=2)  # 2 euro o 2 miliardi?
    with pytest.raises(ValidationError, match="unita'"):
        Filter(campo="roic", op=">", valore=10)  # 10% o 1000%?
    with pytest.raises(ValidationError, match="unita'"):
        Filter(campo="rsi_14", op="<", valore=30, unita="%")
    with pytest.raises(ValidationError, match="sconosciuto"):
        Filter(campo="prezzo_magico", op="<", valore=1)
    with pytest.raises(ValidationError, match="tra"):
        Filter(campo="rsi_14", op="tra", valore=[70, 30])


def test_weights_and_extra_keys() -> None:
    assert spec(pesi={"qualita": 2, "momentum": 2}).pesi == {"qualita": 0.5, "momentum": 0.5}
    with pytest.raises(ValidationError, match="sconosciuti"):
        spec(pesi={"fortuna": 1})
    with pytest.raises(ValidationError, match="extra"):
        spec(ordina="a caso")


def _snap(i: str, **fields: FieldValue) -> Snapshot:
    return Snapshot(id=i, fields=fields)


def test_three_states() -> None:
    s = spec(
        filtri=[
            {"campo": "rsi_14", "op": "<", "valore": 30},
            {"campo": "roic", "op": ">", "valore": 10, "unita": "%"},
        ],
        pesi={"momentum": 1},
    )
    snaps = [
        _snap("OK", rsi_14=fv(25), roic=fv(0.2)),
        _snap("KO", rsi_14=fv(45), roic=fv(None, why="mancano: revenue")),
        _snap("NA", rsi_14=fv(20), roic=fv(None, why="mancano: revenue")),
    ]
    res = evaluate(s, snaps)
    assert [r.id for r in res.passed] == ["OK"]
    ko = res.failed[0]
    assert ko.id == "KO" and ko.state is RowState.FAILS
    assert "rsi_14 < 30" in ko.failed[0] and "45.00" in ko.failed[0]
    na = res.not_evaluable[0]
    assert na.id == "NA" and na.missing == ["roic: mancano: revenue"]


def test_confidence_is_minimum_and_can_exclude() -> None:
    s = spec(
        filtri=[{"campo": "rsi_14", "op": "<", "valore": 50}],
        pesi={"qualita": 1},
        confidenza_minima=0.6,
    )
    snaps = [
        Snapshot(
            id="A",
            fields={"rsi_14": fv(40, q=0.9, notes=("prezzi da una sola fonte",))},
            data_quality={"bilancio": fv(None, q=0.8, notes=("bilancio vecchio",))},
            components={"roic": 0.2},
        ),
        Snapshot(
            id="B",
            fields={"rsi_14": fv(40, q=0.5, notes=("copertura 60%",))},
            components={"roic": 0.1},
        ),
    ]
    res = evaluate(s, snaps)
    a = res.passed[0]
    assert a.confidence == pytest.approx(0.8)
    assert a.confidence_reasons == ["bilancio vecchio", "prezzi da una sola fonte"]
    b = res.not_evaluable[0]
    assert b.id == "B" and "confidenza" in b.missing[0]


def test_quality_and_price_scores_separate_and_ranking() -> None:
    # A: qualita' alta ma cara; B: qualita' media e conveniente; pesi 50/50
    rows = []
    for i, (roic, ey) in enumerate([(0.40, 0.01), (0.15, 0.12), (0.10, 0.05), (0.05, 0.03)]):
        rows.append(
            Snapshot(
                id="ABCD"[i],
                fields={},
                # ogni punteggio esiste solo con oltre meta' delle sue componenti
                components={
                    "roic": roic,
                    "stabilita_margini": -0.01,
                    "leva_inversa": -1.0,
                    "rendimento_utili": ey,
                    "rendimento_fcf": ey,
                    "utili_vs_storia": 0.0,
                },
            )
        )
    res = evaluate(spec(pesi={"qualita": 1, "convenienza": 1}), rows)
    by = {r.id: r for r in res.passed}
    assert by["A"].scores["qualita"] > by["B"].scores["qualita"]
    assert by["B"].scores["convenienza"] > by["A"].scores["convenienza"]
    assert res.passed[0].id == "B"  # la qualita' da sola non basta
    assert [r.rank for r in res.passed] == [1, 2, 3, 4]


def test_filter_on_scores_and_limit() -> None:
    rows = [Snapshot(id=f"T{i}", components={"momentum_12_1": 0.1 * i}) for i in range(6)]
    s = spec(
        filtri=[{"campo": "punteggio_momentum", "op": ">", "valore": 0}],
        pesi={"momentum": 1},
        massimo_risultati=2,
    )
    res = evaluate(s, rows)
    assert [r.id for r in res.passed] == ["T5", "T4"]
    assert res.truncated == 1 and len(res.failed) == 3


def test_every_field_has_units() -> None:
    for f in FIELDS.values():
        assert f.description


def test_composite_needs_more_than_half_the_weight() -> None:
    # pesi momentum 0,5 + qualita' 0,5: senza qualita' resta solo meta' del peso
    rows = [Snapshot(id=f"T{i}", components={"momentum_12_1": 0.1 * i}) for i in range(4)]
    res = evaluate(spec(pesi={"momentum": 1, "qualita": 1}), rows)
    assert all(r.composite is None for r in res.passed)
    assert all(r.scores["momentum"] is not None for r in res.passed)
    res = evaluate(spec(pesi={"momentum": 3, "qualita": 1}), rows)
    assert res.passed[0].id == "T3" and res.passed[0].composite is not None


def test_same_missing_reason_is_grouped() -> None:
    why = "titolo senza 'subject' (CIK o LEI) nella watchlist: niente bilanci"
    row = Snapshot(id="X", fields={"roic": fv(None, why=why), "pe": fv(None, why=why)})
    s = spec(
        filtri=[
            {"campo": "roic", "op": ">", "valore": 10, "unita": "%"},
            {"campo": "pe", "op": "<", "valore": 20},
        ]
    )
    assert evaluate(s, [row]).not_evaluable[0].missing == [f"roic, pe: {why}"]
