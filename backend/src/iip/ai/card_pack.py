"""Pacchetto di evidenze compatto da una scheda decisionale (ADR 0025 e 0029).

Claude riceve solo la tabella della scheda: prezzo, valori Bear/Base/Bull, prezzo di
ingresso, zona, giudizio, pilastri, i fatti principali e i motivi della confidenza, ognuno
con id, testo gia' formattato da citare, categoria e fonte. Niente serie storiche ne'
documenti. Funzioni pure: dizionari in ingresso, modelli in uscita.
"""

from __future__ import annotations

import hashlib
import json
import math
from typing import Any

from iip.ai.evidence import Evidence, EvidencePack, Kind, _it, category_of, fmt
from iip.ai.schema import LEVELS, Livello
from iip.core.provenance import Nature
from iip.engines.decision.plan import plan_from_card

CARD_PACK_VERSION = "3"  # 2: azione e scaglioni; 3: scaglioni adattivi
PRICE_BUCKET = 0.02  # il commento si rifa' se il prezzo si muove di circa il 2%

# fatto della scheda -> (descrizione, tipo)
FACT_LABELS: dict[str, tuple[str, Kind]] = {
    "roic": ("Rendimento del capitale investito (ROIC)", Kind.PERCENT),
    "wacc": ("Costo medio del capitale (WACC)", Kind.PERCENT),
    "margine_operativo": ("Margine operativo", Kind.PERCENT),
    "crescita_ricavi": ("Crescita dei ricavi nell'ultimo anno", Kind.PERCENT),
    "debito_netto_ebitda": ("Debito netto su EBITDA", Kind.MULTIPLE),
    "pe": ("Prezzo su utili (P/E)", Kind.MULTIPLE),
    "rendimento_fcf": ("Rendimento del flusso di cassa libero", Kind.PERCENT),
    "crescita_implicita_nel_prezzo": (
        "Crescita annua dei ricavi implicita nel prezzo (DCF inverso)",
        Kind.PERCENT,
    ),
    "beta": ("Beta", Kind.NUMBER),
    "volatilita_1a": ("Volatilita' annua dell'ultimo anno", Kind.PERCENT),
    "perdita_massima": ("Perdita massima dal picco nello storico", Kind.PERCENT),
    "calo_peggiore_12m": ("Calo peggiore su 12 mesi nello storico", Kind.PERCENT),
    "momentum_12_1": ("Andamento a 12 mesi escluso l'ultimo", Kind.PERCENT),
    "prezzo_su_sma200": ("Prezzo rispetto alla media mobile a 200 giorni", Kind.PERCENT),
}
PILLARS = (
    ("quality", "qualita", "Pilastro qualita' (0-100 rispetto al gruppo di confronto)"),
    ("price_pillar", "prezzo", "Pilastro prezzo (0-100, piu' alto = piu' conveniente)"),
    ("risk", "rischio", "Pilastro rischio (0-100, piu' alto = meno rischioso)"),
    ("context", "contesto", "Contesto di mercato (0-100, solo informativo)"),
)


class _B:
    def __init__(self, run_id: int, ccy: str) -> None:
        self.run_id, self.ccy = run_id, ccy
        self.items: list[Evidence] = []

    def add(
        self,
        id_: str,
        label: str,
        value: float | None,
        kind: Kind,
        nature: Nature,
        source: str,
        text: str | None = None,
        ccy: str | None = None,
    ) -> None:
        if value is not None and (isinstance(value, float) and math.isnan(value)):
            value = None
        if value is None and text is None:
            return
        if text is None:
            assert value is not None  # noqa: S101 - garantito dal ramo precedente
            text = fmt(
                value, kind, (ccy or self.ccy) if kind in (Kind.MONEY, Kind.AMOUNT) else None
            )
        self.items.append(
            Evidence(
                id=id_,
                label=label,
                value=value,
                kind=kind,
                text=text,
                nature=nature,
                category=category_of(nature),
                source=source,
                calc_run_id=self.run_id,
            )
        )


def _ceiling(level: str | None) -> Livello:
    return level if level in LEVELS else "bassa"


def _money(x: float, ccy: str) -> str:
    return fmt(x, Kind.MONEY, ccy)


def _plan_evidence(b: _B, card: dict[str, Any], src: str) -> None:
    """Azione del modello e scaglioni di acquisto (regole fisse della piattaforma)."""
    plan = plan_from_card(card)
    b.add(
        "azione_modello",
        "Azione secondo le regole della piattaforma",
        None,
        Kind.TEXT,
        Nature.DERIVED,
        src,
        text=plan.label,
    )
    for i, r in enumerate(plan.reasons):
        b.add(
            f"azione_motivo.{i}",
            "Motivo dell'azione",
            None,
            Kind.TEXT,
            Nature.DERIVED,
            src,
            text=r,
        )
    for t in plan.tranches:
        band = (
            f"da {_money(t.top, plan.currency)} a {_money(t.bottom, plan.currency)}"
            if t.bottom is not None
            else f"sotto {_money(t.top, plan.currency)}"
        )
        state = "raggiunto" if t.reached else "non raggiunto"
        b.add(
            f"scaglione.{t.n}",
            f"Scaglione di acquisto {t.n} (prezzo, quota della posizione prevista, stato)",
            None,
            Kind.TEXT,
            Nature.ASSUMPTION,
            src,
            text=f"{band}: {_it(t.share * 100, 0)}% della posizione, {state}"
            + (", sotto il Bear" if t.below_bear else ""),
        )
    if plan.tranches and plan.step is not None:
        b.add(
            "scaglioni_regola",
            "Regola degli scaglioni (passo tra uno e l'altro, quote della posizione)",
            None,
            Kind.TEXT,
            Nature.ASSUMPTION,
            src,
            text=f"passo {_it(plan.step * 100, 1)}%: {plan.step_source}; quote {plan.shares_rule}",
        )


def build_card_pack(card: dict[str, Any], calc_run_id: int) -> EvidencePack:
    """Pacchetto dalla scheda salvata (``decision_snapshot.card`` con ``as_of``)."""
    ccy = card.get("currency") or ""
    b = _B(calc_run_id, ccy)
    src = f"scheda decisionale del {str(card.get('as_of', ''))[:10]}"
    price_src = f"prezzo di chiusura del {card.get('price_date') or 'n.d.'}"
    b.add(
        "prezzo",
        "Prezzo per azione (valuta del bilancio)",
        card.get("price"),
        Kind.MONEY,
        Nature.OBSERVED,
        price_src,
    )
    qccy = card.get("valuta_quotazione")
    if qccy and qccy != ccy and card.get("prezzo_quotazione"):
        b.add(
            "prezzo_quotazione",
            "Prezzo nella valuta di quotazione",
            card["prezzo_quotazione"],
            Kind.MONEY,
            Nature.OBSERVED,
            price_src,
            ccy=qccy,
        )
    method = card.get("method")
    if method:
        b.add(
            "metodo",
            "Metodo del valore di riferimento",
            None,
            Kind.TEXT,
            Nature.DERIVED,
            src,
            text="DCF" if method == "dcf" else "mediana dei multipli dei concorrenti",
        )
    values = card.get("values") or {}
    for key, name in (("bear", "Bear"), ("base", "Base"), ("bull", "Bull")):
        b.add(
            f"valore.{key}",
            f"Valore per azione, scenario {name} (dipende dalle ipotesi)",
            values.get(key),
            Kind.MONEY,
            Nature.DERIVED,
            src,
        )
    b.add(
        "valore.altro_metodo",
        "Valore Base dell'altro metodo, per confronto",
        card.get("other_method_base"),
        Kind.MONEY,
        Nature.DERIVED,
        src,
    )
    b.add(
        "valore.distanza_metodi",
        "Distanza tra DCF e multipli",
        card.get("methods_gap"),
        Kind.PERCENT,
        Nature.DERIVED,
        src,
    )
    b.add(
        "rialzo_base",
        "Distanza del valore Base dal prezzo (positivo = Base sopra)",
        card.get("upside_to_base"),
        Kind.PERCENT,
        Nature.DERIVED,
        src,
    )
    b.add(
        "margine_sicurezza",
        "Margine di sicurezza richiesto (regola della piattaforma)",
        card.get("margin_of_safety"),
        Kind.PERCENT,
        Nature.ASSUMPTION,
        src,
    )
    for i, r in enumerate(card.get("margin_reasons") or []):
        b.add(
            f"margine_motivo.{i}",
            "Motivo del margine di sicurezza",
            None,
            Kind.TEXT,
            Nature.ASSUMPTION,
            src,
            text=str(r),
        )
    b.add(
        "ingresso",
        "Prezzo di ingresso calcolato (Base meno il margine)",
        card.get("entry_price"),
        Kind.MONEY,
        Nature.DERIVED,
        src,
    )
    b.add(
        "distanza_ingresso",
        "Distanza del prezzo dal prezzo di ingresso",
        card.get("distance_to_entry"),
        Kind.PERCENT,
        Nature.DERIVED,
        src,
    )
    if card.get("zone_label"):
        b.add(
            "zona", "Zona di prezzo", None, Kind.TEXT, Nature.DERIVED, src, text=card["zone_label"]
        )
    b.add(
        "giudizio",
        "Giudizio sintetico della piattaforma",
        None,
        Kind.TEXT,
        Nature.DERIVED,
        src,
        text=card.get("judgment", ""),
    )
    _plan_evidence(b, card, src)
    for key, short, label in PILLARS:
        p = card.get(key) or {}
        score = p.get("score")
        if score is None:
            continue
        level = f", livello {p['level']}" if p.get("level") else ""
        b.add(
            f"pilastro.{short}",
            label,
            score,
            Kind.NUMBER,
            Nature.DERIVED,
            src,
            text=f"{_it(score, 0)} su 100{level}",
        )
        if p.get("reason"):
            b.add(
                f"pilastro.{short}.motivo",
                f"{label}: nota",
                None,
                Kind.TEXT,
                Nature.DERIVED,
                src,
                text=str(p["reason"]),
            )
    if card.get("compared_with"):
        b.add(
            "confronto",
            "Gruppo di confronto dei punteggi",
            None,
            Kind.TEXT,
            Nature.DERIVED,
            src,
            text=str(card["compared_with"]),
        )
    facts = card.get("facts") or {}
    for key, (label, kind) in FACT_LABELS.items():
        b.add(f"fatto.{key}", label, facts.get(key), kind, Nature.DERIVED, src)
    for i, note in enumerate(card.get("method_notes") or []):
        b.add(
            f"nota_metodo.{i}",
            "Nota sul metodo",
            None,
            Kind.TEXT,
            Nature.DERIVED,
            src,
            text=str(note),
        )
    for i, w in enumerate((card.get("avvisi") or [])[:6]):
        b.add(
            f"avviso.{i}", "Avviso del calcolo", None, Kind.TEXT, Nature.DERIVED, src, text=str(w)
        )
    b.add(
        "confidenza",
        "Confidenza della scheda (0-1)",
        card.get("confidence"),
        Kind.NUMBER,
        Nature.DERIVED,
        src,
    )
    return EvidencePack(
        version=CARD_PACK_VERSION,
        instrument=card.get("id", ""),
        subject=card.get("sector"),
        currency=ccy,
        as_of=str(card.get("as_of", "")),
        fiscal_year_end=None,
        calc_run_ids=(calc_run_id,),
        evidence=tuple(b.items),
        confidence_ceiling=_ceiling(card.get("confidence_level")),
        confidence_reasons=tuple(str(r) for r in card.get("confidence_reasons") or []),
    )


def _rounded(x: Any) -> Any:
    if isinstance(x, float):
        return float(f"{x:.3g}")
    return x


def material_fingerprint(card: dict[str, Any]) -> str:
    """Impronta di cio' che cambia il commento: giudizio, zona, livelli dei pilastri,
    confidenza, metodo, valori a 3 cifre significative, fatti a 3 cifre e prezzo a gradini
    del 2% circa. Se e' uguale all'ultimo commento, la chiamata a Claude si salta."""
    price = card.get("price") or 0.0
    bucket = round(math.log(price) / math.log1p(PRICE_BUCKET)) if price > 0 else None
    pillars = {k: (card.get(k) or {}).get("level") for k, _, _ in PILLARS}
    payload = {
        "v": CARD_PACK_VERSION,
        "model": card.get("model_version"),
        "judgment": card.get("judgment"),
        "zone": card.get("zone"),
        "pillars": pillars,
        "confidence": card.get("confidence_level"),
        "method": card.get("method"),
        "values": {k: _rounded(v) for k, v in (card.get("values") or {}).items()},
        "entry": _rounded(card.get("entry_price")),
        "action": plan_from_card(card).action.value,
        "tranches": [t.reached for t in plan_from_card(card).tranches],
        "facts": {k: _rounded(v) for k, v in sorted((card.get("facts") or {}).items())},
        "price_bucket": bucket,
    }
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(raw.encode()).hexdigest()


def pack_changes(old: dict[str, Any], new: EvidencePack) -> list[dict[str, str]]:
    """Voci del pacchetto cambiate rispetto a un pacchetto salvato (per i commenti
    incrementali): id, descrizione, testo prima e dopo."""
    before = {e["id"]: e["text"] for e in old.get("evidence", [])}
    out: list[dict[str, str]] = []
    for e in new.evidence:
        prev = before.pop(e.id, None)
        if prev != e.text:
            out.append(
                {"id": e.id, "descrizione": e.label, "prima": prev or "assente", "ora": e.text}
            )
    for gone, text in before.items():
        out.append(
            {"id": gone, "descrizione": "voce non piu' presente", "prima": text, "ora": "assente"}
        )
    return out
