"""Watchlist operativa: dimensione della posizione e checklist prima di un acquisto (ADR 0026).

Regole, tutte scritte qui e nella metodologia:

- **Dimensione** = rischio accettato / perdita plausibile del titolo. La perdita plausibile
  e' il calo peggiore su 12 mesi nella storia disponibile, mai sotto il 25%; senza almeno
  un anno di storia si usa il 50%. Esempio: rischio 2% e calo peggiore 40% danno il 5%.
  Il peso si ferma ai tetti di portafoglio (10% per titolo, 30% per settore) contando
  quello che hai gia' nel titolo e nel settore.
- **Checklist**: controlli automatici sulla scheda decisionale (valutabile, prezzo rispetto
  al tuo prezzo di ingresso, qualita', confidenza, dati freschi, importo e tetti,
  andamento recente) e domande a cui rispondi tu (tesi, condizione di uscita, ...).
  Ogni voce e' ``ok``, ``attenzione``, ``no`` o ``da_fare``. Esito: ``pronto`` se tutte
  sono ok, ``con_riserve`` se ci sono solo attenzioni, ``non_pronto`` altrimenti.

La checklist controlla la coerenza con regole che hai scelto tu: non e' un consiglio di
acquisto.
"""

from __future__ import annotations

import math
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

MODEL_VERSION = "1.0"

MIN_PLAUSIBLE_DROP = 0.25
NO_HISTORY_DROP = 0.50
FRESH_PRICE_DAYS = 7
OVER_SIZE_WARN = 1.5  # importo fino a 1,5 volte quello suggerito = attenzione, oltre = no
FALLING_KNIFE = -0.30  # andamento 12-1 sotto il -30% = attenzione
MIN_THESIS_CHARS = 20
MIN_EXIT_CHARS = 10


class SizingRules(BaseModel):
    model_config = ConfigDict(frozen=True)

    capital_eur: float = Field(default=10_000.0, gt=0)
    risk_per_position: float = Field(default=0.02, gt=0, le=0.20)
    max_stock: float = Field(default=0.10, gt=0, le=1)
    max_sector: float = Field(default=0.30, gt=0, le=1)


class Sizing(BaseModel):
    model_config = ConfigDict(frozen=True)

    plausible_drop: float  # positivo, es. 0.40
    drop_source: str
    risk_weight: float  # peso dal solo rischio accettato
    weight: float  # peso suggerito dopo i tetti
    amount_eur: float
    risk_amount_eur: float  # perdita in euro se il calo plausibile si ripete
    price_eur: float | None
    shares: int | None  # azioni intere per l'importo suggerito (None = prezzo in euro ignoto)
    limited_by: list[str]
    notes: list[str]


def plausible_drop(worst_12m: float | None) -> tuple[float, str]:
    if worst_12m is None or math.isnan(worst_12m):
        return NO_HISTORY_DROP, "storia inferiore a un anno: si usa il 50%"
    drop = max(0.0, -worst_12m)
    if drop < MIN_PLAUSIBLE_DROP:
        return MIN_PLAUSIBLE_DROP, (
            f"calo peggiore su 12 mesi {drop:.0%}, sotto il minimo: si usa il 25%"
        )
    return drop, f"calo peggiore su 12 mesi nella storia disponibile ({drop:.0%})"


def position_size(
    rules: SizingRules,
    worst_12m: float | None,
    price_eur: float | None,
    already_stock_eur: float = 0.0,
    already_sector_eur: float = 0.0,
) -> Sizing:
    """Peso e importo suggeriti per un nuovo acquisto del titolo."""
    drop, source = plausible_drop(worst_12m)
    risk_w = rules.risk_per_position / drop
    room_stock = max(0.0, rules.max_stock - already_stock_eur / rules.capital_eur)
    room_sector = max(0.0, rules.max_sector - already_sector_eur / rules.capital_eur)
    weight = risk_w
    limited: list[str] = []
    if room_stock < weight:
        weight = room_stock
        limited.append(f"tetto per titolo {rules.max_stock:.0%}")
    if room_sector < weight:
        weight = room_sector
        limited.append(f"tetto per settore {rules.max_sector:.0%}")
    amount = weight * rules.capital_eur
    notes: list[str] = []
    shares: int | None = None
    if price_eur is not None and price_eur > 0:
        shares = math.floor(amount / price_eur + 1e-9)
        if shares == 0 and amount > 0:
            notes.append(
                f"con questo importo ({amount:,.0f} EUR) non si compra neanche un'azione "
                f"({price_eur:,.2f} EUR)"
            )
    else:
        notes.append("prezzo in euro non disponibile (cambio mancante): azioni non calcolate")
    if weight == 0:
        notes.append("nessuno spazio: titolo o settore gia' al tetto")
    return Sizing(
        plausible_drop=drop,
        drop_source=source,
        risk_weight=risk_w,
        weight=weight,
        amount_eur=amount,
        risk_amount_eur=amount * drop,
        price_eur=price_eur,
        shares=shares,
        limited_by=limited,
        notes=notes,
    )


class CheckState(StrEnum):
    OK = "ok"
    WARN = "attenzione"
    NO = "no"
    TODO = "da_fare"


class CheckItem(BaseModel):
    model_config = ConfigDict(frozen=True)

    key: str
    label: str
    state: CheckState
    detail: str
    automatic: bool


class Answers(BaseModel):
    """Le risposte che dai tu. Testi vuoti e caselle non spuntate = da fare."""

    model_config = ConfigDict(frozen=True)

    tesi: str = ""  # perche' compri, in una o due frasi
    uscita: str = ""  # a quale condizione venderesti (non solo il prezzo)
    capisco_azienda: bool = False
    reggo_calo: bool = False
    non_fretta: bool = False
    letto_contro: bool = False


class CheckInput(BaseModel):
    """Dati della scheda e della richiesta, gia' letti dal database."""

    model_config = ConfigDict(frozen=True)

    id: str
    sector: str | None
    judgment: str
    evaluable: bool
    price: float  # valuta di quotazione
    currency: str
    computed_entry: float | None  # valuta di quotazione
    personal_entry: float | None
    base_value: float | None  # valuta di quotazione
    quality_level: str | None
    confidence_level: str
    days_since_price: int | None
    momentum_12_1: float | None
    sizing: Sizing
    amount_eur: float  # importo che intendi investire
    already_stock_eur: float = 0.0
    already_sector_eur: float = 0.0
    rules: SizingRules = SizingRules()


class CheckResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    outcome: str  # pronto / con_riserve / non_pronto
    outcome_label: str
    items: list[CheckItem]
    effective_entry: float | None
    entry_source: str | None  # "tuo" / "calcolato"
    model_version: str = MODEL_VERSION


OUTCOME_LABELS = {
    "pronto": "Tutti i controlli superati",
    "con_riserve": "Superata con riserve",
    "non_pronto": "Non superata",
}


def effective_entry(
    personal: float | None, computed: float | None
) -> tuple[float | None, str | None]:
    if personal is not None:
        return personal, "tuo"
    if computed is not None:
        return computed, "calcolato"
    return None, None


def _auto(x: CheckInput, entry: float | None, source: str | None) -> list[CheckItem]:
    items: list[CheckItem] = []

    def add(key: str, label: str, state: CheckState, detail: str) -> None:
        items.append(CheckItem(key=key, label=label, state=state, detail=detail, automatic=True))

    add(
        "valutabile",
        "La scheda e' valutabile",
        CheckState.OK if x.evaluable else CheckState.NO,
        f"giudizio: {x.judgment}",
    )
    who = "tuo prezzo di ingresso" if source == "tuo" else "prezzo di ingresso calcolato"
    if entry is None:
        add("prezzo", "Prezzo entro il prezzo di ingresso", CheckState.NO,
            "nessun prezzo di ingresso: scrivine uno tuo o attendi una valutazione")  # fmt: skip
    elif x.price <= entry:
        add("prezzo", "Prezzo entro il prezzo di ingresso", CheckState.OK,
            f"{x.price:,.2f} {x.currency} contro {who} {entry:,.2f}")  # fmt: skip
    elif x.base_value is not None and x.price <= x.base_value:
        add("prezzo", "Prezzo entro il prezzo di ingresso", CheckState.WARN,
            f"{x.price:,.2f} {x.currency} sopra il {who} ({entry:,.2f}) ma sotto il "
            f"valore Base ({x.base_value:,.2f}): margine di sicurezza ridotto")  # fmt: skip
    else:
        add("prezzo", "Prezzo entro il prezzo di ingresso", CheckState.NO,
            f"{x.price:,.2f} {x.currency} sopra il {who} ({entry:,.2f}) "
            f"del {x.price / entry - 1:.0%}")  # fmt: skip
    q = x.quality_level
    add(
        "qualita",
        "Qualita' dell'azienda almeno media",
        CheckState.OK if q in ("alta", "media") else CheckState.WARN,
        f"qualita' {q}" if q else "qualita' non calcolabile",
    )
    c = x.confidence_level
    add(
        "confidenza",
        "Confidenza della scheda almeno media",
        CheckState.OK if c in ("alta", "media") else CheckState.WARN,
        f"confidenza {c}",
    )
    d = x.days_since_price
    if d is None:
        add("dati", "Prezzo aggiornato", CheckState.WARN, "data del prezzo non nota")
    elif d <= FRESH_PRICE_DAYS:
        add("dati", "Prezzo aggiornato", CheckState.OK, f"prezzo di {d} giorni fa")
    else:
        add("dati", "Prezzo aggiornato", CheckState.WARN,
            f"prezzo di {d} giorni fa: ricalcola la scheda prima di decidere")  # fmt: skip
    s = x.sizing
    amount = x.amount_eur
    if amount <= s.amount_eur + 0.01:
        state = CheckState.OK
    elif amount <= s.amount_eur * OVER_SIZE_WARN:
        state = CheckState.WARN
    else:
        state = CheckState.NO
    add("importo", "Importo entro la dimensione suggerita", state,
        f"{amount:,.0f} EUR contro {s.amount_eur:,.0f} EUR suggeriti "
        f"({s.weight:.1%} del capitale)")  # fmt: skip
    r = x.rules
    w_stock = (x.already_stock_eur + amount) / r.capital_eur
    add(
        "tetto_titolo",
        f"Titolo entro il {r.max_stock:.0%} del capitale",
        CheckState.OK if w_stock <= r.max_stock + 1e-9 else CheckState.NO,
        f"dopo l'acquisto {w_stock:.1%}",
    )
    w_sector = (x.already_sector_eur + amount) / r.capital_eur
    label = x.sector or "settore non indicato"
    add(
        "tetto_settore",
        f"Settore entro il {r.max_sector:.0%} del capitale",
        CheckState.OK if w_sector <= r.max_sector + 1e-9 else CheckState.NO,
        f"{label}: dopo l'acquisto {w_sector:.1%}",
    )
    m = x.momentum_12_1
    if m is not None and not math.isnan(m):
        add(
            "andamento",
            "Nessun crollo recente da capire",
            CheckState.WARN if m < FALLING_KNIFE else CheckState.OK,
            (
                f"{m:.0%} negli ultimi 12 mesi: controlla che non sia cambiata la storia "
                "dell'azienda"
                if m < FALLING_KNIFE
                else f"andamento 12 mesi {m:+.0%}"
            ),
        )
    return items


def _manual(a: Answers, drop: float) -> list[CheckItem]:
    def item(key: str, label: str, done: bool, detail: str) -> CheckItem:
        return CheckItem(
            key=key,
            label=label,
            state=CheckState.OK if done else CheckState.TODO,
            detail=detail,
            automatic=False,
        )

    return [
        item("tesi", "Ho scritto perche' compro", len(a.tesi.strip()) >= MIN_THESIS_CHARS,
             "una o due frasi, almeno 20 caratteri"),
        item("uscita", "So a quale condizione venderei", len(a.uscita.strip()) >= MIN_EXIT_CHARS,
             "una condizione sui fatti dell'azienda, non solo sul prezzo"),
        item("capisco_azienda", "Capisco come guadagna l'azienda", a.capisco_azienda,
             "saprei spiegarlo in due frasi"),
        item("reggo_calo", f"Reggerei un calo del {drop:.0%} senza vendere per paura",
             a.reggo_calo, "e' il calo plausibile usato per la dimensione"),
        item("non_fretta", "Non compro per una notizia o perche' e' appena salito",
             a.non_fretta, "la decisione regge anche tra una settimana"),
        item("letto_contro", "Ho letto almeno un motivo per cui il mercato puo' avere ragione",
             a.letto_contro, "il prezzo attuale ha i suoi motivi"),
    ]  # fmt: skip


def run_checklist(x: CheckInput, answers: Answers) -> CheckResult:
    entry, source = effective_entry(x.personal_entry, x.computed_entry)
    items = _auto(x, entry, source) + _manual(answers, x.sizing.plausible_drop)
    states = {i.state for i in items}
    if CheckState.NO in states or CheckState.TODO in states:
        outcome = "non_pronto"
    elif CheckState.WARN in states:
        outcome = "con_riserve"
    else:
        outcome = "pronto"
    return CheckResult(
        outcome=outcome,
        outcome_label=OUTCOME_LABELS[outcome],
        items=items,
        effective_entry=entry,
        entry_source=source,
    )
