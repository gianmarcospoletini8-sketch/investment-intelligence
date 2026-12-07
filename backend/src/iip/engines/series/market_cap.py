"""Capitalizzazione di borsa a una data, con i soli dati noti a quella data.

capitalizzazione(T) = azioni in circolazione(ultimo deposito noto a T)
                      x rapporto degli split tra la data delle azioni e T
                      x chiusura grezza di T

Le azioni vengono dalla copertina del deposito (``dei:EntityCommonStockSharesOutstanding``,
la piu' recente) o, in mancanza, dallo stato patrimoniale. Per gli emittenti con piu' classi
di azioni la copertina puo' riportare una sola classe: se differisce di oltre il 10% dal dato
di bilancio, il valore viene segnalato come da verificare.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, datetime, timedelta
from decimal import Decimal

from pydantic import BaseModel, ConfigDict

from iip.core.units import UnitKind
from iip.dal.asof import facts_as_of
from iip.dal.models import CorporateAction, CorporateActionKind, Fact, PriceAdjustment, PriceBar

SHARE_CONCEPTS = (
    "dei:EntityCommonStockSharesOutstanding",
    "us-gaap:CommonStockSharesOutstanding",
    "ifrs-full:NumberOfSharesOutstanding",
)
# Ripiego se mancano le azioni in circolazione (frequente nei bilanci ESEF): media
# ponderata delle azioni dell'esercizio, dichiarata come stima.
FALLBACK_SHARE_CONCEPTS = ("ifrs-full:WeightedAverageShares",)
ALL_SHARE_CONCEPTS = (*SHARE_CONCEPTS, *FALLBACK_SHARE_CONCEPTS)  # da chiedere al database
# Azioni piu' vecchie di cosi' rispetto alla data: valore segnalato come poco aggiornato.
SHARES_STALE_DAYS = 200
# Un prezzo gia' rettificato per split e' accettato solo se scaricato a ridosso della
# seduta: dopo, potrebbe incorporare split successivi alla data.
ADJUSTED_PRICE_MAX_LAG_DAYS = 10
CLASS_MISMATCH = 0.10


class MarketCap(BaseModel):
    model_config = ConfigDict(frozen=True)

    as_of: datetime
    value: float | None
    currency: str | None
    shares: float | None
    shares_date: date | None
    shares_concept: str | None
    split_factor: float = 1.0
    price: float | None = None
    price_date: date | None = None
    reason: str | None = None  # perche' il valore manca
    warnings: tuple[str, ...] = ()


def market_cap(
    share_facts: Sequence[Fact],
    bars: Sequence[PriceBar],
    actions: Sequence[CorporateAction],
    as_of: datetime,
) -> MarketCap:
    known_bars = sorted(
        (b for b in bars if b.provenance.known_at <= as_of), key=lambda b: b.trade_date
    )
    empty = {
        "as_of": as_of,
        "value": None,
        "currency": None,
        "shares": None,
        "shares_date": None,
        "shares_concept": None,
    }
    if not known_bars:
        return MarketCap(**empty, reason="nessun prezzo noto alla data")
    bar = known_bars[-1]
    warnings: list[str] = []
    if bar.adjustment is PriceAdjustment.UNKNOWN:
        return MarketCap(**empty, reason="rettifica del prezzo sconosciuta")
    if bar.adjustment is PriceAdjustment.SPLIT_DIVIDEND:
        return MarketCap(
            **empty, reason="prezzo rettificato per i dividendi, non e' il prezzo di borsa"
        )
    if bar.adjustment is PriceAdjustment.SPLIT:
        lag = (bar.provenance.retrieved_at.date() - bar.trade_date).days
        if lag > ADJUSTED_PRICE_MAX_LAG_DAYS:
            return MarketCap(
                **empty,
                reason=(
                    f"prezzo rettificato per split scaricato {lag} giorni dopo la seduta: "
                    "potrebbe contenere split successivi"
                ),
            )
        warnings.append(
            "prezzo rettificato per split dalla fonte, scaricato a ridosso della seduta"
        )

    known = [
        f
        for f in facts_as_of(share_facts, as_of)
        if f.metric in SHARE_CONCEPTS and f.unit.kind is UnitKind.SHARES and f.value > 0
    ]
    latest: dict[str, Fact] = {}
    for c in SHARE_CONCEPTS:
        cands = [f for f in known if f.metric == c]
        if cands:
            latest[c] = max(cands, key=lambda f: (f.period.end, f.provenance.known_at))
    if not latest:
        fallback = [
            f
            for f in facts_as_of(share_facts, as_of)
            if f.metric in FALLBACK_SHARE_CONCEPTS
            and f.unit.kind is UnitKind.SHARES
            and f.value > 0
        ]
        if not fallback:
            return MarketCap(
                **empty, reason="azioni in circolazione non presenti nei depositi noti"
            )
        best = max(fallback, key=lambda f: (f.period.end, f.provenance.known_at))
        latest[best.metric] = best
        warnings.append(
            "azioni in circolazione non dichiarate: usata la media ponderata dell'esercizio "
            "(stima, scarto tipico di pochi punti per riacquisti o emissioni)"
        )
    concept = next(c for c in ALL_SHARE_CONCEPTS if c in latest)
    chosen = latest[concept]
    shares = float(chosen.value * Decimal(str(chosen.unit.scale)))
    others = [
        float(f.value * Decimal(str(f.unit.scale))) for c, f in latest.items() if c != concept
    ]
    if any(abs(o / shares - 1) > CLASS_MISMATCH for o in others):
        warnings.append(
            "azioni della copertina e di bilancio diverse di oltre il 10%: possibili piu' "
            "classi di azioni, valore da verificare"
        )
    shares_date = chosen.period.end
    factor = 1.0
    for a in actions:
        if (
            a.kind is CorporateActionKind.SPLIT
            and a.provenance.known_at <= as_of
            and a.value > 0
            and shares_date < a.ex_date <= bar.trade_date
        ):
            factor *= float(a.value)
    if factor != 1.0:
        warnings.append(
            f"azioni corrette per split successivi alla data del deposito (x{factor:g})"
        )
    if bar.trade_date - shares_date > timedelta(days=SHARES_STALE_DAYS):
        warnings.append(f"azioni in circolazione al {shares_date}: dato poco aggiornato")
    price = float(bar.close)
    return MarketCap(
        as_of=as_of,
        value=shares * factor * price,
        currency=bar.currency,
        shares=shares * factor,
        shares_date=shares_date,
        shares_concept=concept,
        split_factor=factor,
        price=price,
        price_date=bar.trade_date,
        warnings=tuple(warnings),
    )
