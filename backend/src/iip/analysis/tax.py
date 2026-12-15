"""Fiscalita' italiana applicata al portafoglio simulato e al calcolatore (ADR 0039).

La categoria fiscale di ogni titolo viene dalla watchlist (campo ``fiscale``) o e' dedotta:
emittente -> azione; ETF quotato in euro -> armonizzato (UCITS); ETF in altre valute ->
non armonizzato (gli ETF americani non sono acquistabili da un privato in Italia e hanno
una tassazione diversa).
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from iip.analysis.paper import local_day, paper_state
from iip.config import Settings
from iip.core.watchlist import WatchedInstrument, Watchlist
from iip.db.repository import Repository
from iip.engines.tax.italy import (
    CATEGORY_LABELS,
    RULES_VERSION,
    STAMP_DUTY,
    Category,
    LossCarry,
    Operation,
    Realized,
    Regime,
    compute_tax,
    expiring,
    harvest_ideas,
    realize,
    sale_tax_preview,
    stamp_duty,
)

NOTE = (
    "Stima con le regole fiscali italiane in vigore nel 2026 (versione {v}): non sostituisce "
    "il rendiconto del broker ne' un commercialista. Le regole vanno ricontrollate quando "
    "cambia la legge."
)


def tax_category(item: WatchedInstrument | None) -> tuple[Category, bool]:
    """(categoria, dedotta?)."""
    if item is None:
        return Category.STOCK, True
    if item.fiscale:
        return Category(item.fiscale), False
    if item.subject:
        return Category.STOCK, True
    return (Category.ETF if item.currency == "EUR" else Category.ETF_NON_UCITS), True


def carry_from_settings(settings: Settings) -> list[LossCarry]:
    out = []
    for year, amount in settings.tax_carry_eur.items():
        if amount > 0:
            out.append(LossCarry(year=int(year), amount_eur=float(amount), origin="dal .env"))
    return out


def regime_of(value: str | None, settings: Settings) -> Regime:
    return Regime(value or settings.tax_regime)


def _result_json(res: Any, today: date) -> dict[str, Any]:
    out: dict[str, Any] = res.model_dump(mode="json")
    out["zainetto"] = [
        {**c.model_dump(mode="json"), "scade": c.expires.isoformat()} for c in res.carry
    ]
    out["in_scadenza"] = [
        {**c.model_dump(mode="json"), "scade": c.expires.isoformat()}
        for c in expiring(res.carry, today)
    ]
    out["categorie"] = {c.value: CATEGORY_LABELS[c] for c in Category}
    out["avvertenza"] = NOTE.format(v=RULES_VERSION)
    return out


def paper_tax(
    repo: Repository, wl: Watchlist, as_of: datetime, settings: Settings, regime: str | None
) -> dict[str, Any]:
    """Imposte sulle vendite del portafoglio simulato, zainetto, imposta se si vendesse
    oggi ogni posizione e bollo stimato; rendimento dopo le imposte."""
    today = local_day(as_of)
    reg = regime_of(regime, settings)
    if not repo.paper_orders():
        res = compute_tax([], reg, carry_from_settings(settings), today)
        return {**_result_json(res, today), "posizioni": [], "simulato": None}
    state = paper_state(repo, wl, as_of, settings)
    realized: list[Realized] = []
    for t in state["trades"]:
        if t["status"] == "eseguito" and t.get("realized_eur") is not None:
            cat, _ = tax_category(wl.instrument(t["instrument"]))
            realized.append(
                Realized(
                    day=date.fromisoformat(t["executed"]),
                    instrument=t["instrument"],
                    category=cat,
                    result_eur=float(t["realized_eur"]),
                )
            )
    res = compute_tax(realized, reg, carry_from_settings(settings), today)
    positions = []
    invested = 0.0
    latent_gains: list[tuple[str, Category, float]] = []
    for p in state["positions"]:
        cat, guessed = tax_category(wl.instrument(p["instrument"]))
        latent_gains.append((p["instrument"], cat, float(p["unrealized_eur"])))
        prev = sale_tax_preview(float(p["unrealized_eur"]), cat, res.carry, today)
        invested += float(p["value_eur"])
        positions.append(
            {
                "titolo": p["instrument"],
                "categoria": cat.value,
                "categoria_dedotta": guessed,
                "valore_eur": p["value_eur"],
                "risultato_eur": p["unrealized_eur"],
                **prev,
            }
        )
    start = date.fromisoformat(state["start"]) if state.get("start") else today
    days = (today - max(start, date(today.year, 1, 1))).days
    bollo = stamp_duty(invested, max(days, 0))
    latent = sum(float(p["imposta_eur"]) for p in positions)
    capital = float(state["capital"])
    nav = float(state["nav"])
    after_tax = nav - res.tax_total_eur - latent - bollo
    soon = expiring(res.carry, today)
    ideas = harvest_ideas(sum(c.amount_eur for c in soon), latent_gains) if soon else []
    return {
        **_result_json(res, today),
        "posizioni": positions,
        "idee_zainetto": [i.model_dump(mode="json") for i in ideas],
        "bollo_stimato_eur": bollo,
        "bollo_aliquota": STAMP_DUTY,
        "simulato": {
            "capitale_eur": capital,
            "valore_eur": nav,
            "rendimento_lordo": nav / capital - 1 if capital else None,
            "imposte_pagate_eur": res.tax_total_eur,
            "imposte_latenti_eur": latent,
            "valore_dopo_imposte_eur": after_tax,
            "rendimento_dopo_imposte": after_tax / capital - 1 if capital else None,
        },
        "nota_dividendi": (
            "Nel simulato i dividendi sono reinvestiti lordi dentro il prezzo: qui finiscono "
            "nel guadagno e sono tassati al 26% alla vendita (stima vicina al vero per gli "
            "ETF ad accumulazione, approssimata per le azioni)."
        ),
    }


def calculate(
    operations: list[dict[str, Any]],
    carry: list[dict[str, Any]],
    regime: str,
    today: date,
) -> dict[str, Any]:
    """Calcolatore: operazioni scritte a mano -> imposte, zainetto e posizioni rimaste."""
    ops = [Operation.model_validate(o) for o in operations]
    realized, positions = realize(ops)
    res = compute_tax(realized, Regime(regime), [LossCarry.model_validate(c) for c in carry], today)
    return {
        **_result_json(res, today),
        "vendite": [r.model_dump(mode="json") for r in realized],
        "posizioni_rimaste": positions,
    }


def expiring_losses(
    repo: Repository, wl: Watchlist, as_of: datetime, settings: Settings, within_days: int
) -> list[dict[str, Any]]:
    """Minusvalenze dello zainetto (impostazioni + simulato) che scadono entro
    ``within_days``, con le idee per usarle (ADR 0047)."""
    out = paper_tax(repo, wl, as_of, settings, None)
    today = local_day(as_of)
    soon = [
        c
        for c in out["zainetto"]
        if 0 <= (date.fromisoformat(c["scade"]) - today).days <= within_days
    ]
    return [{**c, "idee": out.get("idee_zainetto", [])} for c in soon]
