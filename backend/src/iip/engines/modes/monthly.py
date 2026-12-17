"""Cosa fare questo mese (ADR 0055). Motore puro.

Dalle quote obiettivo della modalita' (strumento -> quota del totale), da quanto si possiede
oggi e dal versamento del mese:

1. il versamento va prima agli strumenti piu' sotto la loro quota (ribilanciare **con i
   versamenti**, senza vendere e quindi senza imposte); se avanza, si divide secondo le quote;
2. un ordine cosi' piccolo che la commissione costerebbe piu' dello 0,5% non si fa: il suo
   importo passa all'ordine piu' grande del mese;
3. solo se, dopo i versamenti, uno strumento resta lontano dalla sua quota piu' di 5 punti
   o di un quarto della quota stessa (regola 5/25, Swedroe), si propone di vendere la parte
   in eccesso e comprare cio' che manca, con la stima dell'imposta sul guadagno.

Quello che si possiede fuori dalla modalita' resta fuori dal calcolo e si elenca a parte.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence

from pydantic import BaseModel, ConfigDict, Field

PLAN_VERSION = "1.0"
MAX_ORDER_COST = 0.005  # commissione massima accettata sul singolo ordine
ABS_BAND = 0.05
REL_BAND = 0.25
TAX_RATE = 0.26


class Target(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    nome: str
    quota: float = Field(ge=0, le=1)
    gruppo: str  # mondo / obbligazioni / oro / satellite / occasioni
    isin: str | None = None
    codice: str | None = None  # codice su Borsa Italiana o su un'altra borsa
    nota: str | None = None


class Holding(BaseModel):
    model_config = ConfigDict(frozen=True)

    valore_eur: float = Field(ge=0)
    versato_eur: float | None = Field(default=None, ge=0)  # per stimare l'imposta


class Order(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    nome: str
    gruppo: str
    azione: str  # compra / vendi
    importo_eur: float
    motivo: str
    imposta_stimata_eur: float | None = None
    isin: str | None = None
    codice: str | None = None


class Weight(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    nome: str
    gruppo: str
    obiettivo: float
    attuale: float | None
    dopo: float
    valore_eur: float
    valore_dopo_eur: float


class MonthlyPlan(BaseModel):
    model_config = ConfigDict(frozen=True)

    versamento_eur: float
    totale_attuale_eur: float
    totale_dopo_eur: float
    ordini: list[Order]
    pesi: list[Weight]
    fuori_modalita: dict[str, float]
    ribilanciamento_con_vendite: bool
    avvisi: list[str]
    versione: str = PLAN_VERSION


def _distribute(
    amount: float, gaps: Mapping[str, float], quotas: Mapping[str, float]
) -> dict[str, float]:
    """Prima i buchi (in proporzione), poi l'eventuale resto secondo le quote."""
    pos = {k: g for k, g in gaps.items() if g > 0}
    need = sum(pos.values())
    if need >= amount and need > 0:
        return {k: amount * g / need for k, g in pos.items()}
    out = dict(pos)
    rest = amount - need
    qs = sum(quotas.values())
    if rest > 0 and qs > 0:
        for k, q in quotas.items():
            out[k] = out.get(k, 0.0) + rest * q / qs
    return out


def _merge_small(buys: dict[str, float], min_order: float) -> tuple[dict[str, float], list[str]]:
    if min_order <= 0 or not buys:
        return buys, []
    big = max(buys, key=lambda k: (buys[k], k))
    out = {k: v for k, v in buys.items() if v >= min_order or k == big}
    moved = [k for k in buys if k not in out]
    for k in moved:
        out[big] += buys[k]
    return out, moved


def _tax(sell: float, h: Holding | None, rate: float) -> float | None:
    if h is None or h.versato_eur is None or h.valore_eur <= 0:
        return None
    gain_share = max(0.0, 1 - h.versato_eur / h.valore_eur)
    return sell * gain_share * rate


def _consolidate(orders: list[Order]) -> list[Order]:
    """Un solo ordine per strumento e verso: vendite prima, poi acquisti dal piu' grande."""
    merged: dict[tuple[str, str], Order] = {}
    for o in orders:
        k = (o.id, o.azione)
        if k in merged:
            m = merged[k]
            reason = m.motivo if o.motivo == m.motivo else f"{m.motivo}; {o.motivo}"
            merged[k] = m.model_copy(
                update={"importo_eur": m.importo_eur + o.importo_eur, "motivo": reason}
            )
        else:
            merged[k] = o
    return sorted(merged.values(), key=lambda o: (o.azione != "vendi", -o.importo_eur, o.id))


def monthly_plan(
    targets: Sequence[Target],
    holdings: Mapping[str, Holding],
    contribution: float,
    commission_eur: float = 0.0,
    allow_sales: bool = True,
    tax_rate: float = TAX_RATE,
) -> MonthlyPlan:
    if not targets:
        raise ValueError("la modalita' non ha strumenti")
    qsum = sum(t.quota for t in targets)
    if qsum <= 0:
        raise ValueError("quote della modalita' tutte a zero")
    tg = {t.id: t.model_copy(update={"quota": t.quota / qsum}) for t in targets}
    quotas = {k: t.quota for k, t in tg.items()}
    held = {k: holdings[k].valore_eur if k in holdings else 0.0 for k in tg}
    outside = {k: h.valore_eur for k, h in holdings.items() if k not in tg and h.valore_eur > 0}
    now_total = sum(held.values())
    total = now_total + max(contribution, 0.0)
    warnings: list[str] = []
    gaps = {k: quotas[k] * total - held[k] for k in tg}
    buys = _distribute(max(contribution, 0.0), gaps, quotas)
    min_order = commission_eur / MAX_ORDER_COST if commission_eur > 0 else 0.0
    buys, moved = _merge_small({k: v for k, v in buys.items() if v > 0.005}, min_order)
    if moved:
        warnings.append(
            f"Ordini sotto {min_order:,.0f} EUR rimandati (la commissione di "
            f"{commission_eur:,.2f} EUR costerebbe piu' dello 0,5%): "
            + ", ".join(sorted(moved))
            + ". L'importo va all'acquisto piu' grande del mese."
        )
    after = {k: held[k] + buys.get(k, 0.0) for k in tg}
    orders: list[Order] = []
    for k, v in sorted(buys.items(), key=lambda kv: -kv[1]):
        t = tg[k]
        reason = (
            "sotto la sua quota: il versamento la riavvicina"
            if gaps[k] > 0
            else "versamento diviso secondo le quote"
        )
        orders.append(
            Order(
                id=k,
                nome=t.nome,
                gruppo=t.gruppo,
                azione="compra",
                importo_eur=v,
                motivo=reason,
                isin=t.isin,
                codice=t.codice,
            )
        )
    drift = {k: (after[k] / total - quotas[k]) if total > 0 else 0.0 for k in tg}
    off = [
        k
        for k in tg
        if total > 0
        and (abs(drift[k]) > ABS_BAND or (quotas[k] > 0 and abs(drift[k]) / quotas[k] > REL_BAND))
    ]
    rebalanced = False
    if off and allow_sales and total > 0:
        rebalanced = True
        sells = {k: after[k] - quotas[k] * total for k in tg if after[k] > quotas[k] * total}
        need = {k: quotas[k] * total - after[k] for k in tg if after[k] < quotas[k] * total}
        for k, v in sorted(sells.items(), key=lambda kv: -kv[1]):
            if v < max(min_order, 1.0):
                continue
            t = tg[k]
            orders.append(
                Order(
                    id=k,
                    nome=t.nome,
                    gruppo=t.gruppo,
                    azione="vendi",
                    importo_eur=v,
                    isin=t.isin,
                    codice=t.codice,
                    motivo="troppo sopra la sua quota anche dopo il versamento (regola 5/25)",
                    imposta_stimata_eur=_tax(v, holdings.get(k), tax_rate),
                )
            )
            after[k] -= v
        for k, v in sorted(need.items(), key=lambda kv: -kv[1]):
            if v < max(min_order, 1.0):
                continue
            t = tg[k]
            orders.append(
                Order(
                    id=k,
                    nome=t.nome,
                    gruppo=t.gruppo,
                    azione="compra",
                    importo_eur=v,
                    isin=t.isin,
                    codice=t.codice,
                    motivo="ribilanciamento con il ricavato delle vendite",
                )
            )
            after[k] += v
        deficit = sum(need.values())
        if contribution > 0 and any(o.azione == "vendi" for o in orders):
            months = math.ceil(deficit / contribution)
            warnings.append(
                f"Le vendite sono facoltative: se preferisci non pagare imposte ora, saltale e "
                f"continua con i versamenti; con {contribution:,.0f} EUR al mese le quote si "
                f"riallineano in circa {months} mesi."
            )
        if any(o.azione == "vendi" and o.imposta_stimata_eur is None for o in orders):
            warnings.append(
                "Per stimare l'imposta di una vendita indica quanto hai versato in quello "
                "strumento."
            )
    elif off:
        warnings.append(
            "Alcune quote restano lontane dall'obiettivo: con versamenti piu' grandi o nei "
            "prossimi mesi si riavvicinano senza vendere."
        )
    orders = _consolidate(orders)
    weights = [
        Weight(
            id=k,
            nome=t.nome,
            gruppo=t.gruppo,
            obiettivo=quotas[k],
            attuale=held[k] / now_total if now_total > 0 else None,
            dopo=after[k] / total if total > 0 else 0.0,
            valore_eur=held[k],
            valore_dopo_eur=after[k],
        )
        for k, t in tg.items()
    ]
    if outside:
        warnings.append(
            "Strumenti che possiedi fuori da questa modalita' (non toccati dal piano): "
            + ", ".join(sorted(outside))
            + ". Se erano nel satellite e non sono piu' nella lista, si vendono al "
            "prossimo ribilanciamento della strategia."
        )
    return MonthlyPlan(
        versamento_eur=max(contribution, 0.0),
        totale_attuale_eur=now_total,
        totale_dopo_eur=sum(after.values()),
        ordini=orders,
        pesi=weights,
        fuori_modalita=outside,
        ribilanciamento_con_vendite=rebalanced,
        avvisi=warnings,
    )
