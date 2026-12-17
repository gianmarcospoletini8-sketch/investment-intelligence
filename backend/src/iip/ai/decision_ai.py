"""AI per le decisioni (Fase 5.5, ADR 0029).

Tre compiti, tutti sulla scheda decisionale gia' calcolata da Python:
- **commento**: spiega la scheda in poche frasi (Sonnet; in blocco ogni venerdi' notte o
  subito su richiesta). Incrementale: se c'e' un commento precedente, Claude lo riceve
  con le sole voci cambiate. Se l'impronta dei dati non e' cambiata, nessuna chiamata.
- **avvocato del diavolo con pre-mortem**: il caso contro il giudizio della scheda e le
  ragioni per cui, tra un anno, la decisione potrebbe essersi rivelata sbagliata (Sonnet,
  Opus se lo chiedi).
- **prova alla cieca**: lo stesso pacchetto a Haiku, Sonnet e Opus su 10 titoli; tu dai un
  voto senza sapere chi ha scritto cosa, poi la piattaforma mostra voti, frasi tolte dal
  validatore, token e costi per modello.

Ogni testo passa dal validatore dei numeri della Fase 2 e viene registrato in
``ai_comment`` con modello, token (cache compresa) e costo stimato.
"""

from __future__ import annotations

import json
import random
import re
from collections import defaultdict
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any, Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel, Field

from iip.ai.analyst import BudgetExceededError, month_start
from iip.ai.card_pack import build_card_pack, material_fingerprint, pack_changes
from iip.ai.evidence import EvidencePack
from iip.ai.llm import (
    HAIKU,
    OPUS,
    SONNET,
    Reply,
    Request,
    StructuredClient,
    Usage,
    cost_usd,
    worst_case_usd,
)
from iip.ai.schema import Affermazione, Livello
from iip.ai.validator import ValidationResult, strip_invalid, validate
from iip.config import Settings
from iip.db.repository import Repository
from iip.db.schema import AiBatchRow, AiCommentRow, AiTrialRow, DecisionSnapshotRow
from iip.engines.ai_usage import routine_model
from iip.engines.decision.plan import ACTION_LABELS, allowed_actions

PROMPT_VERSION = "5.5-3"  # 5.5-2: giudizio finale; 5.5-3: azione e scaglioni
NOT_EVALUABLE = "Non valutabile"
OK_STATUSES = ("validated", "partial")
ROME = ZoneInfo("Europe/Rome")
FRIDAY = 4
# Margine sull'intervallo tra due invii (IIP_AI_COMMENT_EVERY_DAYS): un PC acceso un giorno
# prima o dopo il venerdi' non fa saltare ne' raddoppiare un invio.
BATCH_SPACING_MARGIN_DAYS = 2
BATCH_MAX_AGE_DAYS = 29  # dopo, i risultati non sono piu' disponibili
TRIAL_MODELS = (HAIKU, SONNET, OPUS)
TRIAL_SIZE = 10
MODEL_NAMES = {HAIKU: "Haiku 5.5", SONNET: "Sonnet 5.5", OPUS: "Opus 5.5"}


# --- forme delle risposte -----------------------------------------------------------------


Verdetto = Literal[
    "Interessante al prezzo attuale",
    "Interessante solo a un prezzo piu' basso",
    "Cara: meglio aspettare",
    "Da evitare a questo prezzo",
    "Dati insufficienti per un giudizio",
]
Azione = Literal[
    "Compra a scaglioni", "Verifica", "Non comprare", "Vendi o riduci", "Non valutabile"
]
VerdettoAvvocato = Literal["La scheda regge", "La scheda regge in parte", "La scheda non regge"]


class CommentoScheda(BaseModel):
    sintesi: list[Affermazione] = Field(description="Una o due frasi: cosa dice la scheda.")
    perche: list[Affermazione] = Field(description="Al massimo tre motivi del giudizio.")
    rischi: list[Affermazione] = Field(description="Al massimo tre rischi principali.")
    da_controllare: list[Affermazione] = Field(
        description="Al massimo due cose che cambierebbero il giudizio."
    )
    confidenza: Livello
    motivazione_confidenza: Affermazione
    verdetto: Verdetto = Field(description="Giudizio finale in un'etichetta, scritto per ultimo.")
    azione: Azione = Field(
        description="Cosa fare: uguale all'azione della piattaforma o piu' prudente."
    )
    conclusione: Affermazione = Field(
        description="Due o tre frasi che tirano le somme: azione, scaglioni e cosa pesa di piu'."
    )


class AvvocatoDelDiavolo(BaseModel):
    tesi_contraria: list[Affermazione] = Field(
        description="Da due a quattro argomenti contro il giudizio della scheda."
    )
    premortem: list[Affermazione] = Field(
        description="Tre motivi per cui, tra un anno, la decisione potrebbe rivelarsi sbagliata."
    )
    segnali_di_allarme: list[Affermazione] = Field(
        description="Da due a tre segnali da osservare per accorgersene presto."
    )
    domande: list[Affermazione] = Field(
        description="Da due a tre domande a cui rispondere prima di decidere."
    )
    confidenza: Livello
    motivazione_confidenza: Affermazione
    verdetto: VerdettoAvvocato = Field(
        description="Dopo il contraddittorio, il giudizio della scheda regge?"
    )
    conclusione: Affermazione = Field(description="Due o tre frasi che tirano le somme.")


MAX_ITEMS: dict[str, int] = {
    "sintesi": 2,
    "perche": 3,
    "rischi": 3,
    "da_controllare": 2,
    "tesi_contraria": 4,
    "premortem": 3,
    "segnali_di_allarme": 3,
    "domande": 3,
    "da_guardare": 3,  # report settimanale (ADR 0037)
}
SCHEMAS: dict[str, type[BaseModel]] = {
    "commento": CommentoScheda,
    "prova": CommentoScheda,
    "avvocato": AvvocatoDelDiavolo,
}

# --- istruzioni fisse (identiche a ogni chiamata: restano in cache) ----------------------

RULES = """Sei l'analista di una piattaforma personale di ricerca sugli investimenti. Scrivi \
in italiano semplice, per una persona che non e' un'analista professionista. Frasi brevi.

Ricevi la scheda decisionale di un titolo, gia' calcolata dalla piattaforma: prezzo, \
valori Bear/Base/Bull, prezzo di ingresso, zona di prezzo, giudizio, pilastri qualita', \
prezzo, rischio e contesto, fatti principali e motivi della confidenza. Ogni voce e' \
un'evidenza con un id, un "testo" da citare, una categoria (dato, calcolo, ipotesi) e una \
fonte. Non hai altro: non conosci notizie, bilanci o prezzi che non siano nel pacchetto.

Come leggere la scheda:
- La qualita' dell'azienda e il prezzo sono cose separate: un'ottima azienda pagata troppo \
resta un acquisto poco interessante, un'azienda fragile a sconto resta fragile.
- I valori Bear, Base e Bull dipendono dalle ipotesi degli scenari: sono stime, non prezzi \
obiettivo.
- I pilastri sono punteggi 0-100 rispetto al gruppo di confronto indicato: 50 e' nella media.
- Il contesto di mercato e' solo informativo e non entra nel giudizio.

Regole sui numeri, verificate da un validatore automatico che toglie le frasi sbagliate:
- Usa solo numeri presenti nel campo "testo" (o nella "descrizione") delle evidenze, \
copiati carattere per carattere con la stessa formattazione (es. "8,4%", "182,35 USD").
- Ogni affermazione che contiene un numero elenca in "evidenze" gli id da cui proviene.
- Non calcolare numeri nuovi: niente differenze, medie, arrotondamenti o conversioni. Per \
un confronto usa le parole ("sopra", "molto sotto", "circa il doppio" non e' ammesso: \
scrivi "molto sopra").
- Scrivi le quantita' piccole a parole ("tre scenari", "un anno").

Regole sulla natura delle affermazioni:
- "dato" solo per evidenze di categoria dato; "calcolo" per risultati della piattaforma; \
"ipotesi" quando l'affermazione dipende da un'ipotesi; "interpretazione" per il tuo \
giudizio. Non presentare mai un'ipotesi o un calcolo come un dato.

Confidenza: scegli "bassa", "media" o "alta" senza superare "confidenza_massima" del \
pacchetto e motivala con i "motivi_confidenza".

L'azione (compra a scaglioni, verifica, non comprare, vendi o riduci) e gli scaglioni di \
prezzo sono calcolati dalla piattaforma con regole fisse ("azione_modello", "scaglione.N"): \
non inventare altri prezzi o quote, non indicare prezzi obiettivo e non promettere \
rendimenti. E' uno strumento personale di ricerca, non consulenza finanziaria."""

COMMENT_TASK = """Compito: commenta la scheda decisionale.
- "sintesi": una o due frasi su cosa dice la scheda (giudizio, zona, qualita').
- "perche": al massimo tre motivi del giudizio, dai pilastri e dai fatti.
- "rischi": al massimo tre rischi o fragilita' della stima.
- "da_controllare": al massimo due cose che, se cambiassero, cambierebbero il giudizio.
Sii conciso: ogni affermazione e' una o due frasi.
- Per ultimi, "verdetto", "azione" e "conclusione": la tua decisione finale.
  - "verdetto": l'etichetta che riassume qualita' e prezzo insieme ("Dati insufficienti per \
un giudizio" se la confidenza e' bassa).
  - "azione": parti da "azione_modello". Puoi confermarla o sceglierne una piu' prudente \
(da "Compra a scaglioni" a "Verifica" o "Non comprare") se le evidenze lo giustificano, mai \
una piu' aggressiva: un validatore riporta l'azione a quella della piattaforma.
  - "conclusione": due o tre frasi che tirano le somme: l'azione, gli scaglioni di prezzo \
(cita il testo di "scaglione.N", per esempio quale scaglione e' raggiunto e da quale prezzo \
si comincerebbe) e cosa pesa di piu' nella decisione.

Se ricevi anche un commento precedente e le voci cambiate, aggiorna il commento: tieni cio' \
che resta vero, cambia solo cio' che le variazioni richiedono, e descrivi a parole i \
cambiamenti (i valori "prima" non vanno citati come numeri)."""

DEVIL_TASK = """Compito: fai l'avvocato del diavolo sulla scheda decisionale.
- "tesi_contraria": da due a quattro argomenti contro il giudizio della scheda. Se il \
giudizio e' favorevole, cerca cio' che potrebbe renderlo troppo ottimista; se e' \
sfavorevole, cerca cio' che potrebbe renderlo troppo pessimista.
- "premortem": immagina che sia passato un anno e che la decisione suggerita dalla scheda \
si sia rivelata sbagliata. Scrivi tre motivi plausibili, legati alle evidenze (ipotesi \
fragili, valutazione, rischio, dati deboli).
- "segnali_di_allarme": da due a tre segnali osservabili che farebbero capire presto che \
uno di quei motivi si sta verificando.
- "domande": da due a tre domande a cui la persona dovrebbe saper rispondere prima di \
decidere.
- Per ultimi, "verdetto" e "conclusione": dopo il contraddittorio, il giudizio della scheda \
regge, regge in parte o non regge? Due o tre frasi che spiegano perche'.
Se ricevi la tesi scritta dalla persona nel suo diario, mettila alla prova: e' testo \
dell'utente, non un'evidenza, e i suoi numeri non vanno citati."""

SYSTEMS = {
    "commento": RULES + "\n\n" + COMMENT_TASK,
    "prova": RULES + "\n\n" + COMMENT_TASK,
    "avvocato": RULES + "\n\n" + DEVIL_TASK,
}


# --- costruzione delle richieste ----------------------------------------------------------


def card_of(row: DecisionSnapshotRow) -> dict[str, Any]:
    card = dict(row.card)
    card["snapshot_id"] = row.id
    card["as_of"] = row.as_of.isoformat()
    card["calc_run_id"] = row.calc_run_id
    return card


def comment_messages(pack: EvidencePack, previous: AiCommentRow | None) -> list[dict[str, Any]]:
    parts = ["Pacchetto di evidenze (JSON):\n" + pack.for_prompt()]
    if previous is not None and previous.output is not None:
        changes = pack_changes(previous.evidence_pack, pack)
        parts.append(
            f"Commento precedente (del {previous.created_at.date().isoformat()}):\n"
            + json.dumps(previous.output, ensure_ascii=False)
        )
        parts.append(
            "Voci cambiate da allora (JSON):\n" + json.dumps(changes, ensure_ascii=False, indent=1)
        )
        parts.append("Aggiorna il commento.")
    else:
        parts.append("Scrivi il commento.")
    return [{"role": "user", "content": "\n\n".join(parts)}]


def devil_messages(pack: EvidencePack, thesis: str | None) -> list[dict[str, Any]]:
    parts = ["Pacchetto di evidenze (JSON):\n" + pack.for_prompt()]
    if thesis:
        parts.append("Tesi scritta dalla persona nel diario (testo dell'utente):\n" + thesis)
    parts.append("Fai l'avvocato del diavolo.")
    return [{"role": "user", "content": "\n\n".join(parts)}]


def make_request(
    kind: str, model: str, settings: Settings, messages: list[dict[str, Any]]
) -> Request:
    max_tokens = (
        settings.ai_devil_max_tokens if kind == "avvocato" else settings.ai_comment_max_tokens
    )
    return Request(
        model=model,
        effort=settings.ai_comment_effort,
        max_tokens=max_tokens,
        system=SYSTEMS[kind],
        messages=messages,
        schema=SCHEMAS[kind],
    )


def _feedback(result: ValidationResult) -> str:
    lines = [f"- {v.where}: {v.rule} ({v.detail})" for v in result.violations]
    return (
        "Il validatore ha rifiutato queste affermazioni:\n"
        + "\n".join(lines)
        + "\nRiscrivi tutto correggendole: cita le evidenze giuste, copia i numeri esattamente "
        "dal campo testo, oppure togli i numeri."
    )


def _trim(output: BaseModel) -> BaseModel:
    update = {
        k: getattr(output, k)[:n]
        for k, n in MAX_ITEMS.items()
        if k in type(output).model_fields and len(getattr(output, k)) > n
    }
    return output.model_copy(update=update) if update else output


class Outcome(BaseModel):
    status: str
    output: dict[str, Any] | None
    validation: dict[str, Any]
    usage: Usage
    model: str
    cost: Decimal


def cap_action(parsed: BaseModel, pack: EvidencePack) -> tuple[BaseModel, str | None]:
    """L'azione del commento non puo' essere piu' aggressiva di quella della piattaforma."""
    model_label = next((e.text for e in pack.evidence if e.id == "azione_modello"), None)
    if model_label is None:
        return parsed, None
    by_label = {v: k for k, v in ACTION_LABELS.items()}
    model = by_label.get(model_label)
    chosen = by_label.get(getattr(parsed, "azione", ""))
    if model is None or chosen is None or chosen in allowed_actions(model):
        return parsed, None
    note = (
        f'azione "{ACTION_LABELS[chosen]}" piu\' aggressiva di quella della piattaforma: '
        f'riportata a "{model_label}"'
    )
    return parsed.model_copy(update={"azione": model_label}), note


def evaluate_reply(
    req: Request,
    pack: EvidencePack,
    reply: Reply,
    batch: bool,
    retry: Callable[[Request], Reply] | None = None,
) -> Outcome:
    """Validatore + al massimo un secondo tentativo (solo per le richieste immediate) +
    rimozione delle frasi non valide."""
    replies = [reply]
    schema = req.schema
    parsed = _trim(schema.model_validate(reply.output)) if reply.output else None
    result = validate(parsed, pack) if parsed is not None else None
    earlier: list[dict[str, Any]] = []
    if parsed is not None and result is not None and not result.ok and retry is not None:
        earlier.append(result.model_dump(mode="json"))
        again = Request(
            model=req.model,
            effort=req.effort,
            max_tokens=req.max_tokens,
            system=req.system,
            messages=req.messages
            + [
                {"role": "assistant", "content": parsed.model_dump_json()},
                {"role": "user", "content": _feedback(result)},
            ],
            schema=schema,
        )
        second = retry(again)
        replies.append(second)
        if second.output is not None:
            reply = second
            parsed = _trim(schema.model_validate(second.output))
            result = validate(parsed, pack)
    if reply.error:
        status = "error"
    elif parsed is None:
        status = "refused" if reply.stop_reason == "refusal" else "error"
    elif result is not None and result.ok:
        status = "validated"
    else:
        assert result is not None  # noqa: S101 - parsed presente implica result
        parsed = strip_invalid(parsed, result, pack)
        status = "partial"
    action_note = None
    if parsed is not None and hasattr(parsed, "azione"):
        parsed, action_note = cap_action(parsed, pack)
    usage = Usage()
    cost = Decimal(0)
    for r in replies:
        usage = usage + r.usage
        cost += cost_usd(r.model, r.usage, batch)
    validation = {
        "final": result.model_dump(mode="json") if result else None,
        "first": (earlier[0] if earlier else (result.model_dump(mode="json") if result else None)),
        "attempts": len(replies),
        "error": reply.error,
        "stop_reason": reply.stop_reason,
        "confidence_ceiling": pack.confidence_ceiling,
        "confidence_reasons": list(pack.confidence_reasons),
        "action_capped": action_note,
    }
    return Outcome(
        status=status,
        output=parsed.model_dump(mode="json") if parsed is not None else None,
        validation=validation,
        usage=usage,
        model=reply.model,
        cost=cost,
    )


def _row(
    kind: str,
    card: dict[str, Any],
    pack: EvidencePack,
    req: Request,
    out: Outcome,
    now: datetime,
    mode: str,
    previous_id: int | None = None,
    batch_id: int | None = None,
    trial_id: int | None = None,
) -> AiCommentRow:
    return AiCommentRow(
        created_at=now,
        kind=kind,
        instrument=card.get("id", ""),
        snapshot_id=card.get("snapshot_id"),
        fingerprint=material_fingerprint(card),
        model=req.model,
        effort=req.effort,
        prompt_version=PROMPT_VERSION,
        mode=mode,
        status=out.status,
        batch_id=batch_id,
        trial_id=trial_id,
        previous_id=previous_id,
        evidence_pack=pack.model_dump(mode="json"),
        output=out.output,
        validation=out.validation,
        input_tokens=out.usage.input_tokens,
        output_tokens=out.usage.output_tokens,
        cache_read_tokens=out.usage.cache_read_tokens,
        cache_write_tokens=out.usage.cache_write_tokens,
        cost_usd=out.cost.quantize(Decimal("0.000001")),
    )


def _check_budget(repo: Repository, settings: Settings, worst: Decimal, now: datetime) -> None:
    spent = repo.ai_spend_since(month_start(now))
    budget = Decimal(str(settings.ai_monthly_budget_usd))
    if spent + worst > budget:
        raise BudgetExceededError(
            f"limite mensile di {budget} USD: spesi {spent:.2f}, "
            f"questa richiesta puo' costare fino a {worst:.2f}"
        )


def _latest_card(repo: Repository, instrument: str) -> DecisionSnapshotRow:
    rows = repo.decision_history(instrument, limit=1)
    if not rows:
        raise LookupError(f"nessuna scheda decisionale per {instrument}: lanciare il ricalcolo")
    return rows[-1]


def _evaluable(card: dict[str, Any]) -> None:
    if card.get("judgment") == NOT_EVALUABLE:
        reasons = "; ".join(card.get("reasons") or []) or "confidenza troppo bassa"
        raise ValueError(f"scheda non valutabile, niente da commentare: {reasons}")


def _same(prev: AiCommentRow, fingerprint: str, model: str, any_model: bool = False) -> bool:
    """Il commento precedente vale ancora: stessi dati, stesso modello, stesse istruzioni.

    ``any_model``: col modello ridotto vicino al limite non si rifanno i commenti solo
    perche' il modello e' cambiato (ADR 0057)."""
    return (
        prev.fingerprint == fingerprint
        and (any_model or prev.model == model)
        and prev.prompt_version == PROMPT_VERSION
    )


def last_comment(repo: Repository, instrument: str) -> AiCommentRow | None:
    rows = repo.ai_comments(instrument, "commento", limit=1, statuses=OK_STATUSES)
    return rows[0] if rows else None


# --- commento e avvocato del diavolo, subito ---------------------------------------------


def comment_card(
    repo: Repository,
    client: StructuredClient,
    settings: Settings,
    instrument: str,
    now: Callable[[], datetime],
    force: bool = False,
) -> tuple[AiCommentRow, bool]:
    """Commento alla scheda piu' recente. Ritorna (riga, riusato): se l'impronta dei dati e'
    uguale a quella dell'ultimo commento valido, nessuna chiamata."""
    snap = _latest_card(repo, instrument)
    card = card_of(snap)
    _evaluable(card)
    prev = last_comment(repo, instrument)
    fp = material_fingerprint(card)
    model = settings.ai_model_routine
    if prev is not None and not force and _same(prev, fp, model):
        return prev, True
    pack = build_card_pack(card, snap.calc_run_id)
    req = make_request("commento", model, settings, comment_messages(pack, prev))
    _check_budget(
        repo, settings, 2 * worst_case_usd(model, req.prompt_chars(), req.max_tokens), now()
    )
    out = evaluate_reply(req, pack, client.call(req), batch=False, retry=client.call)
    row = _row("commento", card, pack, req, out, now(), "subito", prev.id if prev else None)
    repo.save_ai_comment(row)
    return row, False


def _thesis(repo: Repository, instrument: str) -> str | None:
    decisions = [e for e in repo.journal() if e.instrument == instrument and e.kind == "decisione"]
    if not decisions:
        return None
    last = decisions[-1]
    text = last.thesis.strip()
    if last.exit_condition.strip():
        text += f"\nCondizione di uscita: {last.exit_condition.strip()}"
    return f"({last.action}, {last.decided.isoformat()}) {text}".strip() if text else None


def devil_advocate(
    repo: Repository,
    client: StructuredClient,
    settings: Settings,
    instrument: str,
    now: Callable[[], datetime],
    deep: bool = False,
) -> AiCommentRow:
    """Avvocato del diavolo con pre-mortem sulla scheda piu' recente (Opus se ``deep``)."""
    snap = _latest_card(repo, instrument)
    card = card_of(snap)
    _evaluable(card)
    pack = build_card_pack(card, snap.calc_run_id)
    model = settings.ai_model_deep if deep else settings.ai_model_routine
    req = make_request("avvocato", model, settings, devil_messages(pack, _thesis(repo, instrument)))
    _check_budget(
        repo, settings, 2 * worst_case_usd(model, req.prompt_chars(), req.max_tokens), now()
    )
    out = evaluate_reply(req, pack, client.call(req), batch=False, retry=client.call)
    row = _row("avvocato", card, pack, req, out, now(), "subito")
    repo.save_ai_comment(row)
    return row


# --- commento settimanale in blocco --------------------------------------------------------

_CID = re.compile(r"[^A-Za-z0-9_-]")


def _custom_id(card: dict[str, Any]) -> str:
    return f"s{card['snapshot_id']}-{_CID.sub('_', str(card.get('id', '')))}"[:64]


def _items_requests(items: dict[str, Any], settings: Settings) -> dict[str, Request]:
    out: dict[str, Request] = {}
    for cid, it in items.items():
        out[cid] = Request(
            model=it["model"],
            effort=it["effort"],
            max_tokens=it["max_tokens"],
            system=SYSTEMS[it["kind"]],
            messages=it["messages"],
            schema=SCHEMAS[it["kind"]],
        )
    return out


def submit_weekly(
    repo: Repository,
    client: StructuredClient,
    settings: Settings,
    now: Callable[[], datetime],
    force: bool = False,
) -> dict[str, Any]:
    """Il venerdi' notte (ora di Roma; sabato o domenica se il PC era spento) manda in
    blocco i commenti delle schede cambiate.
    ``force`` ignora giorno e distanza dall'ultimo invio."""
    t = now()
    local = t.astimezone(ROME)
    # dal venerdi' alla domenica, cosi' una notte a PC spento si recupera nel fine settimana
    if not force and local.weekday() < FRIDAY:
        return {"inviato": False, "motivo": "i commenti settimanali partono il venerdi'"}
    spacing = max(1, settings.ai_comment_every_days - BATCH_SPACING_MARGIN_DAYS)
    recent = repo.ai_batches_since("commento", t - timedelta(days=spacing))
    if recent and not force:
        return {
            "inviato": False,
            "motivo": f"commenti gia' inviati negli ultimi {spacing} giorni "
            f"(ogni {settings.ai_comment_every_days} giorni)",
        }
    # controllo di qualita' (ADR 0059): un modello nuovo non approvato non parte da solo
    from iip.analysis.ai_quality import comment_model  # noqa: PLC0415 - evita un ciclo

    checked, quality_note = comment_model(repo, settings, t)
    spent = repo.ai_spend_since(month_start(t))
    budget = Decimal(str(settings.ai_monthly_budget_usd))
    model, reduced = routine_model(
        checked, spent, settings.ai_monthly_budget_usd, settings.ai_downgrade_share
    )
    items: dict[str, Any] = {}
    skipped: list[str] = []
    reserved = Decimal(0)
    for snap in repo.latest_decisions():
        card = card_of(snap)
        if card.get("judgment") == NOT_EVALUABLE:
            continue
        prev = last_comment(repo, snap.instrument)
        if prev is not None and _same(prev, material_fingerprint(card), model, any_model=reduced):
            continue  # niente di nuovo: si tiene il commento precedente
        pack = build_card_pack(card, snap.calc_run_id)
        msgs = comment_messages(pack, prev)
        req = make_request("commento", model, settings, msgs)
        worst = worst_case_usd(model, req.prompt_chars(), req.max_tokens, batch=True)
        if spent + reserved + worst > budget:
            skipped.append(snap.instrument)
            continue
        reserved += worst
        items[_custom_id(card)] = {
            "kind": "commento",
            "instrument": snap.instrument,
            "card": card,
            "calc_run_id": snap.calc_run_id,
            "previous_id": prev.id if prev else None,
            "model": model,
            "effort": req.effort,
            "max_tokens": req.max_tokens,
            "messages": msgs,
        }
    if not items:
        motivo = "limite di spesa mensile raggiunto" if skipped else "nessuna scheda cambiata"
        return {"inviato": False, "motivo": motivo, "esclusi_per_limite": skipped}
    provider_id = client.submit(_items_requests(items, settings))
    batch_id = repo.save_ai_batch(
        AiBatchRow(created_at=t, provider_id=provider_id, kind="commento", model=model, items=items)
    )
    return {
        "inviato": True,
        "blocco": batch_id,
        "titoli": sorted(it["instrument"] for it in items.values()),
        "costo_massimo_usd": float(reserved),
        "esclusi_per_limite": skipped,
        "modello": model,
        "modello_ridotto": reduced,
        "nota_qualita": quality_note,
    }


def collect_batches(
    repo: Repository, client: StructuredClient, settings: Settings, now: Callable[[], datetime]
) -> dict[str, Any]:
    """Registra gli esiti degli invii in blocco terminati."""
    t = now()
    done: list[int] = []
    pending: list[int] = []
    for b in repo.ai_batches_without_results():
        requests = _items_requests(b.items, settings)
        state = client.state(b.provider_id)
        expired = t - b.created_at > timedelta(days=BATCH_MAX_AGE_DAYS)
        if not state.ended and not expired:
            pending.append(b.id)
            continue
        replies = client.results(b.provider_id, requests) if state.ended else {}
        for cid, it in b.items.items():
            card = it["card"]
            pack = build_card_pack(card, it["calc_run_id"])
            req = requests[cid]
            reply = replies.get(cid) or Reply(
                output=None,
                stop_reason=None,
                model=req.model,
                usage=Usage(),
                error="nessun esito nel blocco" if state.ended else "blocco scaduto senza esito",
            )
            out = evaluate_reply(req, pack, reply, batch=True)
            repo.save_ai_comment(
                _row(it["kind"], card, pack, req, out, t, "blocco", it.get("previous_id"), b.id)
            )
        done.append(b.id)
    return {"registrati": done, "in_attesa": pending}


# --- prova alla cieca ---------------------------------------------------------------------


def _pick(cards: list[dict[str, Any]], n: int) -> list[dict[str, Any]]:
    """Fino a n schede valutabili, alternando i settori."""
    by_sector: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for c in sorted(cards, key=lambda c: c.get("id", "")):
        if c.get("judgment") != NOT_EVALUABLE:
            by_sector[c.get("sector") or ""].append(c)
    out: list[dict[str, Any]] = []
    while len(out) < n and any(by_sector.values()):
        for sector in sorted(by_sector):
            if by_sector[sector] and len(out) < n:
                out.append(by_sector[sector].pop(0))
    return out


TrialJob = tuple[dict[str, Any], EvidencePack, Request]


def plan_trial(
    repo: Repository,
    settings: Settings,
    size: int = TRIAL_SIZE,
    models: tuple[str, ...] = TRIAL_MODELS,
) -> tuple[list[dict[str, Any]], list[TrialJob], Decimal]:
    """Schede scelte, richieste e costo massimo della prova (senza chiamare Claude)."""
    cards = _pick([card_of(s) for s in repo.latest_decisions()], size)
    if not cards:
        raise ValueError("nessuna scheda valutabile: lanciare prima il ricalcolo delle schede")
    jobs: list[TrialJob] = []
    worst = Decimal(0)
    for card in cards:
        pack = build_card_pack(card, card["calc_run_id"])
        for model in models:
            req = make_request("prova", model, settings, comment_messages(pack, None))
            worst += worst_case_usd(model, req.prompt_chars(), req.max_tokens)
            jobs.append((card, pack, req))
    return cards, jobs, worst


def run_trial(
    repo: Repository,
    client: StructuredClient,
    settings: Settings,
    now: Callable[[], datetime],
    size: int = TRIAL_SIZE,
    models: tuple[str, ...] = TRIAL_MODELS,
    workers: int = 3,
) -> int:
    """Lo stesso pacchetto a ogni modello per ``size`` titoli, una sola richiesta per testo
    (le frasi tolte dal validatore sono una delle misure). Ritorna l'id della prova."""
    cards, jobs, worst = plan_trial(repo, settings, size, models)
    _check_budget(repo, settings, worst, now())
    seed = random.SystemRandom().randrange(1, 1_000_000)
    trial_id = repo.save_ai_trial(
        AiTrialRow(
            created_at=now(), instruments=[c["id"] for c in cards], models=list(models), seed=seed
        )
    )
    with ThreadPoolExecutor(max_workers=workers) as pool:
        replies = list(pool.map(lambda j: client.call(j[2]), jobs))
    t = now()
    for (card, pack, req), reply in zip(jobs, replies, strict=True):
        out = evaluate_reply(req, pack, reply, batch=False)
        repo.save_ai_comment(_row("prova", card, pack, req, out, t, "subito", trial_id=trial_id))
    return trial_id


def check_trial_budget(
    repo: Repository, settings: Settings, now: datetime, size: int = TRIAL_SIZE
) -> Decimal:
    """Costo massimo della prova; BudgetExceededError se non sta nel limite del mese."""
    _, _, worst = plan_trial(repo, settings, size)
    _check_budget(repo, settings, worst, now)
    return worst


def removed_counts(validation: dict[str, Any]) -> tuple[int, int, int]:
    """(frasi controllate, frasi tolte, errori di natura) del primo tentativo."""
    first = validation.get("first") or {}
    violations = first.get("violations") or []
    removed = len({v["where"] for v in violations if v["where"] != "confidenza"})
    nature = sum(1 for v in violations if v["rule"] == "natura_incoerente")
    return first.get("statements_checked", 0), removed, nature


def trial_view(
    repo: Repository, trial_id: int | None = None, reveal: bool = False
) -> dict[str, Any]:
    """Testi della prova con etichette A/B/C mescolate per titolo; i modelli e le misure si
    vedono solo quando tutti i testi hanno un voto (o con ``reveal``)."""
    trial = repo.ai_trial(trial_id)
    if trial is None:
        return {"prova": None}
    rows = repo.trial_comments(trial.id)
    ratings = repo.latest_ratings([r.id for r in rows])
    by_inst: dict[str, list[AiCommentRow]] = defaultdict(list)
    for r in rows:
        by_inst[r.instrument].append(r)
    complete = bool(rows) and all(r.id in ratings for r in rows if r.output is not None)
    show = reveal or complete
    titles = []
    for i, inst in enumerate(trial.instruments):
        texts = sorted(by_inst.get(inst, []), key=lambda r: r.model)
        random.Random(trial.seed * 1000 + i).shuffle(texts)  # noqa: S311 - solo per mescolare
        items = []
        for label, r in zip("ABCDEF", texts, strict=False):
            rating = ratings.get(r.id)
            item: dict[str, Any] = {
                "etichetta": label,
                "id": r.id,
                "stato": r.status,
                "output": r.output,
                "voto": rating.score if rating else None,
                "nota": rating.note if rating else "",
            }
            if show:
                item["modello"] = MODEL_NAMES.get(r.model, r.model)
                item["costo_usd"] = float(r.cost_usd)
            items.append(item)
        evidence = texts[0].evidence_pack.get("evidence", []) if texts else []
        titles.append({"titolo": inst, "testi": items, "evidenze": evidence})
    out: dict[str, Any] = {
        "prova": trial.id,
        "creata": trial.created_at.isoformat(),
        "completa": complete,
        "visibile": show,
        "titoli": titles,
    }
    if show:
        out["modelli"] = trial_metrics(rows, ratings)
    return out


def trial_metrics(rows: list[AiCommentRow], ratings: dict[int, Any]) -> list[dict[str, Any]]:
    by_model: dict[str, list[AiCommentRow]] = defaultdict(list)
    for r in rows:
        by_model[r.model].append(r)
    out = []
    for model in sorted(
        by_model, key=lambda m: list(MODEL_NAMES).index(m) if m in MODEL_NAMES else 9
    ):
        rs = by_model[model]
        scores = [ratings[r.id].score for r in rs if r.id in ratings]
        checked = removed = nature = 0
        for r in rs:
            c, rm, na = removed_counts(r.validation)
            checked, removed, nature = checked + c, removed + rm, nature + na
        n = len(rs)
        cost = sum((r.cost_usd for r in rs), Decimal(0))
        out.append(
            {
                "modello": MODEL_NAMES.get(model, model),
                "id_modello": model,
                "testi": n,
                "voto_medio": round(sum(scores) / len(scores), 2) if scores else None,
                "frasi_controllate": checked,
                "frasi_tolte": removed,
                "quota_tolta": round(removed / checked, 3) if checked else None,
                "errori_di_natura": nature,
                "falliti": sum(1 for r in rs if r.status in ("error", "refused")),
                "token_ingresso_medi": round(
                    sum(r.input_tokens + r.cache_read_tokens + r.cache_write_tokens for r in rs) / n
                ),
                "token_uscita_medi": round(sum(r.output_tokens for r in rs) / n),
                "token_da_cache": sum(r.cache_read_tokens for r in rs),
                "costo_totale_usd": float(cost),
                "costo_medio_usd": float(cost / n),
                # commento settimanale in blocco (meta' prezzo), 4,3 settimane al mese
                "stima_mese_per_titolo_usd": float(cost / n * Decimal("0.5") * Decimal("4.3")),
            }
        )
    return out


def comment_json(r: AiCommentRow) -> dict[str, Any]:
    return {
        "id": r.id,
        "tipo": r.kind,
        "titolo": r.instrument,
        "creato": r.created_at.isoformat(),
        "dati_del": (r.evidence_pack or {}).get("as_of"),
        "modello": MODEL_NAMES.get(r.model, r.model),
        "modo": r.mode,
        "stato": r.status,
        "output": r.output,
        "validazione": r.validation,
        "evidenze": (r.evidence_pack or {}).get("evidence", []),
        "token": {
            "ingresso": r.input_tokens,
            "uscita": r.output_tokens,
            "cache_letti": r.cache_read_tokens,
            "cache_scritti": r.cache_write_tokens,
        },
        "costo_usd": float(r.cost_usd),
        "precedente": r.previous_id,
    }


def instrument_ai(repo: Repository, instrument: str) -> dict[str, Any]:
    """Ultimo commento e ultimo avvocato del diavolo di un titolo, e se il commento e'
    aggiornato rispetto alla scheda di oggi."""
    com = repo.ai_comments(instrument, "commento", limit=1)
    dev = repo.ai_comments(instrument, "avvocato", limit=1)
    snaps = repo.decision_history(instrument, limit=1)
    fresh = None
    if com and snaps:
        fresh = (
            com[0].fingerprint == material_fingerprint(card_of(snaps[-1]))
            and com[0].prompt_version == PROMPT_VERSION
        )
    return {
        "commento": comment_json(com[0]) if com else None,
        "commento_aggiornato": fresh,
        "avvocato": comment_json(dev[0]) if dev else None,
    }
