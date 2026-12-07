"""Serie as-of di un titolo: lettura dal database e riepilogo (``iip serie``, ADR 0013).

Sceglie la fonte dei prezzi (preferenze della watchlist, escluse quelle a rettifica
sconosciuta), legge barre ed eventi noti alla data, costruisce i rendimenti, la
capitalizzazione e il TTM, e restituisce un riepilogo con copertura e qualita'.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from iip.core.provenance import SourceTier
from iip.dal.models import PriceAdjustment, PriceBar
from iip.db.repository import Repository
from iip.engines.fundamentals.concepts import ALL_CONCEPTS
from iip.engines.fundamentals.quarterly import build_quarters
from iip.engines.series.market_cap import ALL_SHARE_CONCEPTS, market_cap
from iip.engines.series.returns import ReturnKind, ReturnSeries, build_return_series, to_eur

# Quota di giorni confermati da una seconda fonte oltre la quale la serie conta come
# verificata da due fonti nel punteggio di qualita'.
AGREED_SHARE = 0.5
# La conferma si misura sull'ultimo anno della serie: e' il periodo che alimenta prezzo,
# momentum 12-1 e volatilita', ed e' l'unico che una seconda fonte gratuita come EODHD
# (1 anno di storico) puo' coprire. Gli anni prima restano a una fonte e lo si dice.
AGREEMENT_WINDOW_DAYS = 365


def choose_source(
    bars: dict[str, list[PriceBar]], prefs: list[str]
) -> tuple[str | None, list[str]]:
    """Prima fonte preferita con prezzi a rettifica nota; le altre sono elencate."""
    notes = []
    usable = {}
    for src, series in bars.items():
        if any(b.adjustment is PriceAdjustment.UNKNOWN for b in series):
            notes.append(f"{src}: rettifica dei prezzi sconosciuta, non usata")
        elif series:
            usable[src] = series
    order = [s for s in prefs if s in usable] + sorted(s for s in usable if s not in prefs)
    return (order[0] if order else None), notes


def _cumulative(rets: list[tuple[Any, float]]) -> float | None:
    if not rets:
        return None
    total = 1.0
    for _, r in rets:
        total *= 1 + r
    return total - 1


def load_series(
    repo: Repository, instrument: str, prefs: list[str], as_of: datetime, years: int
) -> tuple[ReturnSeries, list[str]]:
    end = as_of.date()
    start = end - timedelta(days=366 * years + 7)
    bars = repo.bars_as_of(instrument, start, end, as_of)
    source, notes = choose_source(bars, prefs)
    if source is None:
        raise ValueError(f"nessun prezzo validato e utilizzabile per {instrument} alla data")
    recent = max(start, end - timedelta(days=AGREEMENT_WINDOW_DAYS))
    recon = repo.bar_reconciliation(instrument, source, recent, end, as_of)
    days = sum(recon.values()) or 1
    agreeing = 2 if recon.get("agreed", 0) / days >= AGREED_SHARE else 1
    tier = repo.source_tier(source) or SourceTier.UNOFFICIAL
    series = build_return_series(
        bars[source],
        repo.actions_as_of(instrument, as_of),
        as_of,
        source_tier=tier,
        agreeing_sources=agreeing,
    )
    if agreeing == 1:
        notes.append(
            f"giorni dell'ultimo anno confermati da una seconda fonte: "
            f"{recon.get('agreed', 0)} su {days}"
        )
    if recent > start:
        older = repo.bar_reconciliation(
            instrument, source, start, recent - timedelta(days=1), as_of
        )
        n_old = sum(older.values())
        if n_old and older.get("agreed", 0) < n_old:
            notes.append(
                f"storico prima dell'ultimo anno: {older.get('agreed', 0)} giorni su {n_old} "
                "confermati da una seconda fonte (il resto da una fonte sola)"
            )
    return series, notes


def series_report(
    repo: Repository,
    instrument: str,
    prefs: list[str],
    subject: str | None,
    as_of: datetime,
    years: int = 5,
    in_eur: bool = False,
) -> dict[str, Any]:
    series, notes = load_series(repo, instrument, prefs, as_of, years)
    total = series.returns(ReturnKind.TOTAL)
    out: dict[str, Any] = {
        "titolo": instrument,
        "as_of": as_of.isoformat(),
        "fonte": series.source_id,
        "rettifica_fonte": series.adjustment.value,
        "valuta": series.currency,
        "dal": series.start.isoformat(),
        "al": series.end.isoformat(),
        "sedute": len(series.points),
        "rendimenti_utilizzabili": len(total),
        "rendimento_totale_cumulato": _cumulative(total),
        "rendimento_prezzo_cumulato": (
            None
            if series.adjustment is PriceAdjustment.SPLIT_DIVIDEND
            else _cumulative(series.returns(ReturnKind.PRICE))
        ),
        "dividendi": [
            {"data": p.trade_date.isoformat(), "per_azione": p.dividend}
            for p in series.points
            if p.dividend
        ],
        "split": [
            {"data": p.trade_date.isoformat(), "rapporto": p.split}
            for p in series.points
            if p.split
        ],
        "buchi": [g.model_dump(mode="json") for g in series.gaps],
        "giorni_segnalati": [
            {"data": p.trade_date.isoformat(), "motivo": p.flag} for p in series.points if p.flag
        ],
        "qualita": series.quality.model_dump(mode="json"),
        "avvisi": list(series.warnings) + notes,
    }
    if in_eur and series.currency != "EUR":
        fx = repo.subject_facts_as_of(f"FX:EUR/{series.currency}", ["ecb_reference_rate"], as_of)
        rates = [(f.period.end, float(f.value)) for f in fx]
        eur, warns = to_eur(series, rates)
        out["rendimento_totale_cumulato_eur"] = _cumulative(eur)
        out["avvisi"] += warns
    if subject:
        share_facts = repo.subject_facts_as_of(subject, ALL_SHARE_CONCEPTS, as_of)
        bars = repo.bars_as_of(instrument, series.end, series.end, as_of).get(series.source_id, [])
        mc = market_cap(share_facts, bars, repo.actions_as_of(instrument, as_of), as_of)
        out["capitalizzazione"] = mc.model_dump(mode="json")
        q = build_quarters(repo.subject_facts_as_of(subject, ALL_CONCEPTS, as_of), subject, as_of)
        out["ttm"] = (
            {
                "dal": q.ttm.start.isoformat(),
                "al": q.ttm.end.isoformat(),
                "periodi": q.ttm.granularity.value,
                "valuta": q.ttm.currency,
                "noto_dal": q.ttm.known_at.isoformat(),
                "voci": {k.value: str(v.value) for k, v in q.ttm.values.items()},
                "voci_mancanti": {k.value: v for k, v in q.ttm.missing.items()},
            }
            if q.ttm
            else {"motivo": q.ttm_reason}
        )
        out["trimestri_disponibili"] = len(q.periods)
    return out
