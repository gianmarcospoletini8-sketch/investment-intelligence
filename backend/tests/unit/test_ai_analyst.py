"""AI Research Analyst: pacchetto di evidenze, validatore dei numeri, flusso con limite di
spesa. Claude e' sostituito da un client finto: nessuna chiamata reale nei test."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from types import SimpleNamespace
from typing import Any

import pytest

from iip.ai.analyst import BudgetExceededError, run_analysis
from iip.ai.client import LlmReply, cost_usd
from iip.ai.evidence import Category, Kind, build_pack, fmt
from iip.ai.schema import Affermazione, AnalisiAI
from iip.ai.validator import strip_invalid, validate

NOW = datetime(2026, 12, 6, 12, tzinfo=UTC)


def _inp(value: float, nature: str, source: str, note: str | None = None) -> dict[str, Any]:
    return {"value": value, "nature": nature, "source": source, "note": note}


def _dcf(vps: float, growth: float, margin: float, tshare: float) -> dict[str, Any]:
    return {
        "value_per_share": vps,
        "enterprise_value": vps * 100 + 50,
        "terminal_share": tshare,
        "assumptions": {
            "revenue_growth": [growth, growth / 2],
            "ebit_margin": [margin, margin],
            "wacc": 0.09,
            "terminal_growth": 0.02,
            "rationale": "regole predefinite",
        },
    }


def valuation_output(beta_nature: str = "derived", warnings: list[str] | None = None) -> dict:
    return {
        "request": {"instrument": "EXMPL", "subject": "CIK0000000001", "as_of": "2025-12-31"},
        "currency": "USD",
        "fiscal_year_end": "2024-12-31",
        "inputs": {
            "prezzo": _inp(15.0, "observed", "tiingo chiusura 2025-12-30 (USD)"),
            "ricavi": _inp(391_035_000_000.0, "official", "bilancio FY2024"),
            "azioni": _inp(15_400_000_000.0, "official", "bilancio FY2024"),
            "tasso_privo_di_rischio": _inp(0.0404, "derived", "DGS10 del 2025-12-30"),
            "beta": _inp(
                1.2, beta_nature, "regressione" if beta_nature != "assumption" else "ipotesi"
            ),
            "aliquota": _inp(0.21, "derived", "mediana storica dei bilanci"),
        },
        "wacc": {
            "cost_of_equity": 0.1004,
            "after_tax_cost_of_debt": 0.04,
            "weight_equity": 0.9,
            "weight_debt": 0.1,
            "wacc": 0.0944,
            "inputs": {
                "equity_risk_premium": _inp(0.05, "assumption", "ipotesi", "premio"),
                "pre_tax_cost_of_debt": _inp(0.05, "derived", "bilancio FY2024"),
            },
        },
        "scenarios": {
            "results": {
                "bear": _dcf(10.0, 0.0, 0.1, 0.6),
                "base": _dcf(16.5, 0.05, 0.15, 0.7),
                "bull": _dcf(24.25, 0.1, 0.2, 0.72),
            },
            "upside": {"bear": -0.3333, "base": 0.1, "bull": 0.6167},
            "expected_value_per_share": 16.9,
        },
        "implied_revenue_growth": 0.043,
        "sensitivity": {"grid": [[12.0, 14.0], [None, 21.5]]},
        "ddm": None,
        "ddm_reason": "nessun dividendo negli ultimi 12 mesi ne' nell'ultimo bilancio",
        "warnings": warnings or [],
    }


def A(testo: str, evidenze: list[str], natura: str = "interpretazione") -> Affermazione:  # noqa: N802
    return Affermazione(testo=testo, evidenze=evidenze, natura=natura)  # type: ignore[arg-type]


def analysis(**over: Any) -> AnalisiAI:
    data: dict[str, Any] = {
        "sintesi": [
            A(
                "Nello scenario Base il valore per azione e' 16,50 USD, contro un prezzo di "
                "15,00 USD.",
                ["dcf.base.valore_per_azione", "input.prezzo"],
                "calcolo",
            ),
        ],
        "punti_di_forza": [A("I ricavi sono 391,04 mld USD.", ["input.ricavi"], "dato")],
        "punti_deboli": [],
        "scenari": [
            A(
                "Il Base ipotizza una crescita del 5,0% nel primo anno.",
                ["dcf.base.crescita_anno1"],
                "ipotesi",
            ),
        ],
        "rischi": [A("Gran parte del valore dipende dal lungo periodo.", [])],
        "da_monitorare": [],
        "limiti_dei_dati": [],
        "confidenza": "alta",
        "motivazione_confidenza": A("Gli input chiave sono dati osservati.", []),
    }
    data.update(over)
    return AnalisiAI.model_validate(data)


# --- formattazione e pacchetto ---------------------------------------------------------


@pytest.mark.parametrize(
    ("value", "kind", "ccy", "text"),
    [
        (0.0844, Kind.PERCENT, None, "8,4%"),
        (-0.3333, Kind.PERCENT, None, "-33,3%"),
        (182.351, Kind.MONEY, "USD", "182,35 USD"),
        (1234.5, Kind.MONEY, "EUR", "1.234,50 EUR"),
        (391_035_000_000, Kind.AMOUNT, "USD", "391,04 mld USD"),
        (15_400_000_000, Kind.COUNT, None, "15,40 mld"),
        (24.31, Kind.MULTIPLE, None, "24,3x"),
        (1.123, Kind.NUMBER, None, "1,12"),
    ],
)
def test_italian_formatting(value: float, kind: Kind, ccy: str | None, text: str) -> None:
    assert fmt(value, kind, ccy) == text


def test_pack_labels_nature_and_source() -> None:
    pack = build_pack(valuation_output(), 7)
    ev = pack.by_id()
    assert ev["input.prezzo"].category is Category.DATO
    assert ev["input.prezzo"].text == "15,00 USD"
    assert ev["wacc.equity_risk_premium"].category is Category.IPOTESI
    assert ev["dcf.base.crescita_anno1"].category is Category.IPOTESI
    assert ev["dcf.base.valore_per_azione"].category is Category.CALCOLO
    assert ev["dcf.bear.scostamento"].text == "-33,3%"
    assert ev["sensitivita.minimo"].text == "12,00 USD"
    assert ev["ddm.motivo"].kind is Kind.TEXT
    assert all(e.calc_run_id == 7 for e in pack.evidence)
    assert pack.confidence_ceiling == "alta" and pack.calc_run_ids == (7,)
    assert '"testo": "15,00 USD"' in pack.for_prompt()


def test_confidence_ceiling_counts_problems() -> None:
    one = build_pack(valuation_output(beta_nature="assumption"), 1)
    assert one.confidence_ceiling == "media"
    assert any("Beta" in r for r in one.confidence_reasons)
    many = build_pack(valuation_output("assumption", ["a", "b"]), 1)
    assert many.confidence_ceiling == "bassa"


def test_pack_with_comparables() -> None:
    comp = {
        "target": {"currency": "USD", "values": {"p_e": {"value": 24.31}}},
        "stats": {"p_e": {"n": 4, "median": 18.0}},
        "implied": {"p_e": {"mid": 11.2}},
        "upside_at_median": {"p_e": -0.2533},
        "warnings": [],
    }
    pack = build_pack(valuation_output(), 7, comp, 8)
    ev = pack.by_id()
    assert ev["multipli.p_e.titolo"].text == "24,3x" and ev["multipli.p_e.titolo"].calc_run_id == 8
    assert ev["multipli.p_e.mediana"].label.endswith("(4 societa')")
    assert pack.calc_run_ids == (7, 8)


# --- validatore --------------------------------------------------------------------------


def test_valid_analysis_passes() -> None:
    r = validate(analysis(), build_pack(valuation_output(), 1))
    assert r.ok, r.violations
    assert r.numbers_checked == 4


def test_number_not_in_cited_evidence_is_rejected() -> None:
    bad = analysis(punti_deboli=[A("Il margine potrebbe scendere al 12%.", ["input.ricavi"])])
    r = validate(bad, build_pack(valuation_output(), 1))
    assert [v.rule for v in r.violations] == ["numero_non_corrispondente"]
    assert r.violations[0].where == "punti_deboli[0]"


def test_rounded_or_recomputed_number_is_rejected() -> None:
    # 16,5 invece di 16,50: anche un arrotondamento e' un numero nuovo
    bad = analysis(sintesi=[A("Valore 16,5 USD.", ["dcf.base.valore_per_azione"], "calcolo")])
    assert not validate(bad, build_pack(valuation_output(), 1)).ok


def test_number_without_evidence_and_unknown_id() -> None:
    bad = analysis(
        rischi=[A("Il debito vale 3 volte l'utile.", [])],
        da_monitorare=[A("Margini.", ["inventato.42"])],
    )
    rules = {v.rule for v in validate(bad, build_pack(valuation_output(), 1)).violations}
    assert rules == {"numero_senza_fonte", "evidenza_sconosciuta"}


def test_assumption_cannot_be_presented_as_fact() -> None:
    bad = analysis(scenari=[A("Crescita del 5,0%.", ["dcf.base.crescita_anno1"], "dato")])
    r = validate(bad, build_pack(valuation_output(), 1))
    assert [v.rule for v in r.violations] == ["natura_incoerente"]
    calc = analysis(sintesi=[A("Valore 16,50 USD.", ["dcf.base.valore_per_azione"], "dato")])
    assert [v.rule for v in validate(calc, build_pack(valuation_output(), 1)).violations] == [
        "natura_incoerente"
    ]


def test_confidence_above_ceiling_rejected_and_capped() -> None:
    pack = build_pack(valuation_output(beta_nature="assumption"), 1)
    r = validate(analysis(), pack)
    assert [v.rule for v in r.violations] == ["confidenza_oltre_il_massimo"]
    assert strip_invalid(analysis(), r, pack).confidenza == "media"


def test_strip_invalid_removes_only_bad_statements() -> None:
    pack = build_pack(valuation_output(), 1)
    bad = analysis(
        punti_di_forza=[
            A("I ricavi sono 391,04 mld USD.", ["input.ricavi"], "dato"),
            A("Crescono del 7%.", ["input.ricavi"]),
        ]
    )
    clean = strip_invalid(bad, validate(bad, pack), pack)
    assert [a.testo for a in clean.punti_di_forza] == ["I ricavi sono 391,04 mld USD."]
    assert validate(clean, pack).ok


# --- flusso completo con client finto ------------------------------------------------------


class FakeRepo:
    def __init__(self, spent: Decimal = Decimal(0)) -> None:
        self.runs = {
            7: SimpleNamespace(model_name="dcf_fcff", output=valuation_output()),
            9: SimpleNamespace(model_name="multiples", output={}),
        }
        self.saved: list[Any] = []
        self.spent = spent

    def calc_run(self, run_id: int) -> Any:
        return self.runs.get(run_id)

    def ai_spend_since(self, start: datetime) -> Decimal:
        assert start == datetime(2026, 12, 1, tzinfo=UTC)
        return self.spent

    def save_ai_analysis(self, row: Any) -> int:
        self.saved.append(row)
        return len(self.saved)


class FakeLlm:
    model = "claude-opus-5-5"
    max_tokens = 16000

    def __init__(self, replies: list[LlmReply]) -> None:
        self.replies = replies
        self.calls: list[list[dict[str, Any]]] = []

    def analyze(self, system: str, messages: list[dict[str, Any]]) -> LlmReply:
        assert "non consulenza finanziaria" in system
        self.calls.append(list(messages))
        return self.replies[len(self.calls) - 1]


def reply(a: AnalisiAI | None, stop: str = "end_turn", error: str | None = None) -> LlmReply:
    return LlmReply(
        analysis=a,
        stop_reason=stop,
        model="claude-opus-5-5",
        input_tokens=5000,
        output_tokens=2000,
        error=error,
    )


def _run(repo: FakeRepo, llm: FakeLlm, budget: str = "5") -> Any:
    return run_analysis(repo, llm, 7, Decimal(budget), lambda: NOW)  # type: ignore[arg-type]


def test_validated_first_time() -> None:
    repo, llm = FakeRepo(), FakeLlm([reply(analysis())])
    out = _run(repo, llm)
    assert out.status == "validated" and len(llm.calls) == 1
    row = repo.saved[0]
    assert row.calc_run_id == 7 and row.status == "validated"
    assert row.cost_usd == Decimal("0.060000")  # 5000 x 4 + 2000 x 20 dollari per milione
    assert row.evidence_pack["calc_run_ids"] == [7]
    assert "Pacchetto di evidenze" in llm.calls[0][0]["content"]


def test_second_attempt_gets_validator_feedback() -> None:
    bad = analysis(rischi=[A("Rischio del 30%.", [])])
    repo, llm = FakeRepo(), FakeLlm([reply(bad), reply(analysis())])
    out = _run(repo, llm)
    assert out.status == "validated" and len(llm.calls) == 2
    assert "numero_senza_fonte" in llm.calls[1][-1]["content"]
    assert out.validation["attempts"] == 2 and len(out.validation["earlier_attempts"]) == 1
    assert repo.saved[0].cost_usd == Decimal("0.120000")


def test_wrong_twice_is_partial_without_bad_statements() -> None:
    bad = analysis(rischi=[A("Rischio del 30%.", [])])
    repo, llm = FakeRepo(), FakeLlm([reply(bad), reply(bad)])
    out = _run(repo, llm)
    assert out.status == "partial" and out.output is not None
    assert out.output["rischi"] == []
    assert out.validation["final"]["violations"][0]["rule"] == "numero_senza_fonte"


def test_retry_failure_keeps_first_answer_stripped() -> None:
    bad = analysis(rischi=[A("Rischio del 30%.", [])])
    repo, llm = FakeRepo(), FakeLlm([reply(bad), reply(None, error="Claude non raggiungibile")])
    out = _run(repo, llm)
    assert out.status == "partial" and out.output["rischi"] == []


def test_refusal_and_error_are_recorded() -> None:
    repo = FakeRepo()
    assert _run(repo, FakeLlm([reply(None, stop="refusal")])).status == "refused"
    assert _run(repo, FakeLlm([reply(None, error="chiave non valida")])).status == "error"
    assert repo.saved[1].output is None


def test_budget_blocks_before_calling_claude() -> None:
    llm = FakeLlm([reply(analysis())])
    with pytest.raises(BudgetExceededError, match="limite mensile"):
        _run(FakeRepo(spent=Decimal("4.50")), llm)
    assert llm.calls == []


def test_only_valuation_runs_can_be_analysed() -> None:
    repo = FakeRepo()
    with pytest.raises(ValueError, match="non e' una valutazione"):
        run_analysis(repo, FakeLlm([]), 9, Decimal(5), lambda: NOW)  # type: ignore[arg-type]
    with pytest.raises(LookupError):
        run_analysis(repo, FakeLlm([]), 99, Decimal(5), lambda: NOW)  # type: ignore[arg-type]


def test_cost_table_and_unknown_model() -> None:
    assert cost_usd("claude-opus-5-5", 1_000_000, 0) == Decimal(4)
    assert cost_usd("modello-sconosciuto", 0, 1_000_000) == Decimal(50)
