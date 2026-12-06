"""AI Research Analyst: interpreta una valutazione gia' calcolata (ADR 0010).

Flusso: pacchetto di evidenze dal calc_run -> controllo del limite di spesa mensile ->
richiesta a Claude -> validatore. Se il validatore trova errori, Claude riceve l'elenco e
ha un secondo tentativo; se sbaglia ancora, le affermazioni non valide vengono tolte e
l'analisi resta marcata 'partial'. Tutto viene registrato in ai_analysis, costo compreso.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict

from iip.ai.client import LlmClient, LlmReply, cost_usd
from iip.ai.evidence import EvidencePack, build_pack
from iip.ai.validator import ValidationResult, strip_invalid, validate
from iip.db.repository import Repository
from iip.db.schema import AiAnalysisRow

PROMPT_VERSION = "1"
VALUATION_MODEL = "dcf_fcff"
COMPARABLES_MODEL = "multiples"

SYSTEM_PROMPT = """Sei l'analista di ricerca di una piattaforma personale di analisi degli \
investimenti. Scrivi in italiano semplice, per una persona che non e' un'analista \
professionista.

Ricevi un pacchetto di evidenze gia' calcolate dalla piattaforma: dati ufficiali o \
osservati, calcoli e ipotesi. Il tuo compito e' interpretarle: spiegare cosa dicono, \
cosa le sostiene, dove sono fragili e cosa conviene tenere d'occhio.

Regole sui numeri, verificate automaticamente da un validatore che rifiuta la risposta:
- Usa solo numeri presenti nel campo "testo" (o nella "descrizione") delle evidenze, \
copiati carattere per carattere, con la stessa formattazione (es. "8,4%", "182,35 USD", \
"391,04 mld USD").
- Ogni affermazione che contiene un numero deve elencare in "evidenze" gli id da cui \
quel numero proviene.
- Non calcolare numeri nuovi: niente differenze, medie, arrotondamenti, conversioni o \
percentuali tue. Se un confronto serve, descrivilo a parole ("sopra", "molto sotto").
- Scrivi le quantita' piccole a parole ("tre scenari", "il primo anno").

Regole sulla natura delle affermazioni:
- "dato" solo per evidenze di categoria dato; "calcolo" per risultati della piattaforma; \
"ipotesi" quando l'affermazione dipende da un'ipotesi; "interpretazione" per il tuo \
giudizio. Non presentare mai un'ipotesi o un calcolo come un dato.
- Una societa' di qualita' non e' automaticamente un investimento interessante a \
qualsiasi prezzo: tieni separati la qualita' dell'azienda e il prezzo.
- Il valore del DCF dipende dalle ipotesi dello scenario: dillo quando lo citi.

Confidenza: scegli "bassa", "media" o "alta" senza superare "confidenza_massima" del \
pacchetto, e motivala usando i "motivi_confidenza".

Non dare raccomandazioni di acquisto o vendita, non indicare prezzi obiettivo e non \
promettere rendimenti: e' uno strumento di ricerca, non consulenza finanziaria. Se le \
evidenze non bastano per dire qualcosa, scrivilo in "limiti_dei_dati"."""


class BudgetExceededError(Exception):
    pass


class AnalysisOutcome(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: int
    status: str
    output: dict[str, Any] | None
    validation: dict[str, Any]
    cost_usd: float


def month_start(now: datetime) -> datetime:
    n = now.astimezone(UTC)
    return datetime(n.year, n.month, 1, tzinfo=UTC)


def worst_case_cost(client: LlmClient, pack_chars: int) -> Decimal:
    """Costo massimo di un tentativo: ingresso stimato per eccesso (3 caratteri per token,
    piu' il prompt di sistema) e uscita al tetto di max_tokens."""
    est_in = (pack_chars + len(SYSTEM_PROMPT)) // 3 + 500
    return cost_usd(client.model, est_in, client.max_tokens)


def _feedback(result: ValidationResult) -> str:
    lines = [f"- {v.where}: {v.rule} ({v.detail})" for v in result.violations]
    return (
        "Il validatore ha rifiutato queste affermazioni:\n"
        + "\n".join(lines)
        + "\nRiscrivi l'intera analisi correggendole: cita le evidenze giuste, copia i numeri "
        "esattamente dal campo testo, oppure togli i numeri."
    )


def load_pack(repo: Repository, calc_run_id: int, comparables_run_id: int | None) -> EvidencePack:
    run = repo.calc_run(calc_run_id)
    if run is None or run.output is None:
        raise LookupError(f"calcolo {calc_run_id} inesistente")
    if run.model_name != VALUATION_MODEL:
        raise ValueError(f"il calcolo {calc_run_id} non e' una valutazione DCF")
    comp_out = None
    if comparables_run_id is not None:
        comp = repo.calc_run(comparables_run_id)
        if comp is None or comp.output is None or comp.model_name != COMPARABLES_MODEL:
            raise ValueError(f"il calcolo {comparables_run_id} non e' un confronto per multipli")
        comp_out = comp.output
    return build_pack(run.output, calc_run_id, comp_out, comparables_run_id)


def run_analysis(
    repo: Repository,
    client: LlmClient,
    calc_run_id: int,
    monthly_budget_usd: Decimal,
    now: Callable[[], datetime],
    comparables_run_id: int | None = None,
) -> AnalysisOutcome:
    pack = load_pack(repo, calc_run_id, comparables_run_id)
    prompt = pack.for_prompt()
    spent = repo.ai_spend_since(month_start(now()))
    # Due tentativi possibili: si parte solo se anche il caso peggiore sta nel limite.
    worst = 2 * worst_case_cost(client, len(prompt))
    if spent + worst > monthly_budget_usd:
        raise BudgetExceededError(
            f"limite mensile di {monthly_budget_usd} USD: spesi {spent:.2f}, "
            f"un'analisi puo' costare fino a {worst:.2f}"
        )
    messages: list[dict[str, Any]] = [
        {
            "role": "user",
            "content": "Pacchetto di evidenze (JSON):\n" + prompt + "\n\nScrivi l'analisi.",
        }
    ]
    replies: list[LlmReply] = []
    reply = client.analyze(SYSTEM_PROMPT, messages)
    replies.append(reply)
    result = validate(reply.analysis, pack) if reply.analysis else None
    attempts: list[dict[str, Any]] = []
    if reply.analysis is not None and result is not None and not result.ok:
        attempts.append(result.model_dump(mode="json"))
        messages += [
            {"role": "assistant", "content": reply.analysis.model_dump_json()},
            {"role": "user", "content": _feedback(result)},
        ]
        retry = client.analyze(SYSTEM_PROMPT, messages)
        replies.append(retry)
        if retry.analysis is not None:  # se il secondo tentativo fallisce, resta il primo
            reply, result = retry, validate(retry.analysis, pack)

    analysis = reply.analysis
    if reply.error:
        status = "error"
    elif analysis is None:
        status = "refused" if reply.stop_reason == "refusal" else "error"
    elif result is not None and result.ok:
        status = "validated"
    else:
        assert result is not None  # noqa: S101 - analysis presente implica result
        analysis = strip_invalid(analysis, result, pack)
        status = "partial"
    in_tok = sum(r.input_tokens for r in replies)
    out_tok = sum(r.output_tokens for r in replies)
    cost = sum((cost_usd(r.model, r.input_tokens, r.output_tokens) for r in replies), Decimal(0))
    validation = {
        "final": result.model_dump(mode="json") if result else None,
        "earlier_attempts": attempts,
        "attempts": len(replies),
        "error": reply.error,
        "stop_reason": reply.stop_reason,
        "confidence_ceiling": pack.confidence_ceiling,
        "confidence_reasons": list(pack.confidence_reasons),
    }
    output = analysis.model_dump(mode="json") if analysis else None
    row_id = repo.save_ai_analysis(
        AiAnalysisRow(
            calc_run_id=calc_run_id,
            created_at=now(),
            model=reply.model,
            prompt_version=PROMPT_VERSION,
            status=status,
            evidence_pack=pack.model_dump(mode="json"),
            output=output,
            validation=validation,
            input_tokens=in_tok,
            output_tokens=out_tok,
            cost_usd=cost.quantize(Decimal("0.000001")),
        )
    )
    return AnalysisOutcome(
        id=row_id, status=status, output=output, validation=validation, cost_usd=float(cost)
    )
