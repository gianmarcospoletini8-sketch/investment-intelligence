"""Collegamento all'API di Claude. E' l'unico modulo della piattaforma che parla con Claude.

Claude riceve solo il pacchetto di evidenze e non ha strumenti: non puo' leggere il
database, navigare o eseguire azioni (ADR 0004). La risposta e' un output strutturato
(schema ``AnalisiAI``) che poi passa dal validatore dei numeri.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, Protocol

import anthropic
from pydantic import BaseModel, ConfigDict, ValidationError

from iip.ai.schema import AnalisiAI

# Prezzi di listino in dollari per milione di token (ingresso, uscita), dicembre 2026.
# Servono a stimare la spesa per il limite mensile: la fattura ufficiale resta quella di
# Anthropic. Un modello non in tabella usa il prezzo piu' alto, per prudenza.
PRICES_USD_PER_MTOK: dict[str, tuple[Decimal, Decimal]] = {
    "claude-opus-5-5": (Decimal("4"), Decimal("20")),
    "claude-sonnet-5-5": (Decimal("2"), Decimal("10")),
    "claude-haiku-5-5": (Decimal("0.10"), Decimal("0.50")),
}
_FALLBACK_PRICE = (Decimal("10"), Decimal("50"))
# Instradamento automatico verso un altro modello se il primo rifiuta per i filtri di
# sicurezza (falsi positivi possibili su testi finanziari): parametro lato server.
FALLBACK_BETA = "server-side-fallback-2026-07-01"


def cost_usd(model: str, input_tokens: int, output_tokens: int) -> Decimal:
    p_in, p_out = PRICES_USD_PER_MTOK.get(model, _FALLBACK_PRICE)
    return (p_in * input_tokens + p_out * output_tokens) / Decimal(1_000_000)


class LlmReply(BaseModel):
    model_config = ConfigDict(frozen=True)

    analysis: AnalisiAI | None
    stop_reason: str | None
    model: str
    input_tokens: int
    output_tokens: int
    error: str | None = None


class LlmClient(Protocol):
    model: str
    max_tokens: int

    def analyze(self, system: str, messages: list[dict[str, Any]]) -> LlmReply: ...


class AnthropicClient:
    def __init__(self, api_key: str, model: str, effort: str, max_tokens: int = 16000) -> None:
        if not api_key:
            raise ValueError("chiave dell'API di Claude mancante: IIP_ANTHROPIC_API_KEY nel .env")
        self._client = anthropic.Anthropic(api_key=api_key, timeout=300.0, max_retries=2)
        self.model, self.effort, self.max_tokens = model, effort, max_tokens

    def analyze(self, system: str, messages: list[dict[str, Any]]) -> LlmReply:
        try:
            resp = self._client.messages.parse(
                model=self.model,
                max_tokens=self.max_tokens,
                system=system,
                messages=messages,  # type: ignore[arg-type]
                output_format=AnalisiAI,
                output_config={"effort": self.effort},  # type: ignore[arg-type]
                extra_headers={"anthropic-beta": FALLBACK_BETA},
                extra_body={"fallbacks": "default"},
            )
        except anthropic.AuthenticationError:
            return self._error("chiave dell'API di Claude non valida")
        except anthropic.PermissionDeniedError:
            return self._error("la chiave non ha accesso a questo modello")
        except anthropic.RateLimitError:
            return self._error("limite di richieste raggiunto: riprovare tra qualche minuto")
        except anthropic.BadRequestError as exc:
            return self._error(f"richiesta rifiutata dall'API: {exc.message}")
        except anthropic.APIStatusError as exc:
            return self._error(f"errore dell'API di Claude ({exc.status_code})")
        except anthropic.APIConnectionError:
            return self._error("Claude non raggiungibile: controllare la connessione")
        except ValidationError as exc:
            return self._error(f"risposta non conforme allo schema: {exc.error_count()} errori")
        analysis = None if resp.stop_reason == "refusal" else resp.parsed_output
        return LlmReply(
            analysis=analysis,
            stop_reason=resp.stop_reason,
            model=resp.model,
            input_tokens=resp.usage.input_tokens or 0,
            output_tokens=resp.usage.output_tokens or 0,
        )

    def _error(self, msg: str) -> LlmReply:
        return LlmReply(
            analysis=None,
            stop_reason=None,
            model=self.model,
            input_tokens=0,
            output_tokens=0,
            error=msg,
        )
