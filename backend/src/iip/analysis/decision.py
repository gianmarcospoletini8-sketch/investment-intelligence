"""Schede decisionali dal database (``iip decisione``, API ``/api/v1/decisions``; ADR 0025).

Per ogni titolo della watchlist, con i soli dati noti alla data:
1. valutazione DCF Bear/Base/Bull e multipli dei concorrenti (salvati in calc_run come
   quando li lanci a mano);
2. campi e punteggi dello screener (qualita', convenienza, momentum) e misure di rischio
   del titolo (volatilita', perdita massima, calo peggiore su 12 mesi, beta, leva);
3. il motore ``engines.decision`` produce la scheda.

Ogni scheda finisce in ``decision_snapshot`` solo se qualcosa e' cambiato rispetto
all'ultima (impronta dei dati): e' lo storico delle valutazioni. Un titolo che non si
riesce a valutare non ferma gli altri: la sua scheda dice perche'.
"""

from __future__ import annotations

import statistics
from collections.abc import Callable
from datetime import datetime
from typing import Any

from iip.analysis.comparables import Company, run_comparables
from iip.analysis.screener import default_universe, snapshot
from iip.analysis.series import load_series
from iip.analysis.valuation import ValuationReport, ValuationRequest, run_valuation
from iip.core.watchlist import WatchedInstrument, Watchlist
from iip.db.repository import Repository
from iip.db.schema import DecisionSnapshotRow
from iip.engines.decision.history import decompose, fingerprint
from iip.engines.decision.judge import (
    MODEL_VERSION,
    NOT_EVALUABLE,
    DecisionCard,
    DecisionInput,
    ValueRange,
    Zone,
    evaluate,
)
from iip.engines.decision.metrics import RiskMetrics, risk_metrics
from iip.engines.decision.plan import plan_from_card
from iip.engines.quant.factors import ScoreRow, cross_sectional_scores
from iip.engines.screener.evaluate import Snapshot, compute_scores
from iip.engines.series.returns import ReturnKind
from iip.engines.valuation.dcf import DcfAssumptions, DcfBase
from iip.engines.valuation.scenarios import ScenarioName

MODEL = "decisione"
HISTORY_YEARS = 10
DISCLAIMER = (
    "La scheda descrive la situazione di un titolo con ipotesi esplicite: non e' un ordine "
    "di acquisto o di vendita ne' consulenza finanziaria."
)
SCORE_WEIGHTS = {k: 1.0 for k in ("qualita", "convenienza", "momentum", "bassa_volatilita")}
RISK_COMPONENTS = ("volatilita_inversa", "drawdown", "beta_inverso", "leva_inversa")
ZONE_ORDER = {z: i for i, z in enumerate(Zone)}


def _value_range_dcf(rep: ValuationReport) -> ValueRange:
    v = rep.scenarios.per_share()
    return ValueRange(
        bear=v[ScenarioName.BEAR], base=v[ScenarioName.BASE], bull=v[ScenarioName.BULL]
    )


def _value_range_multiples(implied: dict[Any, Any]) -> ValueRange | None:
    lows, mids, highs = [], [], []
    for iv in implied.values():
        if iv.low is not None and iv.mid is not None and iv.high is not None and iv.mid > 0:
            lows.append(iv.low)
            mids.append(iv.mid)
            highs.append(iv.high)
    if not mids:
        return None
    return ValueRange(
        bear=statistics.median(lows), base=statistics.median(mids), bull=statistics.median(highs)
    )


class _Collected:
    def __init__(self, item: WatchedInstrument) -> None:
        self.item = item
        self.valuation: ValuationReport | None = None
        self.dcf_reason: str | None = None
        self.multiples: ValueRange | None = None
        self.multiples_reason: str | None = None
        self.multiples_price: float | None = None
        self.multiples_currency: str | None = None
        self.metrics = RiskMetrics(
            volatility_1y=None, max_drawdown=None, worst_12m=None, history_start=None
        )
        self.listing_price: float | None = None
        self.listing_currency: str = item.currency
        self.listing_date: str | None = None
        self.warnings: list[str] = []


def _collect(
    repo: Repository,
    wl: Watchlist,
    item: WatchedInstrument,
    as_of: datetime,
    erp: float,
    now: Callable[[], datetime],
    with_valuation: bool = True,
) -> _Collected:
    c = _Collected(item)
    prefs = tuple(item.sources)
    try:
        series, notes = load_series(repo, item.id, list(prefs), as_of, HISTORY_YEARS)
        c.metrics = risk_metrics(series.levels(ReturnKind.TOTAL))
        last = series.points[-1]
        c.listing_price, c.listing_currency = last.close, series.currency
        c.listing_date = last.trade_date.isoformat()
    except ValueError as exc:
        c.warnings.append(f"prezzi: {exc}")
    if not with_valuation:
        return c
    if not item.subject:
        c.dcf_reason = c.multiples_reason = "titolo senza 'subject' (CIK o LEI): niente bilanci"
        return c
    try:
        c.valuation = run_valuation(
            repo,
            ValuationRequest(
                subject=item.subject,
                instrument=item.id,
                benchmark=item.benchmark,
                as_of=as_of,
                equity_risk_premium=erp,
                price_sources=prefs,
            ),
            now,
        )
    except ValueError as exc:
        c.dcf_reason = f"DCF non calcolabile: {exc}"
    if not item.peers:
        c.multiples_reason = "nessun concorrente indicato nella watchlist"
    else:
        peers = []
        for p in item.peers:
            pi = wl.instrument(p)
            if pi is not None and pi.subject:
                peers.append(
                    Company(instrument=p, subject=pi.subject, price_sources=tuple(pi.sources))
                )
        try:
            comp = run_comparables(
                repo,
                Company(instrument=item.id, subject=item.subject, price_sources=prefs),
                peers,
                as_of,
                now,
            )
            c.multiples = _value_range_multiples(comp.implied)
            c.multiples_price = comp.target.price
            c.multiples_currency = comp.target.currency
            if c.multiples is None:
                c.multiples_reason = "nessun multiplo con valori impliciti positivi"
        except ValueError as exc:
            c.multiples_reason = f"multipli non calcolabili: {exc}"
    return c


def _risk_rows(cols: dict[str, _Collected], snaps: dict[str, Snapshot]) -> dict[str, float | None]:
    rows = []
    for iid, c in cols.items():
        beta = c.valuation.inputs.get("beta") if c.valuation else None
        lev = snaps[iid].components.get("leva_inversa")
        vol = c.metrics.volatility_1y
        rows.append(
            ScoreRow(
                id=iid,
                group=c.item.sector,
                raw={
                    "volatilita_inversa": -vol if vol is not None else None,
                    "drawdown": c.metrics.max_drawdown,
                    "beta_inverso": -beta.value if beta is not None else None,
                    "leva_inversa": lev,
                },
            )
        )
    out = cross_sectional_scores(rows, dict.fromkeys(RISK_COMPONENTS, 1.0)) if rows else []
    return {r.id: r.composite for r in out}


def _facts(c: _Collected, snap: Snapshot) -> dict[str, float | None]:
    f = snap.fields

    def v(name: str) -> float | None:
        x = f.get(name)
        return x.value if x is not None else None

    val = c.valuation
    return {
        "roic": v("roic"),
        "wacc": val.wacc.wacc if val else None,
        "margine_operativo": v("margine_operativo"),
        "crescita_ricavi": v("crescita_ricavi"),
        "debito_netto_ebitda": v("debito_netto_ebitda"),
        "pe": v("pe"),
        "rendimento_fcf": v("rendimento_fcf"),
        "crescita_implicita_nel_prezzo": (
            val.market_implied.revenue_growth if val and val.market_implied else None
        ),
        "beta": val.inputs["beta"].value if val and "beta" in val.inputs else None,
        "volatilita_1a": c.metrics.volatility_1y,
        "perdita_massima": c.metrics.max_drawdown,
        "calo_peggiore_12m": c.metrics.worst_12m,
        "momentum_12_1": v("momentum_12_1"),
        "prezzo_su_sma200": v("prezzo_su_sma200"),
    }


def _input(
    c: _Collected,
    snap: Snapshot,
    z: dict[str, float | None],
    z_risk: float | None,
    compared: str,
) -> DecisionInput | None:
    val = c.valuation
    if val is not None:
        currency, price = val.currency, val.inputs["prezzo"].value
        price_date = val.inputs["prezzo"].source
    elif c.multiples_price is not None and c.multiples_currency is not None:
        currency, price, price_date = c.multiples_currency, c.multiples_price, "multipli"
    elif c.listing_price is not None:
        currency, price, price_date = c.listing_currency, c.listing_price, c.listing_date or ""
    else:
        return None
    pq = snap.data_quality.get("prezzi")
    bq = snap.data_quality.get("bilancio")
    notes = tuple(pq.notes if pq else ()) + tuple(bq.notes if bq else ())
    if bq is None:
        notes += ("nessun bilancio annuale noto alla data",)
    return DecisionInput(
        id=c.item.id,
        sector=c.item.sector,
        currency=currency,
        price=price,
        price_date=c.listing_date or price_date,
        dcf=_value_range_dcf(val) if val else None,
        dcf_reason=c.dcf_reason,
        multiples=c.multiples,
        multiples_reason=c.multiples_reason,
        z_quality=z.get("qualita"),
        z_price=z.get("convenienza"),
        z_risk=z_risk,
        z_context=z.get("momentum"),
        compared_with=compared,
        roic=snap.fields["roic"].value if "roic" in snap.fields else None,
        wacc=val.wacc.wacc if val else None,
        price_quality=pq.quality if pq else 0.0,
        statement_quality=bq.quality if bq else 0.0,
        quality_notes=notes,
        facts=_facts(c, snap),
    )


def _empty_card(c: _Collected, reason: str) -> DecisionCard:
    x = DecisionInput(
        id=c.item.id,
        sector=c.item.sector,
        currency=c.listing_currency,
        price=c.listing_price or 0.0,
        price_date=c.listing_date or "",
        dcf_reason=reason,
        price_quality=0.0,
        statement_quality=0.0,
    )
    return evaluate(x)


def _card_json(card: DecisionCard, c: _Collected) -> dict[str, Any]:
    out = card.model_dump(mode="json")
    val_warnings = list(c.valuation.warnings) if c.valuation else []
    out["avvisi"] = list(dict.fromkeys(c.warnings + val_warnings))
    out["valuta_quotazione"] = c.listing_currency
    out["prezzo_quotazione"] = c.listing_price
    # prezzo di ingresso nella valuta di quotazione, se diversa da quella del bilancio
    if card.entry_price is not None and c.listing_price and card.price:
        out["ingresso_quotazione"] = card.entry_price * c.listing_price / card.price
    else:
        out["ingresso_quotazione"] = None
    out["valutazione_calc_run_id"] = c.valuation.calc_run_id if c.valuation else None
    return out


def _valuation_payload(c: _Collected) -> dict[str, Any] | None:
    if c.valuation is None:
        return None
    base = c.valuation.scenarios.results[ScenarioName.BASE]
    return {
        "calc_run_id": c.valuation.calc_run_id,
        "base": base.base.model_dump(mode="json"),
        "assumptions": base.assumptions.model_dump(mode="json"),
    }


def _sort_key(card: dict[str, Any]) -> tuple[int, int, str]:
    evaluable = card["judgment"] != NOT_EVALUABLE
    zone = ZONE_ORDER.get(Zone(card["zone"]), 9) if card.get("zone") else 9
    return (0 if evaluable else 1, zone, card["id"])


def run_decisions(
    repo: Repository,
    wl: Watchlist,
    as_of: datetime,
    now: Callable[[], datetime],
    equity_risk_premium: float = 0.05,
    ids: list[str] | None = None,
    save: bool = True,
) -> dict[str, Any]:
    """Schede di tutti i titoli (o di ``ids``). Il confronto per i punteggi e' sempre
    l'intera watchlist, anche quando si chiede un titolo solo."""
    started = now()
    universe = default_universe(wl)
    wanted = ids or universe
    unknown = [i for i in wanted if wl.instrument(i) is None]
    if unknown:
        raise ValueError(f"titoli non presenti nella watchlist: {unknown}")
    pool = list(dict.fromkeys(universe + wanted))
    cols: dict[str, _Collected] = {}
    snaps: dict[str, Snapshot] = {}
    for iid in pool:
        item = wl.instrument(iid)
        assert item is not None
        # la valutazione si ricalcola per i titoli richiesti; per gli altri del confronto
        # bastano prezzi e punteggi dello screener (che usano l'ultima valutazione salvata)
        cols[iid] = _collect(
            repo, wl, item, as_of, equity_risk_premium, now, with_valuation=iid in wanted
        )
        snaps[iid] = snapshot(repo, wl, item, as_of)
    scores, _, compared = compute_scores(list(snaps.values()), SCORE_WEIGHTS)
    risk_z = _risk_rows(cols, snaps)
    cards: list[dict[str, Any]] = []
    saved = 0
    for iid in wanted:
        c = cols[iid]
        x = _input(c, snaps[iid], scores.get(iid, {}), risk_z.get(iid), compared.get(iid, ""))
        card = evaluate(x) if x is not None else _empty_card(c, "nessun prezzo validato alla data")
        data = _card_json(card, c)
        cards.append(data)
    out: dict[str, Any] = {
        "as_of": as_of.isoformat(),
        "avvertenza": DISCLAIMER,
        "schede": sorted(cards, key=_sort_key),
        "versione_modello": MODEL_VERSION,
    }
    run_id = repo.save_calc_run(
        MODEL,
        MODEL_VERSION,
        {"as_of": as_of.isoformat(), "titoli": wanted, "erp": equity_risk_premium},
        {d["id"]: fingerprint(d) for d in cards},
        out,
        started,
        now(),
    )
    if save:
        for d in cards:
            c = cols[d["id"]]
            fp = fingerprint({k: v for k, v in d.items() if k != "valutazione_calc_run_id"})
            last = repo.last_decision(d["id"])
            if last is not None and last.fingerprint == fp:
                continue
            values = d.get("values") or {}
            repo.save_decision(
                DecisionSnapshotRow(
                    instrument=d["id"],
                    as_of=as_of,
                    created_at=now(),
                    calc_run_id=run_id,
                    model_version=MODEL_VERSION,
                    fingerprint=fp,
                    judgment=d["judgment"],
                    zone=d.get("zone"),
                    confidence=d["confidence"],
                    currency=d["currency"],
                    price=d["price"],
                    base_value=values.get("base"),
                    entry_price=d.get("entry_price"),
                    card=d,
                    valuation=_valuation_payload(c),
                )
            )
            saved += 1
    out["calc_run_id"] = run_id
    out["schede_salvate"] = saved
    return out


def _snapshot_json(r: DecisionSnapshotRow) -> dict[str, Any]:
    card = dict(r.card)
    card["snapshot_id"] = r.id
    card["as_of"] = r.as_of.isoformat()
    card["piano"] = plan_from_card(card).model_dump(mode="json")
    return card


def latest_cards(repo: Repository, as_of: datetime | None = None) -> dict[str, Any]:
    """Ultima scheda salvata di ogni titolo (lettura veloce, senza ricalcolo)."""
    rows = repo.latest_decisions(as_of)
    cards = [_snapshot_json(r) for r in rows]
    return {
        "as_of": as_of.isoformat() if as_of else None,
        "avvertenza": DISCLAIMER,
        "schede": sorted(cards, key=_sort_key),
        "ultimo_calcolo": max((r.as_of for r in rows), default=None),
    }


def value_change(prev: DecisionSnapshotRow, cur: DecisionSnapshotRow) -> dict[str, Any] | None:
    """Cambio del valore Base tra due schede (almeno 0,5%), con la scomposizione del DCF."""
    if prev.valuation is None or cur.valuation is None:
        return None
    if prev.base_value is None or cur.base_value is None:
        return None
    if abs(float(cur.base_value) / float(prev.base_value) - 1) < 0.005:
        return None
    item: dict[str, Any] = {
        "dal": prev.as_of.isoformat(),
        "al": cur.as_of.isoformat(),
        "valore_prima": float(prev.base_value),
        "valore_dopo": float(cur.base_value),
        "prezzo_prima": float(prev.price),
        "prezzo_dopo": float(cur.price),
    }
    if (prev.card or {}).get("method") != "dcf" or (cur.card or {}).get("method") != "dcf":
        item["motivo"] = "valore dai multipli: scomposizione disponibile solo per il DCF"
        return item
    try:
        d = decompose(
            DcfBase.model_validate(prev.valuation["base"]),
            DcfAssumptions.model_validate(prev.valuation["assumptions"]),
            DcfBase.model_validate(cur.valuation["base"]),
            DcfAssumptions.model_validate(cur.valuation["assumptions"]),
        )
        item["contributi"] = [x.model_dump() for x in d.contributions]
    except ValueError as exc:
        item["motivo"] = f"scomposizione non possibile: {exc}"
    return item


def card_history(repo: Repository, instrument: str, max_changes: int = 20) -> dict[str, Any]:
    """Storico delle schede di un titolo e scomposizione dei cambi del valore Base."""
    rows = repo.decision_history(instrument)
    points = []
    for r in rows:
        values = (r.card or {}).get("values") or {}
        points.append(
            {
                "as_of": r.as_of.isoformat(),
                "prezzo": float(r.price),
                "valuta": r.currency,
                "bear": values.get("bear"),
                "base": values.get("base"),
                "bull": values.get("bull"),
                "ingresso": float(r.entry_price) if r.entry_price is not None else None,
                "metodo": (r.card or {}).get("method"),
                "giudizio": r.judgment,
                "zona": r.zone,
                "confidenza": r.confidence,
            }
        )
    changes: list[dict[str, Any]] = []
    for prev, cur in zip(rows, rows[1:], strict=False):
        item = value_change(prev, cur)
        if item is not None:
            changes.append(item)
    return {
        "titolo": instrument,
        "punti": points,
        "cambiamenti_valore": changes[-max_changes:],
        "avvertenza": DISCLAIMER,
    }


def _fmt(v: float | None, pct: bool = False) -> str:
    if v is None:
        return "-"
    return (
        f"{v * 100:+.0f}%"
        if pct
        else f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    )


def format_table(out: dict[str, Any]) -> str:
    """Riepilogo leggibile a riga di comando, una riga per titolo."""
    head = (
        f"{'Titolo':8} {'Giudizio':32} {'Zona':17} {'Prezzo':>10} {'Ingresso':>10} "
        f"{'Base':>10} {'Distanza':>9} {'Q':>4} {'P':>4} {'R':>4} Confidenza"
    )
    lines = [f"Schede decisionali al {out['as_of'][:10]}", head, "-" * len(head)]
    for c in out["schede"]:
        values = c.get("values") or {}
        q, p, r = (
            f"{c[k]['score']:.0f}" if c[k]["score"] is not None else "-"
            for k in ("quality", "price_pillar", "risk")
        )
        lines.append(
            f"{c['id']:8} {c['judgment'][:32]:32} {(c.get('zone_label') or '-'):17} "
            f"{_fmt(c.get('price')):>10} {_fmt(c.get('entry_price')):>10} "
            f"{_fmt(values.get('base')):>10} {_fmt(c.get('distance_to_entry'), True):>9} "
            f"{q:>4} {p:>4} {r:>4} {c['confidence_level']} "
            f"({c['confidence']:.2f}) {c['currency']}"
        )
        for why in c.get("reasons") or []:
            lines.append(f"{'':8} motivo: {why}")
    lines += [
        "",
        "Q, P, R = qualita', prezzo, rischio (0-100, 50 = media del settore; R alto = rischio "
        "basso). Distanza = prezzo rispetto al prezzo di ingresso.",
        out["avvertenza"],
    ]
    if "schede_salvate" in out:
        lines.append(f"Schede nuove nello storico: {out['schede_salvate']}")
    return "\n".join(lines)
