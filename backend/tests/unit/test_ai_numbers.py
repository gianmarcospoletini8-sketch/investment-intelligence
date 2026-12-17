"""Verifica dei numeri dell'AI (ADR 0081): segno, rischi del 10-K, riepilogo."""

from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace

from iip.ai import risks_ai
from iip.ai.evidence import Category, Evidence, EvidencePack, Kind
from iip.ai.schema import Affermazione
from iip.ai.validator import check_statement, signed_numbers
from iip.engines import ai_numbers


def pack(text: str) -> EvidencePack:
    ev = Evidence(id="r.12m", label="Rendimento 12 mesi", value=-0.05, kind=Kind.PERCENT,
                  text=text, nature="derived", category=Category.CALCOLO, source="x",
                  calc_run_id=1)  # fmt: skip
    return EvidencePack(instrument="AAA", subject=None, currency="USD", as_of="2026-12-17",
                        fiscal_year_end=None, calc_run_ids=(1,), evidence=(ev,),
                        confidence_ceiling="media", confidence_reasons=())  # fmt: skip


def rules(text: str, evidence_text: str) -> list[str]:
    a = Affermazione(testo=text, evidenze=["r.12m"], natura="calcolo")
    return [v.rule for v in check_statement(a, "x", pack(evidence_text))[0]]


def test_signed_numbers() -> None:
    assert signed_numbers("calo -5,0% e +3.2, (\u22124%), data 2026-12-31, 10-20") == {
        ("-", "5,0"), ("+", "3.2"), ("-", "4")
    }  # fmt: skip


def test_sign_rule() -> None:
    assert rules("Il titolo ha reso +5,0% in un anno.", "-5,0%") == ["segno_non_corrispondente"]
    assert rules("Il titolo ha reso -5,0% in un anno.", "-5,0%") == []
    assert rules("Il titolo ha reso +5,0% in un anno.", "5,0%") == []  # senza segno: libero
    assert rules("Il titolo ha perso il 5,0%.", "-5,0%") == []  # segno a parole: non verificato


def test_risk_numbers() -> None:
    summary = risks_ai.RiskSummary(
        sintesi="Due rischi nuovi su 3 paragrafi.",
        nuovi=[
            risks_ai.NewRisk(titolo="Dazi", spiegazione="Dazi del 25% sulla Cina.", paragrafi=[1]),
            risks_ai.NewRisk(
                titolo="Debito", spiegazione="Scadenze per 4 miliardi.", paragrafi=[1]
            ),
        ],
    )
    paragraphs = ["Tariffs of 25% on imports from China.", "We have 3 plants."]
    clean, validation = risks_ai.check_numbers(summary, paragraphs)
    assert [r.titolo for r in clean.nuovi] == ["Dazi"]
    assert clean.sintesi == summary.sintesi  # il 3 compare in un paragrafo
    first = validation["first"]
    assert first["statements_checked"] == 3
    assert [v["where"] for v in first["violations"]] == ["nuovi[1]"]
    bad = summary.model_copy(update={"sintesi": "Rischi in crescita del 40%."})
    clean, validation = risks_ai.check_numbers(bad, paragraphs)
    assert "rimossa" in clean.sintesi
    assert validation["first"]["violations"][-1]["where"] == "sintesi"


def test_summary() -> None:
    t = datetime(2026, 12, 1, tzinfo=UTC)
    rows = [
        SimpleNamespace(created_at=t, kind="commento", instrument="AAA", validation={
            "first": {"statements_checked": 10, "violations": [
                {"where": "rischi[0]", "rule": "numero_non_corrispondente", "detail": "'12'"},
                {"where": "rischi[0]", "rule": "segno_non_corrispondente", "detail": "'+5'"},
                {"where": "confidenza", "rule": "confidenza_oltre_il_massimo", "detail": ""},
            ]}}),
        SimpleNamespace(created_at=t, kind="report", instrument="settimana", validation={
            "first": {"statements_checked": 5, "violations": []}}),
        SimpleNamespace(created_at=t, kind="commento", instrument="B", validation={"errore": 1}),
    ]  # fmt: skip
    out = ai_numbers.summary(rows)
    com = out["lavori"][0]
    assert com["tipo"] == "commento" and com["testi"] == 1 and com["frasi_con_errori"] == 1
    assert com["per_regola"] == {"numero_non_corrispondente": 1, "segno_non_corrispondente": 1}
    assert out["frasi_controllate"] == 15 and out["quota_errori"] == 1 / 15
    assert (
        len(out["esempi"]) == 2 and out["esempi"][0]["regola"] == "numero assente dai dati citati"
    )
    assert ai_numbers.summary([])["quota_errori"] is None
