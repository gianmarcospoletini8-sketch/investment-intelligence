"""Azione e piano di acquisto a scaglioni (ADR 0030).

La scheda decisionale dice *quanto vale* e *quanto e' buona* un'azienda; il piano dice
*cosa fare* secondo regole fisse, scritte qui e nella metodologia:

**Azione** (una sola, in quest'ordine):

1. ``non_valutabile`` se la scheda non e' valutabile o manca il prezzo di ingresso.
2. ``vendi`` (vendi o riduci) solo se il titolo e' gia' in portafoglio e il prezzo e' sopra
   il Bull, oppure la qualita' e' bassa e il prezzo e' sopra il Base.
3. ``compra`` (a scaglioni) se il prezzo e' al prezzo di ingresso o sotto, la qualita' non
   e' bassa e la confidenza non e' bassa.
4. ``verifica`` se il prezzo e' al prezzo di ingresso o sotto ma la qualita' o la
   confidenza sono basse, oppure se il prezzo e' entro il 10% sopra il prezzo di ingresso
   (preparati: leggi la scheda, scrivi la tesi, imposta gli ordini).
5. ``non_comprare`` negli altri casi.

**Scaglioni**: la posizione prevista (dalla regola di dimensione) si compra in tre parti
sempre piu' grandi man mano che il prezzo scende sotto il prezzo di ingresso I:

- 1o scaglione, da I a I - 10%: 30% della posizione;
- 2o scaglione, da I - 10% a I - 20%: 30%;
- 3o scaglione, sotto I - 20%: 40%.

Uno scaglione e' "raggiunto" quando il prezzo e' al suo limite superiore o sotto. Sono
regole meccaniche della piattaforma, non consulenza finanziaria.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict

from iip.engines.decision.judge import NOT_EVALUABLE

PLAN_VERSION = "1.0"
NEAR_ENTRY = 0.10  # fino al 10% sopra il prezzo di ingresso: verifica
# (sconto dal prezzo di ingresso: inizio, fine o None = senza limite, quota della posizione)
TRANCHES: tuple[tuple[float, float | None, float], ...] = (
    (0.00, 0.10, 0.30),
    (0.10, 0.20, 0.30),
    (0.20, None, 0.40),
)


class Action(StrEnum):
    BUY = "compra"
    WATCH = "verifica"
    NO = "non_comprare"
    SELL = "vendi"
    NA = "non_valutabile"


ACTION_LABELS = {
    Action.BUY: "Compra a scaglioni",
    Action.WATCH: "Verifica",
    Action.NO: "Non comprare",
    Action.SELL: "Vendi o riduci",
    Action.NA: "Non valutabile",
}
# piu' alto = piu' aggressivo nell'acquisto; vendi e' a parte
_RANK = {Action.NA: 0, Action.NO: 1, Action.WATCH: 2, Action.BUY: 3}


def allowed_actions(model: Action) -> tuple[Action, ...]:
    """Azioni che un commento puo' scegliere: uguali o piu' prudenti di quella del modello.
    "Vendi" solo se lo dice il modello (che sa cosa hai in portafoglio)."""
    if model is Action.SELL:
        return (Action.SELL, Action.NO, Action.NA)
    return tuple(a for a, r in _RANK.items() if r <= _RANK[model])


class Tranche(BaseModel):
    model_config = ConfigDict(frozen=True)

    n: int
    top: float  # prezzo massimo dello scaglione
    bottom: float | None  # None = senza limite inferiore
    share: float  # quota della posizione prevista
    amount_eur: float | None  # quota x posizione prevista in euro, se nota
    reached: bool  # prezzo al limite superiore o sotto


class Plan(BaseModel):
    model_config = ConfigDict(frozen=True)

    action: Action
    label: str
    reasons: list[str]
    entry: float | None
    currency: str
    tranches: list[Tranche]
    reached_share: float  # quota degli scaglioni gia' raggiunti
    reached_eur: float | None
    position_eur: float | None
    version: str = PLAN_VERSION


def tranches_for(
    entry: float, price: float | None, position_eur: float | None = None
) -> list[Tranche]:
    out = []
    for i, (start, end, share) in enumerate(TRANCHES, 1):
        top = entry * (1 - start)
        bottom = entry * (1 - end) if end is not None else None
        out.append(
            Tranche(
                n=i,
                top=top,
                bottom=bottom,
                share=share,
                amount_eur=share * position_eur if position_eur is not None else None,
                reached=price is not None and price <= top * (1 + 1e-9),
            )
        )
    return out


def _fmt(x: float, ccy: str) -> str:
    return f"{x:,.2f} {ccy}".replace(",", "X").replace(".", ",").replace("X", ".")


def buy_plan(
    *,
    price: float | None,
    entry: float | None,
    bear: float | None,
    base: float | None,
    bull: float | None,
    quality: str | None,
    confidence: str | None,
    evaluable: bool,
    currency: str,
    held_eur: float = 0.0,
    position_eur: float | None = None,
) -> Plan:
    """Azione e scaglioni. Prezzi e valori nella stessa valuta (``currency``)."""
    reasons: list[str] = []
    tranches = tranches_for(entry, price, position_eur) if entry and entry > 0 else []
    held = held_eur > 0

    def plan(action: Action) -> Plan:
        share = sum(t.share for t in tranches if t.reached) if action is Action.BUY else 0.0
        return Plan(
            action=action,
            label=ACTION_LABELS[action],
            reasons=reasons,
            entry=entry,
            currency=currency,
            tranches=tranches,
            reached_share=round(share, 4),
            reached_eur=share * position_eur if position_eur is not None else None,
            position_eur=position_eur,
        )

    if not evaluable or price is None or entry is None or entry <= 0:
        reasons.append("scheda non valutabile o prezzo di ingresso mancante")
        return plan(Action.NA)
    if held and bull is not None and price > bull:
        reasons.append(f"in portafoglio e prezzo sopra il Bull ({_fmt(bull, currency)})")
        return plan(Action.SELL)
    if held and quality == "bassa" and base is not None and price > base:
        reasons.append(
            f"in portafoglio, qualita' bassa e prezzo sopra il Base ({_fmt(base, currency)})"
        )
        return plan(Action.SELL)
    if price <= entry * (1 + 1e-9):
        if quality == "bassa":
            reasons.append("prezzo sotto il prezzo di ingresso ma qualita' bassa")
            return plan(Action.WATCH)
        if confidence == "bassa":
            reasons.append("prezzo sotto il prezzo di ingresso ma confidenza bassa")
            return plan(Action.WATCH)
        n = sum(1 for t in tranches if t.reached)
        reasons.append(
            f"prezzo al prezzo di ingresso ({_fmt(entry, currency)}) o sotto: "
            f"{n} scaglion{'e' if n == 1 else 'i'} su {len(tranches)} raggiunt"
            f"{'o' if n == 1 else 'i'}"
        )
        if bear is not None and price < bear:
            reasons.append(f"prezzo sotto anche il Bear ({_fmt(bear, currency)})")
        return plan(Action.BUY)
    if price <= entry * (1 + NEAR_ENTRY):
        reasons.append(
            f"prezzo entro il {NEAR_ENTRY:.0%} sopra il prezzo di ingresso "
            f"({_fmt(entry, currency)}): preparati"
        )
        return plan(Action.WATCH)
    reasons.append(
        f"prezzo oltre il {NEAR_ENTRY:.0%} sopra il prezzo di ingresso ({_fmt(entry, currency)})"
    )
    return plan(Action.NO)


def plan_from_card(card: dict[str, Any]) -> Plan:
    """Azione e scaglioni dalla sola scheda salvata (valuta della valutazione, prezzo di
    ingresso calcolato, senza portafoglio: "vendi" compare solo nella watchlist operativa)."""
    values = card.get("values") or {}
    return buy_plan(
        price=card.get("price"),
        entry=card.get("entry_price"),
        bear=values.get("bear"),
        base=values.get("base"),
        bull=values.get("bull"),
        quality=(card.get("quality") or {}).get("level"),
        confidence=card.get("confidence_level"),
        evaluable=card.get("judgment") != NOT_EVALUABLE,
        currency=card.get("currency") or "",
    )
