"""Watchlist operativa e checklist prima di un acquisto, dal database (ADR 0026).

Parte dall'ultima scheda decisionale salvata di ogni titolo (``decision_snapshot``) e
aggiunge: il prezzo di ingresso scritto da te (``entry_target``), la distanza del prezzo
attuale dal prezzo di ingresso che vale (il tuo se c'e', altrimenti quello calcolato) e
quanto comprare con le regole di ``engines.decision.operational``. Tutti i prezzi sono
nella valuta di quotazione, quella che vedi dal broker; gli importi in euro.

Finche' il portafoglio simulato (5.4) non esiste, quanto hai gia' nel titolo e nel settore
lo indichi tu nella checklist (0 se non lo indichi).
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from iip.analysis.decision import DISCLAIMER, latest_cards
from iip.analysis.screener import eur_per_unit
from iip.config import Settings
from iip.core.watchlist import Watchlist
from iip.db.repository import Repository
from iip.db.schema import BuyCheckRow, EntryTargetRow
from iip.engines.decision.judge import NOT_EVALUABLE
from iip.engines.decision.operational import (
    MODEL_VERSION,
    Answers,
    CheckInput,
    SizingRules,
    effective_entry,
    position_size,
    run_checklist,
)
from iip.engines.decision.plan import buy_plan

# (valore per titolo, valore per settore) in euro, dal portafoglio simulato
Holdings = tuple[dict[str, float], dict[str, float]]

CHECK_DISCLAIMER = (
    "La checklist controlla la coerenza con regole che hai scelto tu (prezzo di ingresso, "
    "dimensione, tetti): non e' un consiglio di acquisto ne' consulenza finanziaria."
)


def rules_from(settings: Settings) -> SizingRules:
    """Regole di dimensione dal file .env (IIP_DECISION_*)."""
    return SizingRules(
        capital_eur=settings.decision_capital_eur,
        risk_per_position=settings.decision_risk_per_position,
        max_stock=settings.decision_max_stock,
        max_sector=settings.decision_max_sector,
    )


def _f(x: Any) -> float | None:
    return float(x) if x is not None else None


def _listing(card: dict[str, Any], fallback_currency: str) -> dict[str, Any]:
    """Prezzo, ingresso calcolato e valore Base nella valuta di quotazione."""
    val_price = card.get("price")
    price = card.get("prezzo_quotazione") or val_price
    ratio = price / val_price if price and val_price else 1.0
    values = card.get("values") or {}
    base = values.get("base")
    entry = card.get("ingresso_quotazione")
    if entry is None and card.get("entry_price") is not None:
        entry = card["entry_price"] * ratio
    return {
        "currency": card.get("valuta_quotazione") or fallback_currency,
        "price": price,
        "base": base * ratio if base is not None else None,
        "bear": values["bear"] * ratio if values.get("bear") is not None else None,
        "bull": values["bull"] * ratio if values.get("bull") is not None else None,
        "entry": entry,
    }


def _days_since(price_date: str | None, as_of: datetime) -> int | None:
    if not price_date:
        return None
    try:
        d = date.fromisoformat(price_date[:10])
    except ValueError:
        return None
    return (as_of.date() - d).days


def _row(
    repo: Repository,
    card: dict[str, Any],
    personal: EntryTargetRow | None,
    currency: str,
    rules: SizingRules,
    as_of: datetime,
    holdings: Holdings = ({}, {}),
    last_buy: date | None = None,
) -> dict[str, Any]:
    lst = _listing(card, currency)
    personal_price = _f(personal.price) if personal is not None else None
    entry, source = effective_entry(personal_price, lst["entry"])
    price = lst["price"]
    k = eur_per_unit(repo, lst["currency"], as_of)
    price_eur = price * k if price is not None and k is not None else None
    facts = card.get("facts") or {}
    stock = holdings[0].get(card["id"], 0.0)
    sector = holdings[1].get(card.get("sector") or "", 0.0)
    sizing = position_size(rules, facts.get("calo_peggiore_12m"), price_eur, stock, sector)
    piano = buy_plan(
        price=price,
        entry=entry,
        bear=lst["bear"],
        base=lst["base"],
        bull=lst["bull"],
        quality=(card.get("quality") or {}).get("level"),
        confidence=card.get("confidence_level"),
        evaluable=card["judgment"] != NOT_EVALUABLE,
        currency=lst["currency"],
        held_eur=stock,
        position_eur=sizing.amount_eur,
        volatility=facts.get("volatilita_1a"),
        last_buy=last_buy,
        today=as_of.date(),
    )
    return {
        "id": card["id"],
        "sector": card.get("sector"),
        "judgment": card["judgment"],
        # non valutabile: la dimensione si calcola ma non si mostra come indicazione
        "evaluable": card["judgment"] != NOT_EVALUABLE,
        "zone": card.get("zone"),
        "zone_label": card.get("zone_label"),
        "quality": (card.get("quality") or {}).get("level"),
        "confidence_level": card.get("confidence_level"),
        "currency": lst["currency"],
        "price": price,
        "price_date": card.get("price_date"),
        "price_eur": price_eur,
        "base_value": lst["base"],
        "computed_entry": lst["entry"],
        "personal_entry": personal_price,
        "personal_note": personal.note if personal is not None else None,
        "personal_since": personal.created_at.isoformat() if personal is not None else None,
        "entry": entry,
        "entry_source": source,
        "distance_to_entry": price / entry - 1 if price and entry else None,
        "momentum_12_1": facts.get("momentum_12_1"),
        "sizing": sizing.model_dump(mode="json"),
        "piano": piano.model_dump(mode="json"),
        "nel_simulato_eur": stock,
        "settore_nel_simulato_eur": sector,
        "snapshot_id": card.get("snapshot_id"),
        "scheda_del": card.get("as_of"),
    }


def last_buys(repo: Repository, as_of: datetime) -> dict[str, date]:
    """Ultimo acquisto simulato (non annullato) di ogni titolo, fino alla data."""
    orders = [o for o in repo.paper_orders() if o.decided <= as_of.date()]
    cancelled = {o.target_id for o in orders if o.side == "annulla" and o.target_id is not None}
    out: dict[str, date] = {}
    for o in orders:
        if o.side == "compra" and o.id not in cancelled:
            out[o.instrument] = max(out.get(o.instrument, o.decided), o.decided)
    return out


def _sort(row: dict[str, Any]) -> tuple[int, float, str]:
    d = row["distance_to_entry"]
    return (0 if d is not None else 1, d if d is not None else 0.0, row["id"])


def operational_watchlist(
    repo: Repository,
    wl: Watchlist,
    as_of: datetime,
    rules: SizingRules,
    holdings: Holdings = ({}, {}),
) -> dict[str, Any]:
    """Ogni titolo con scheda: prezzi di ingresso, distanza, quanto comprare. Ordinati dal
    piu' vicino al prezzo di ingresso."""
    cards = latest_cards(repo, as_of)["schede"]
    targets = repo.entry_targets()
    buys = last_buys(repo, as_of)
    rows = []
    for card in cards:
        item = wl.instrument(card["id"])
        if item is None:
            continue
        rows.append(
            _row(
                repo,
                card,
                targets.get(card["id"]),
                item.currency,
                rules,
                as_of,
                holdings,
                buys.get(card["id"]),
            )
        )
    return {
        "as_of": as_of.isoformat(),
        "regole": rules.model_dump(),
        "avvertenza": DISCLAIMER,
        "titoli": sorted(rows, key=_sort),
        "versione_modello": MODEL_VERSION,
    }


def set_entry_price(
    repo: Repository,
    wl: Watchlist,
    instrument: str,
    price: float | None,
    note: str,
    now: Callable[[], datetime],
) -> dict[str, Any]:
    """Scrive (o toglie, con ``price`` None) il tuo prezzo di ingresso, in valuta di
    quotazione."""
    item = wl.instrument(instrument)
    if item is None:
        raise ValueError(f"titolo non presente nella watchlist: {instrument}")
    if price is not None and price <= 0:
        raise ValueError("il prezzo di ingresso deve essere positivo")
    row = EntryTargetRow(
        instrument=instrument,
        created_at=now(),
        price=Decimal(str(price)) if price is not None else None,
        currency=item.currency,
        note=note.strip(),
    )
    repo.save_entry_target(row)
    return {
        "id": instrument,
        "prezzo": price,
        "valuta": item.currency,
        "nota": row.note,
        "dal": row.created_at.isoformat(),
    }


def buy_check(
    repo: Repository,
    wl: Watchlist,
    instrument: str,
    as_of: datetime,
    rules: SizingRules,
    answers: Answers,
    now: Callable[[], datetime],
    amount_eur: float | None = None,
    already_stock_eur: float | None = None,
    already_sector_eur: float | None = None,
    save: bool = False,
    holdings: Holdings = ({}, {}),
) -> dict[str, Any]:
    """Checklist sul titolo con l'ultima scheda salvata; ``save`` la registra. Quanto hai
    gia' nel titolo e nel settore: se non lo indichi, quello del portafoglio simulato."""
    item = wl.instrument(instrument)
    if item is None:
        raise ValueError(f"titolo non presente nella watchlist: {instrument}")
    if already_stock_eur is None:
        already_stock_eur = holdings[0].get(instrument, 0.0)
    if already_sector_eur is None:
        already_sector_eur = holdings[1].get(item.sector or "", 0.0)
    if min(already_stock_eur, already_sector_eur, amount_eur or 0.0) < 0:
        raise ValueError("gli importi non possono essere negativi")
    card = next((c for c in latest_cards(repo, as_of)["schede"] if c["id"] == instrument), None)
    if card is None:
        raise ValueError(f"{instrument}: nessuna scheda decisionale, ricalcola le schede")
    personal = repo.entry_targets().get(instrument)
    row = _row(repo, card, personal, item.currency, rules, as_of)
    sizing = position_size(
        rules,
        (card.get("facts") or {}).get("calo_peggiore_12m"),
        row["price_eur"],
        already_stock_eur,
        already_sector_eur,
    )
    amount = amount_eur if amount_eur is not None else sizing.amount_eur
    x = CheckInput(
        id=instrument,
        sector=item.sector,
        judgment=card["judgment"],
        evaluable=card["judgment"] != NOT_EVALUABLE,
        price=row["price"] or 0.0,
        currency=row["currency"],
        computed_entry=row["computed_entry"],
        personal_entry=row["personal_entry"],
        base_value=row["base_value"],
        quality_level=row["quality"],
        confidence_level=row["confidence_level"] or "bassa",
        days_since_price=_days_since(card.get("price_date"), as_of),
        momentum_12_1=row["momentum_12_1"],
        sizing=sizing,
        amount_eur=amount,
        already_stock_eur=already_stock_eur,
        already_sector_eur=already_sector_eur,
        rules=rules,
    )
    res = run_checklist(x, answers)
    shares = (
        int(amount / row["price_eur"] + 1e-9) if row["price_eur"] else None
    )  # azioni intere per l'importo scelto
    out: dict[str, Any] = {
        "id": instrument,
        "as_of": as_of.isoformat(),
        "avvertenza": CHECK_DISCLAIMER,
        "esito": res.outcome,
        "esito_testo": res.outcome_label,
        "voci": [i.model_dump(mode="json") for i in res.items],
        "prezzo": row["price"],
        "valuta": row["currency"],
        "prezzo_eur": row["price_eur"],
        "ingresso": res.effective_entry,
        "ingresso_fonte": res.entry_source,
        "importo_eur": amount,
        "azioni": shares,
        "gia_nel_titolo_eur": already_stock_eur,
        "gia_nel_settore_eur": already_sector_eur,
        "dimensione": sizing.model_dump(mode="json"),
        "risposte": answers.model_dump(),
        "scheda_id": card.get("snapshot_id"),
        "scheda_del": card.get("as_of"),
        "giudizio": card["judgment"],
        "versione_modello": res.model_version,
        "salvata_id": None,
    }
    if save:
        out["salvata_id"] = repo.save_buy_check(
            BuyCheckRow(
                instrument=instrument,
                created_at=now(),
                as_of=as_of,
                decision_snapshot_id=card.get("snapshot_id"),
                model_version=res.model_version,
                outcome=res.outcome,
                amount_eur=Decimal(str(round(amount, 2))),
                result=out,
            )
        )
    return out


def buy_check_history(repo: Repository, instrument: str) -> list[dict[str, Any]]:
    """Checklist salvate del titolo, dalla piu' recente."""
    return [
        {**r.result, "salvata_id": r.id, "salvata_il": r.created_at.isoformat()}
        for r in repo.buy_checks(instrument)
    ]


def format_table(out: dict[str, Any]) -> str:
    """Tabella per il terminale (``iip operativa``)."""
    head = (
        f"{'Titolo':<7} {'Prezzo':>10} {'Ingresso':>10} {'Fonte':<9} {'Distanza':>9} "
        f"{'Quanto':>7} {'EUR':>7} {'Azioni':>6}  Giudizio"
    )
    lines = [head, "-" * len(head)]
    for r in out["titoli"]:
        s = r["sizing"]

        def num(v: float | None, fmt: str = ",.2f") -> str:
            return format(v, fmt) if v is not None else "n.d."

        dist = f"{r['distance_to_entry']:+.0%}" if r["distance_to_entry"] is not None else "n.d."
        if r["evaluable"]:
            size = (
                f"{s['weight']:>7.1%} {s['amount_eur']:>7,.0f} "
                f"{s['shares'] if s['shares'] is not None else 'n.d.':>6}"
            )
        else:
            size = f"{'-':>7} {'-':>7} {'-':>6}"
        lines.append(
            f"{r['id']:<7} {num(r['price']):>10} {num(r['entry']):>10} "
            f"{r['entry_source'] or '-':<9} {dist:>9} {size}  {r['judgment']}"
        )
    rules = out["regole"]
    lines.append("")
    lines.append(
        f"Capitale {rules['capital_eur']:,.0f} EUR, rischio per posizione "
        f"{rules['risk_per_position']:.0%}, tetti {rules['max_stock']:.0%} per titolo e "
        f"{rules['max_sector']:.0%} per settore. Distanza = prezzo / ingresso - 1."
    )
    lines.append(out["avvertenza"])
    return "\n".join(lines)
