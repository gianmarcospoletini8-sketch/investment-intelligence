"""Collegamento a Claude per i testi della Fase 5 (ADR 0029).

Rispetto al client della Fase 2 (``client.py``, che resta per l'analisi approfondita):
- **modello per compito**: chi chiama sceglie modello e sforzo (Haiku, Sonnet, Opus);
- **prompt caching**: le istruzioni fisse stanno nel prompt di sistema con un punto di
  cache, identiche a ogni chiamata (si pagano circa un decimo quando vengono rilette);
- **invio in blocco** (Batch API): meta' prezzo, risposta entro 24 ore;
- **costo con la cache**: token letti e scritti in cache contati a parte.

Ogni risposta e' un output strutturato (schema Pydantic) che poi passa dal validatore
dei numeri. Claude non ha strumenti e vede solo il pacchetto di evidenze.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Protocol

import anthropic
from pydantic import BaseModel, ConfigDict, ValidationError

HAIKU = "claude-haiku-5-5"
SONNET = "claude-sonnet-5-5"
OPUS = "claude-opus-5-5"


@dataclass(frozen=True)
class Price:
    """Listino in dollari per milione di token (dicembre 2026)."""

    input: Decimal
    output: Decimal
    cache_read: Decimal
    cache_write: Decimal  # scrittura in cache a 5 minuti (1,25 volte l'ingresso)


PRICES: dict[str, Price] = {
    OPUS: Price(Decimal("4"), Decimal("20"), Decimal("0.20"), Decimal("5")),
    SONNET: Price(Decimal("2"), Decimal("10"), Decimal("0.10"), Decimal("2.5")),
    HAIKU: Price(Decimal("0.10"), Decimal("0.50"), Decimal("0.01"), Decimal("0.125")),
}
# Un modello non in tabella usa un prezzo alto, per prudenza sul limite di spesa.
FALLBACK_PRICE = Price(Decimal("10"), Decimal("50"), Decimal("1"), Decimal("12.5"))
BATCH_DISCOUNT = Decimal("0.5")
# Reinstradamento lato server se il modello rifiuta per i filtri di sicurezza (falsi
# positivi possibili su testi finanziari). Solo per le richieste immediate: Haiku e la
# Batch API non lo accettano.
FALLBACK_BETA = "server-side-fallback-2026-07-01"
FALLBACK_MODELS = frozenset({OPUS})


class Usage(BaseModel):
    model_config = ConfigDict(frozen=True)

    input_tokens: int = 0  # non letti dalla cache
    output_tokens: int = 0  # compreso il ragionamento
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0

    def __add__(self, other: Usage) -> Usage:
        return Usage(
            input_tokens=self.input_tokens + other.input_tokens,
            output_tokens=self.output_tokens + other.output_tokens,
            cache_read_tokens=self.cache_read_tokens + other.cache_read_tokens,
            cache_write_tokens=self.cache_write_tokens + other.cache_write_tokens,
        )


def cost_usd(model: str, usage: Usage, batch: bool = False) -> Decimal:
    p = PRICES.get(model, FALLBACK_PRICE)
    total = (
        p.input * usage.input_tokens
        + p.output * usage.output_tokens
        + p.cache_read * usage.cache_read_tokens
        + p.cache_write * usage.cache_write_tokens
    ) / Decimal(1_000_000)
    return total * BATCH_DISCOUNT if batch else total


def worst_case_usd(model: str, prompt_chars: int, max_tokens: int, batch: bool = False) -> Decimal:
    """Costo massimo di una richiesta: ingresso stimato per eccesso (3 caratteri per token,
    tutto come scrittura in cache) e uscita al tetto di ``max_tokens``."""
    est_in = prompt_chars // 3 + 500
    return cost_usd(model, Usage(cache_write_tokens=est_in, output_tokens=max_tokens), batch)


class Reply(BaseModel):
    """Esito di una richiesta: ``output`` e' il JSON gia' conforme allo schema, oppure None
    con ``error`` o ``stop_reason`` = 'refusal'."""

    model_config = ConfigDict(frozen=True)

    output: dict[str, Any] | None
    stop_reason: str | None
    model: str
    usage: Usage
    error: str | None = None


@dataclass(frozen=True)
class Request:
    """Una richiesta: istruzioni fisse (in cache), messaggi, schema della risposta."""

    model: str
    effort: str
    max_tokens: int
    system: str
    messages: list[dict[str, Any]]
    schema: type[BaseModel]
    # Ragionamento: None = quello del modello (adattivo). La classificazione delle notizie
    # lo spegne ({"type": "disabled"}, ammesso da Haiku 5.5 fino allo sforzo "high").
    thinking: dict[str, Any] | None = None

    def prompt_chars(self) -> int:
        return len(self.system) + sum(len(json.dumps(m, ensure_ascii=False)) for m in self.messages)


class BatchState(BaseModel):
    model_config = ConfigDict(frozen=True)

    ended: bool
    status: str
    error: str | None = None


class StructuredClient(Protocol):
    def call(self, req: Request) -> Reply: ...

    def submit(self, items: dict[str, Request]) -> str: ...

    def state(self, batch_id: str) -> BatchState: ...

    def results(self, batch_id: str, items: dict[str, Request]) -> dict[str, Reply]: ...


def _params(req: Request, immediate: bool) -> dict[str, Any]:
    params: dict[str, Any] = {
        "model": req.model,
        "max_tokens": req.max_tokens,
        # Le istruzioni fisse sono identiche per ogni titolo: punto di cache su di esse.
        "system": [{"type": "text", "text": req.system, "cache_control": {"type": "ephemeral"}}],
        "messages": req.messages,
        "output_config": {
            "effort": req.effort,
            "format": {"type": "json_schema", "schema": anthropic.transform_schema(req.schema)},
        },
    }
    if req.thinking is not None:
        params["thinking"] = req.thinking
    if immediate and req.model in FALLBACK_MODELS:
        params["extra_headers"] = {"anthropic-beta": FALLBACK_BETA}
        params["extra_body"] = {"fallbacks": "default"}
    return params


def _usage(u: Any) -> Usage:
    return Usage(
        input_tokens=getattr(u, "input_tokens", 0) or 0,
        output_tokens=getattr(u, "output_tokens", 0) or 0,
        cache_read_tokens=getattr(u, "cache_read_input_tokens", 0) or 0,
        cache_write_tokens=getattr(u, "cache_creation_input_tokens", 0) or 0,
    )


def parse_message(msg: Any, req: Request) -> Reply:
    """Messaggio dell'API -> Reply, con il testo JSON validato sullo schema."""
    usage = _usage(msg.usage)
    if msg.stop_reason == "refusal":
        return Reply(output=None, stop_reason="refusal", model=msg.model, usage=usage)
    text = "".join(getattr(b, "text", "") for b in msg.content if b.type == "text")
    if msg.stop_reason == "max_tokens":
        return Reply(
            output=None,
            stop_reason="max_tokens",
            model=msg.model,
            usage=usage,
            error="risposta troncata: limite di lunghezza raggiunto",
        )
    try:
        out = req.schema.model_validate_json(text).model_dump(mode="json")
    except ValidationError as exc:
        return Reply(
            output=None,
            stop_reason=msg.stop_reason,
            model=msg.model,
            usage=usage,
            error=f"risposta non conforme allo schema: {exc.error_count()} errori",
        )
    return Reply(output=out, stop_reason=msg.stop_reason, model=msg.model, usage=usage)


def error_reply(model: str, msg: str) -> Reply:
    return Reply(output=None, stop_reason=None, model=model, usage=Usage(), error=msg)


def _api_error(exc: Exception) -> str:
    if isinstance(exc, anthropic.AuthenticationError):
        return "chiave dell'API di Claude non valida o scaduta"
    if isinstance(exc, anthropic.PermissionDeniedError):
        return "la chiave non ha accesso a questo modello"
    if isinstance(exc, anthropic.RateLimitError):
        return "limite di richieste raggiunto: riprovare tra qualche minuto"
    if isinstance(exc, anthropic.BadRequestError):
        return f"richiesta rifiutata dall'API: {exc.message}"
    if isinstance(exc, anthropic.APIStatusError):
        return f"errore dell'API di Claude ({exc.status_code})"
    if isinstance(exc, anthropic.APIConnectionError):
        return "Claude non raggiungibile: controllare la connessione"
    raise exc


class AnthropicStructured:
    """Implementazione reale: e' l'unico punto della Fase 5 che parla con Claude."""

    def __init__(self, api_key: str) -> None:
        if not api_key:
            raise ValueError("chiave dell'API di Claude mancante: IIP_ANTHROPIC_API_KEY nel .env")
        self._client = anthropic.Anthropic(api_key=api_key, timeout=600.0, max_retries=2)

    def call(self, req: Request) -> Reply:
        try:
            msg = self._client.messages.create(**_params(req, immediate=True))
        except anthropic.APIError as exc:
            return error_reply(req.model, _api_error(exc))
        return parse_message(msg, req)

    def submit(self, items: dict[str, Request]) -> str:
        requests = [
            {"custom_id": cid, "params": _params(r, immediate=False)} for cid, r in items.items()
        ]
        batch = self._client.messages.batches.create(requests=requests)  # type: ignore[arg-type]
        return batch.id

    def state(self, batch_id: str) -> BatchState:
        try:
            b = self._client.messages.batches.retrieve(batch_id)
        except anthropic.APIError as exc:
            return BatchState(ended=False, status="sconosciuto", error=_api_error(exc))
        return BatchState(ended=b.processing_status == "ended", status=b.processing_status)

    def results(self, batch_id: str, items: dict[str, Request]) -> dict[str, Reply]:
        out: dict[str, Reply] = {}
        for r in self._client.messages.batches.results(batch_id):
            req = items.get(r.custom_id)
            if req is None:
                continue
            res = r.result
            if res.type == "succeeded":
                out[r.custom_id] = parse_message(res.message, req)
            elif res.type == "errored":
                out[r.custom_id] = error_reply(
                    req.model, f"errore nel blocco: {res.error.error.type}"
                )
            else:
                out[r.custom_id] = error_reply(req.model, f"richiesta {res.type} nel blocco")
        return out
