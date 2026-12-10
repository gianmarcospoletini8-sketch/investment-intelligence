"""AI per le decisioni (ADR 0029): pacchetto dalla scheda, impronta, costi, richieste,
validazione e scelta dei titoli della prova. Nessuna chiamata a Claude."""

from __future__ import annotations

import json
from decimal import Decimal
from types import SimpleNamespace
from typing import Any

import pytest

from iip.ai import decision_ai as dai
from iip.ai.card_pack import build_card_pack, material_fingerprint, pack_changes
from iip.ai.llm import HAIKU, OPUS, SONNET, Reply, Request, Usage, _params, cost_usd, parse_message
from iip.ai.validator import validate
from iip.engines.decision.judge import DecisionInput, ValueRange, evaluate


def sample_card(**kw: Any) -> dict[str, Any]:
    x = {
        "id": "TST",
        "sector": "Tecnologia",
        "currency": "USD",
        "price": 75.0,
        "price_date": "2026-12-08",
        "dcf": ValueRange(bear=80, base=100, bull=130),
        "z_quality": 1.0,
        "z_price": 0.0,
        "z_risk": 0.0,
        "roic": 0.25,
        "wacc": 0.09,
        "price_quality": 0.9,
        "statement_quality": 1.0,
        "facts": {"roic": 0.25, "wacc": 0.09, "pe": 18.2, "volatilita_1a": 0.21},
    }
    x.update(kw)
    card = evaluate(DecisionInput.model_validate(x)).model_dump(mode="json")
    card.update(
        snapshot_id=7,
        as_of="2026-12-08T23:00:00+00:00",
        calc_run_id=3,
        avvisi=["bilancio di 11 mesi fa"],
        valuta_quotazione="USD",
        prezzo_quotazione=75.0,
    )
    return card


def statement(testo: str, evidenze: list[str], natura: str = "calcolo") -> dict[str, Any]:
    return {"testo": testo, "evidenze": evidenze, "natura": natura}


def good_comment(pack_text: dict[str, str]) -> dict[str, Any]:
    return {
        "sintesi": [
            statement(f"Il prezzo di {pack_text['prezzo']} e' sotto il Base.", ["prezzo"], "dato")
        ],
        "perche": [statement(f"Il ROIC e' {pack_text['fatto.roic']}.", ["fatto.roic"])],
        "rischi": [statement("Le ipotesi degli scenari possono cambiare.", [], "interpretazione")],
        "da_controllare": [],
        "confidenza": "media",
        "motivazione_confidenza": statement("Dati recenti e completi.", [], "interpretazione"),
        "verdetto": "Interessante solo a un prezzo piu' basso",
        "azione": "Verifica",
        "conclusione": statement(
            f"Buona azienda, prezzo da attendere sotto {pack_text.get('ingresso', 'il Base')}.",
            ["ingresso"] if "ingresso" in pack_text else [],
            "calcolo",
        ),
    }


def test_card_pack_items_and_ceiling() -> None:
    card = sample_card()
    pack = build_card_pack(card, 3)
    by = pack.by_id()
    assert by["prezzo"].text == "75,00 USD" and by["prezzo"].category.value == "dato"
    assert by["valore.base"].text == "100,00 USD" and by["valore.base"].category.value == "calcolo"
    assert by["margine_sicurezza"].category.value == "ipotesi"
    assert by["fatto.roic"].text == "25,0%" and by["fatto.pe"].text == "18,2x"
    assert by["pilastro.qualita"].text.startswith("84 su 100")
    assert by["giudizio"].text == card["judgment"]
    assert "prezzo_quotazione" not in by  # stessa valuta: niente doppione
    assert pack.confidence_ceiling == card["confidence_level"]
    assert all(e.calc_run_id == 3 for e in pack.evidence)
    json.loads(pack.for_prompt())


def test_fingerprint_ignores_small_moves() -> None:
    card = sample_card()
    same = sample_card(price=75.3)  # +0,4%: stesso gradino di prezzo
    moved = sample_card(price=79.0)  # +5%
    assert material_fingerprint(card) == material_fingerprint(same)
    assert material_fingerprint(card) != material_fingerprint(moved)
    other = dict(card, judgment="Cara")
    assert material_fingerprint(card) != material_fingerprint(other)


def test_pack_changes() -> None:
    old = build_card_pack(sample_card(), 3).model_dump(mode="json")
    new = build_card_pack(sample_card(price=79.0), 3)
    ch = {c["id"]: c for c in pack_changes(old, new)}
    assert ch["prezzo"]["prima"] == "75,00 USD" and ch["prezzo"]["ora"] == "79,00 USD"
    assert "fatto.roic" not in ch


def test_costs_with_cache_and_batch() -> None:
    u = Usage(input_tokens=1000, output_tokens=2000, cache_read_tokens=10_000, cache_write_tokens=0)
    # Sonnet: 1000 x 2 + 2000 x 10 + 10000 x 0,10 = 23000 milionesimi di dollaro
    assert cost_usd(SONNET, u) == Decimal("0.023")
    assert cost_usd(SONNET, u, batch=True) == Decimal("0.0115")
    assert cost_usd(OPUS, Usage(cache_write_tokens=1_000_000)) == Decimal("5")
    assert cost_usd("modello-ignoto", Usage(input_tokens=1_000_000)) == Decimal("10")


def _req(model: str = SONNET) -> Request:
    return Request(
        model=model,
        effort="medium",
        max_tokens=6000,
        system=dai.SYSTEMS["commento"],
        messages=[{"role": "user", "content": "x"}],
        schema=dai.CommentoScheda,
    )


def test_request_params() -> None:
    p = _params(_req(), immediate=True)
    assert p["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert p["output_config"]["effort"] == "medium"
    assert p["output_config"]["format"]["type"] == "json_schema"
    assert "extra_body" not in p  # niente reinstradamento su Sonnet
    assert _params(_req(OPUS), immediate=True)["extra_body"] == {"fallbacks": "default"}
    assert "extra_body" not in _params(_req(OPUS), immediate=False)  # la Batch API lo rifiuta
    assert "extra_body" not in _params(_req(HAIKU), immediate=True)
    # istruzioni fisse lunghe abbastanza per la cache (minimo 512 token, ~3 caratteri l'uno)
    assert len(dai.SYSTEMS["commento"]) > 2000 and len(dai.SYSTEMS["avvocato"]) > 2000


def _msg(text: str, stop: str = "end_turn") -> SimpleNamespace:
    return SimpleNamespace(
        model=SONNET,
        stop_reason=stop,
        content=[
            SimpleNamespace(type="thinking", thinking=""),
            SimpleNamespace(type="text", text=text),
        ],
        usage=SimpleNamespace(
            input_tokens=100,
            output_tokens=50,
            cache_read_input_tokens=900,
            cache_creation_input_tokens=0,
        ),
    )


def test_parse_message() -> None:
    pack = build_card_pack(sample_card(), 3)
    texts = {e.id: e.text for e in pack.evidence}
    ok = parse_message(_msg(json.dumps(good_comment(texts))), _req())
    assert ok.output is not None and ok.usage.cache_read_tokens == 900
    bad = parse_message(_msg("{non json"), _req())
    assert bad.output is None and "schema" in (bad.error or "")
    refused = parse_message(_msg("", "refusal"), _req())
    assert refused.output is None and refused.stop_reason == "refusal"
    cut = parse_message(_msg("{", "max_tokens"), _req())
    assert cut.output is None and "troncata" in (cut.error or "")


def test_validator_on_comment_and_retry() -> None:
    pack = build_card_pack(sample_card(), 3)
    texts = {e.id: e.text for e in pack.evidence}
    good = good_comment(texts)
    assert validate(dai.CommentoScheda.model_validate(good), pack).ok
    wrong = json.loads(json.dumps(good))
    wrong["perche"][0]["testo"] = "Il ROIC e' 31,0%."  # numero inventato
    wrong["confidenza"] = "alta"
    calls: list[Request] = []

    def retry(req: Request) -> Reply:
        calls.append(req)
        return Reply(
            output=good, stop_reason="end_turn", model=SONNET, usage=Usage(output_tokens=10)
        )

    first = Reply(output=wrong, stop_reason="end_turn", model=SONNET, usage=Usage(output_tokens=10))
    out = dai.evaluate_reply(_req(), pack, first, batch=False, retry=retry)
    assert out.status == "validated" and out.validation["attempts"] == 2 and len(calls) == 1
    assert "validatore" in calls[0].messages[-1]["content"]
    assert out.validation["first"]["violations"]  # il primo tentativo resta misurato
    # senza secondo tentativo la frase sbagliata viene tolta
    out2 = dai.evaluate_reply(_req(), pack, first, batch=True)
    assert out2.status == "partial" and out2.output is not None
    assert out2.output["perche"] == [] and out2.output["confidenza"] == pack.confidence_ceiling
    assert out2.cost == cost_usd(SONNET, Usage(output_tokens=10), batch=True)


def test_trim_and_pick() -> None:
    long = good_comment({"prezzo": "75,00 USD", "fatto.roic": "25,0%"})
    long["rischi"] = [statement("Rischio.", [], "interpretazione")] * 6
    trimmed = dai._trim(dai.CommentoScheda.model_validate(long))
    assert len(trimmed.rischi) == 3  # type: ignore[attr-defined]
    cards = [
        {"id": "A1", "sector": "A", "judgment": "Cara"},
        {"id": "A2", "sector": "A", "judgment": "Cara"},
        {"id": "B1", "sector": "B", "judgment": "Cara"},
        {"id": "C1", "sector": "C", "judgment": dai.NOT_EVALUABLE},
    ]
    assert [c["id"] for c in dai._pick(cards, 2)] == ["A1", "B1"]
    assert [c["id"] for c in dai._pick(cards, 9)] == ["A1", "B1", "A2"]


def test_devil_messages_include_thesis_as_text() -> None:
    pack = build_card_pack(sample_card(), 3)
    msgs = dai.devil_messages(pack, "(compro, 2026-12-01) Margini in crescita")
    assert "testo dell'utente" in msgs[0]["content"] and "Margini in crescita" in msgs[0]["content"]


@pytest.mark.parametrize("kind", ["commento", "avvocato", "prova"])
def test_make_request(kind: str) -> None:
    from iip.config import Settings

    s = Settings(database_url="postgresql+psycopg://x@localhost/x")
    r = dai.make_request(kind, SONNET, s, [{"role": "user", "content": "x"}])
    assert r.max_tokens == (
        s.ai_devil_max_tokens if kind == "avvocato" else s.ai_comment_max_tokens
    )
    assert r.schema is dai.SCHEMAS[kind]


def test_final_verdict_is_validated() -> None:
    pack = build_card_pack(sample_card(), 3)
    texts = {e.id: e.text for e in pack.evidence}
    out = good_comment(texts)
    assert validate(dai.CommentoScheda.model_validate(out), pack).ok
    out["conclusione"] = statement("Diventa interessante sotto 12,34 USD.", ["prezzo"], "calcolo")
    res = validate(dai.CommentoScheda.model_validate(out), pack)
    assert [v.where for v in res.violations] == ["conclusione"]
    stripped = dai.strip_invalid(dai.CommentoScheda.model_validate(out), res, pack)
    assert "rimossa" in stripped.conclusione.testo  # type: ignore[attr-defined]
    with pytest.raises(ValueError):
        dai.CommentoScheda.model_validate(dict(out, verdetto="Compra"))


def test_pack_has_action_and_tranches() -> None:
    by = build_card_pack(sample_card(), 3).by_id()
    assert by["azione_modello"].text == "Compra a scaglioni"
    # volatilita' 21% -> passo 7%; qualita' alta -> 35/25/20/20; Bear 80 = ingresso
    assert by["scaglione.1"].text == "da 80,00 USD a 74,40 USD: 35% della posizione, raggiunto"
    assert by["scaglione.2"].text == (
        "da 74,40 USD a 68,80 USD: 25% della posizione, non raggiunto, sotto il Bear"
    )
    assert by["scaglione.4"].text.startswith("sotto 63,20 USD: 20% della posizione")
    assert "passo 7,0%" in by["scaglioni_regola"].text
    assert by["scaglione.1"].category.value == "ipotesi"


def test_action_cannot_be_more_aggressive_than_model() -> None:
    card = sample_card(price=95.0)  # sopra l'ingresso di oltre il 10%: non comprare
    pack = build_card_pack(card, 3)
    texts = {e.id: e.text for e in pack.evidence}
    assert texts["azione_modello"] == "Non comprare"
    out = dai.CommentoScheda.model_validate(dict(good_comment(texts), azione="Compra a scaglioni"))
    capped, note = dai.cap_action(out, pack)
    assert capped.azione == "Non comprare" and note  # type: ignore[attr-defined]
    # piu' prudente: resta
    buy = build_card_pack(sample_card(), 3)
    ok, none = dai.cap_action(dai.CommentoScheda.model_validate(good_comment(texts)), buy)
    assert ok.azione == "Verifica" and none is None  # type: ignore[attr-defined]
