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

**Scaglioni** (versione 2): la posizione prevista (dalla regola di dimensione) si compra in
quattro parti man mano che il prezzo scende sotto il prezzo di ingresso I.

- *Passo adattivo*: la distanza tra uno scaglione e l'altro e' un terzo della volatilita'
  annua del titolo, fra il 5% e il 15% (10% se la volatilita' non e' nota). Un titolo
  tranquillo ha scaglioni stretti, uno che si muove molto li ha larghi: cosi' gli scaglioni
  non scattano tutti in una settimana normale.
- *Quote secondo la qualita'*: qualita' alta 35/25/20/20 (un'azienda eccellente raramente
  scende molto: si compra di piu' subito); media 25/25/25/25; bassa 15/20/30/35 (si compra
  di piu' solo se lo sconto e' grande). Qualita' non nota = media.
- *Il Bear*: lo scaglione che arriva sotto il Bear e' segnalato: li' il prezzo sconta
  gia' lo scenario pessimista.
- *Tempo tra gli acquisti*: almeno 21 giorni tra un acquisto simulato e il successivo
  dello stesso titolo, anche se il prezzo attraversa piu' scaglioni insieme (non prendere
  "il coltello che cade" in un colpo solo e lascia il tempo di rileggere la scheda).
- Se un nuovo bilancio abbassa il valore Base, il prezzo di ingresso e quindi gli
  scaglioni si ricalcolano da soli.

Uno scaglione e' "raggiunto" quando il prezzo e' al suo limite superiore o sotto. Sono
regole meccaniche della piattaforma, non consulenza finanziaria.
"""

from __future__ import annotations

from datetime import date, timedelta
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict

from iip.engines.decision.judge import NOT_EVALUABLE

PLAN_VERSION = "2.0"
NEAR_ENTRY = 0.10  # fino al 10% sopra il prezzo di ingresso: verifica
STEP_MIN = 0.05
STEP_MAX = 0.15
STEP_DEFAULT = 0.10  # volatilita' non nota
STEP_VOL_DIVISOR = 3.0  # passo = volatilita' annua / 3
MIN_DAYS_BETWEEN = 21  # giorni tra due acquisti simulati dello stesso titolo
SHARES: dict[str, tuple[float, ...]] = {
    "alta": (0.35, 0.25, 0.20, 0.20),
    "media": (0.25, 0.25, 0.25, 0.25),
    "bassa": (0.15, 0.20, 0.30, 0.35),
}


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
    below_bear: bool  # lo scaglione comincia sotto il Bear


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
    step: float | None  # distanza tra scaglioni, quota del prezzo di ingresso
    step_source: str | None
    shares_rule: str | None
    wait_until: date | None  # prossimo acquisto non prima di (tempo tra gli acquisti)
    version: str = PLAN_VERSION


def step_for(volatility: float | None) -> tuple[float, str]:
    """Passo tra gli scaglioni dalla volatilita' annua del titolo."""
    if volatility is None or volatility != volatility or volatility <= 0:
        return STEP_DEFAULT, "volatilita' non nota: passo del 10%"
    step = min(STEP_MAX, max(STEP_MIN, volatility / STEP_VOL_DIVISOR))
    return round(step, 4), (
        f"un terzo della volatilita' annua ({volatility:.0%}), fra il 5% e il 15%"
    )


def shares_for(quality: str | None) -> tuple[tuple[float, ...], str]:
    key = quality if quality in SHARES else "media"
    shares = SHARES[key]
    text = "/".join(f"{x * 100:.0f}" for x in shares)
    what = f"qualita' {quality}" if quality in SHARES else "qualita' non nota"
    return shares, f"{what}: {text}"


def tranches_for(
    entry: float,
    price: float | None,
    position_eur: float | None = None,
    step: float = STEP_DEFAULT,
    shares: tuple[float, ...] = SHARES["media"],
    bear: float | None = None,
) -> list[Tranche]:
    out = []
    last = len(shares) - 1
    for i, share in enumerate(shares):
        top = entry * (1 - i * step)
        bottom = entry * (1 - (i + 1) * step) if i < last else None
        out.append(
            Tranche(
                n=i + 1,
                top=top,
                bottom=bottom,
                share=share,
                amount_eur=share * position_eur if position_eur is not None else None,
                reached=price is not None and price <= top * (1 + 1e-9),
                below_bear=bear is not None and top < bear * (1 - 1e-9),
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
    volatility: float | None = None,
    last_buy: date | None = None,
    today: date | None = None,
) -> Plan:
    """Azione e scaglioni. Prezzi e valori nella stessa valuta (``currency``)."""
    reasons: list[str] = []
    step, step_source = step_for(volatility)
    shares, shares_rule = shares_for(quality)
    tranches = (
        tranches_for(entry, price, position_eur, step, shares, bear) if entry and entry > 0 else []
    )
    held = held_eur > 0
    wait_until = None
    if last_buy is not None and today is not None:
        nxt = last_buy + timedelta(days=MIN_DAYS_BETWEEN)
        if nxt > today:
            wait_until = nxt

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
            step=step if tranches else None,
            step_source=step_source if tranches else None,
            shares_rule=shares_rule if tranches else None,
            wait_until=wait_until if action is Action.BUY else None,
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
        if wait_until is not None:
            reasons.append(
                f"ultimo acquisto simulato il {last_buy}: prossimo scaglione non prima del "
                f"{wait_until}"
            )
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
        volatility=(card.get("facts") or {}).get("volatilita_1a"),
    )
