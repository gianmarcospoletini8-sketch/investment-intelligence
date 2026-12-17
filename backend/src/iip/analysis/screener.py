"""Screener dal database (``iip screener screen.json``, API ``/api/v1/screener``; ADR 0017).

Per ogni titolo dell'universo raccoglie, con i soli dati noti alla data, i campi che lo
screen puo' filtrare e le componenti dei punteggi; il motore (``engines.screener``) applica
le regole. Eseguito con una data passata e' lo stesso screen che si sarebbe ottenuto
allora (stessa vista as-of di serie, bilanci e valutazioni).
"""

from __future__ import annotations

import statistics
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

from iip.analysis.series import load_series
from iip.analysis.technical import technical_report
from iip.core.periods import NEW_YORK, next_day_start
from iip.core.watchlist import WatchedInstrument, Watchlist
from iip.db.repository import Repository
from iip.engines.fundamentals.concepts import ALL_CONCEPTS, Item
from iip.engines.fundamentals.quarterly import build_quarters
from iip.engines.fundamentals.ratios import compute_ratios
from iip.engines.fundamentals.statements import FinancialHistory, build_history
from iip.engines.screener.evaluate import FieldValue, Snapshot, evaluate
from iip.engines.screener.spec import FIELDS, ScreenSpec
from iip.engines.series.market_cap import ALL_SHARE_CONCEPTS, market_cap
from iip.engines.series.returns import ReturnKind, ReturnSeries

MODEL = "screener"
MODEL_VERSION = "1.0"
STALE_STATEMENT_DAYS = 456  # 15 mesi
STALE_VALUATION_DAYS = 180
HISTORY_YEARS = 5
FX_MAX_LAG_DAYS = 7
ADV_DAYS = 20
STALE_FACTOR = 0.8
DISCLAIMER = "Elenco di titoli da approfondire, non una raccomandazione di acquisto."

# campo dello screen -> (nome del rapporto, motivo se il dato e' assente)
RATIO_FIELDS = {
    "roic": "roic",
    "roe": "roe",
    "margine_operativo": "operating_margin",
    "margine_netto": "net_margin",
    "crescita_ricavi": "revenue_growth",
    "debito_netto_ebitda": "net_debt_to_ebitda",
    "debito_su_patrimonio": "debt_to_equity",
    "copertura_interessi": "interest_coverage",
    "current_ratio": "current_ratio",
}
# campo -> (indicatore, linea)
TECH_FIELDS = {
    "rsi_14": ("rsi_14", "rsi"),
    "adx_14": ("adx_14", "adx"),
    "distanza_massimo_52s": ("estremi_52s", "da_massimo"),
    "volatilita_60": ("volatilita_60", "volatilita"),
    "forza_relativa_52s": ("forza_relativa_52s", "forza_relativa"),
}


def default_universe(wl: Watchlist) -> list[str]:
    benchmarks = {i.benchmark for i in wl.instruments if i.benchmark}
    return [i.id for i in wl.instruments if i.id not in benchmarks and not i.riferimento]


def _missing(reason: str) -> FieldValue:
    return FieldValue(value=None, reason=reason)


def eur_per_unit(repo: Repository, currency: str, as_of: datetime) -> float | None:
    if currency == "EUR":
        return 1.0
    facts = repo.subject_facts_as_of(f"FX:EUR/{currency}", ["ecb_reference_rate"], as_of)
    usable = [f for f in facts if (as_of.date() - f.period.end).days <= FX_MAX_LAG_DAYS]
    if not usable:
        return None
    last = max(usable, key=lambda f: f.period.end)
    return 1 / float(last.value)


def _technical(
    repo: Repository, wl: Watchlist, iid: str, as_of: datetime, price_q: FieldValue
) -> dict[str, FieldValue]:
    out: dict[str, FieldValue] = {}
    try:
        rep = technical_report(repo, wl, iid, as_of, years=2)
    except ValueError as exc:
        return {
            k: _missing(str(exc)) for k in [*TECH_FIELDS, "prezzo_su_sma200", "sma50_su_sma200"]
        }
    inds = {i["name"]: i for i in rep["indicators"]}

    def latest(name: str, line: str) -> tuple[float | None, str | None]:
        ind = inds.get(name)
        if ind is None:
            return None, "indicatore non calcolato"
        v = ind["latest"].get(line)
        if v is None:
            return None, ind.get("reason") or "storia insufficiente"
        if not ind["latest_stable"]:
            return None, f"in assestamento fino al {ind['stable_from']}"
        return float(v), None

    def fv(v: float | None, why: str | None) -> FieldValue:
        if v is None:
            return _missing(why or "non disponibile")
        return FieldValue(value=v, quality=price_q.quality, notes=price_q.notes)

    for field, (name, line) in TECH_FIELDS.items():
        out[field] = fv(*latest(name, line))
    s200, w200 = latest("sma_200", "sma")
    s50, w50 = latest("sma_50", "sma")
    close = rep["close"][-1] if rep.get("close") else None
    out["prezzo_su_sma200"] = (
        fv(close / s200 - 1, None) if close and s200 else fv(None, w200 or "prezzo mancante")
    )
    out["sma50_su_sma200"] = fv(s50 / s200 - 1, None) if s50 and s200 else fv(None, w50 or w200)
    return out


def _momentum(series: ReturnSeries, q: FieldValue) -> FieldValue:
    lv = series.levels(ReturnKind.TOTAL)
    if len(lv) < 253:
        return _missing("meno di 12 mesi di prezzi")
    return FieldValue(value=lv[-22][1] / lv[-253][1] - 1, quality=q.quality, notes=q.notes)


def _ratio_map(hist: FinancialHistory) -> dict[str, Any]:
    if not hist.years:
        return {}
    last = hist.years[-1].fiscal_year_end
    return {r.name: r for r in compute_ratios(hist) if r.fiscal_year_end == last}


def _margin_stability(hist: FinancialHistory) -> float | None:
    margins = []
    for y in hist.years[-HISTORY_YEARS:]:
        rev, op = y.get(Item.REVENUE), y.get(Item.OPERATING_INCOME)
        if rev and op is not None and rev > 0:
            margins.append(float(op / rev))
    return -statistics.stdev(margins) if len(margins) >= 3 else None


def _latest_dcf(repo: Repository, iid: str, as_of: datetime) -> tuple[Any, datetime] | None:
    best = None
    for r in repo.calc_runs(limit=500, model_name="dcf_fcff", instrument=iid):
        run_as_of = datetime.fromisoformat((r.params or {}).get("as_of", ""))
        if run_as_of <= as_of and (best is None or run_as_of > best[1]):
            best = (r, run_as_of)
    return best


def snapshot(repo: Repository, wl: Watchlist, item: WatchedInstrument, as_of: datetime) -> Snapshot:
    fields: dict[str, FieldValue] = {}
    comps: dict[str, float | None] = {}
    dq: dict[str, FieldValue] = {}
    warnings: list[str] = []
    try:
        series, notes = load_series(repo, item.id, list(item.sources), as_of, HISTORY_YEARS)
    except ValueError as exc:
        reason = f"prezzi: {exc}"
        return Snapshot(
            id=item.id,
            sector=item.sector,
            fields={k: _missing(reason) for k in FIELDS if not k.startswith("punteggio")},
            data_quality={"prezzi": FieldValue(value=None, quality=0.0, notes=(reason,))},
            warnings=(reason,),
        )
    pq = FieldValue(value=None, quality=series.quality.score, notes=series.quality.reasons)
    dq["prezzi"] = pq
    warnings += notes
    fields.update(_technical(repo, wl, item.id, as_of, pq))
    fields["momentum_12_1"] = _momentum(series, pq)
    comps["momentum_12_1"] = fields["momentum_12_1"].value
    vol = fields.get("volatilita_60")
    comps["volatilita_inversa"] = -vol.value if vol and vol.value is not None else None
    end = as_of.date()
    bars = repo.bars_as_of(item.id, end - timedelta(days=366 * HISTORY_YEARS + 7), end, as_of)
    src_bars = bars.get(series.source_id, [])
    k_eur = eur_per_unit(repo, series.currency, as_of)
    recent = [b for b in src_bars[-ADV_DAYS:] if b.volume]
    if k_eur is None:
        fields["volume_medio"] = _missing(f"cambio EUR/{series.currency} non disponibile")
    elif len(recent) < ADV_DAYS // 2:
        fields["volume_medio"] = _missing("volumi non forniti dalla fonte")
    else:
        adv = sum(float(b.close) * float(b.volume or 0) for b in recent) / len(recent)
        fields["volume_medio"] = FieldValue(value=adv * k_eur, quality=pq.quality, notes=pq.notes)

    if not item.subject:
        reason = "titolo senza 'subject' (CIK o LEI) nella watchlist: niente bilanci"
        for k, f in FIELDS.items():
            if f.group.value in ("fondamentali", "prezzo") or k == "capitalizzazione":
                fields[k] = _missing(reason)
        return Snapshot(
            id=item.id, sector=item.sector, fields=fields, components=comps,
            data_quality=dq, warnings=tuple(warnings),
        )  # fmt: skip

    facts = repo.subject_facts_as_of(item.subject, ALL_CONCEPTS, as_of)
    hist = build_history(facts, item.subject, as_of)
    if not hist.years:
        reason = "nessun bilancio annuale noto alla data"
        dq["bilancio"] = FieldValue(value=None, quality=0.0, notes=(reason,))
        for field in RATIO_FIELDS:
            fields[field] = _missing(reason)
    else:
        fy = hist.years[-1].fiscal_year_end
        age = (end - fy).days
        stale = age > STALE_STATEMENT_DAYS
        bq = FieldValue(
            value=None,
            quality=STALE_FACTOR if stale else 1.0,
            notes=(f"ultimo bilancio chiuso il {fy}, oltre 15 mesi prima",) if stale else (),
        )
        dq["bilancio"] = bq
        ratios = _ratio_map(hist)
        for field, rname in RATIO_FIELDS.items():
            r = ratios.get(rname)
            if r is None or r.value is None:
                fields[field] = _missing(r.reason if r is not None else "rapporto non calcolato")
            else:
                fields[field] = FieldValue(value=float(r.value), quality=bq.quality, notes=bq.notes)
        comps["roic"] = fields["roic"].value
        comps["crescita_ricavi"] = fields["crescita_ricavi"].value
        nd = fields["debito_netto_ebitda"].value
        comps["leva_inversa"] = -nd if nd is not None else None
        comps["stabilita_margini"] = _margin_stability(hist)

    shares = repo.subject_facts_as_of(item.subject, ALL_SHARE_CONCEPTS, as_of)
    actions = repo.actions_as_of(item.id, as_of)
    mc = market_cap(shares, src_bars, actions, as_of)
    if mc.value is None or mc.currency is None:
        fields["capitalizzazione"] = _missing(mc.reason or "capitalizzazione non calcolabile")
    else:
        k_mc = eur_per_unit(repo, mc.currency, as_of)
        fields["capitalizzazione"] = (
            FieldValue(value=mc.value * k_mc, quality=pq.quality, notes=pq.notes)
            if k_mc
            else _missing(f"cambio EUR/{mc.currency} non disponibile")
        )
    vq = min(pq.quality, dq.get("bilancio", pq).quality)
    vnotes = tuple(pq.notes) + tuple(dq.get("bilancio", pq).notes)
    q = build_quarters(facts, item.subject, as_of)
    ni = q.ttm.values.get(Item.NET_INCOME) if q.ttm else None
    same_ccy = mc.value is not None and q.ttm is not None and q.ttm.currency == mc.currency
    if mc.value is None:
        why = mc.reason or "capitalizzazione non calcolabile"
        for name in ("pe", "rendimento_utili"):
            fields[name] = _missing(why)
    elif ni is None or not same_ccy:
        why = (
            "utile degli ultimi 12 mesi non disponibile"
            if ni is None
            else "bilancio e prezzo in valute diverse"
        )
        for name in ("pe", "rendimento_utili"):
            fields[name] = _missing(why)
    else:
        ey = float(ni.value) / mc.value
        fields["rendimento_utili"] = FieldValue(value=ey, quality=vq, notes=vnotes)
        fields["pe"] = (
            FieldValue(value=1 / ey, quality=vq, notes=vnotes)
            if ey > 0
            else _missing("utile negativo: P/E non significativo")
        )
    comps["rendimento_utili"] = fields["rendimento_utili"].value
    fcf = hist.years[-1].get(Item.FREE_CASH_FLOW) if hist.years else None
    if mc.value is None or fcf is None or hist.currency != mc.currency:
        why = "flusso di cassa libero o capitalizzazione non disponibili"
        fields["rendimento_fcf"] = fields["p_fcf"] = _missing(why)
    else:
        fy_ = float(fcf) / mc.value
        fields["rendimento_fcf"] = FieldValue(value=fy_, quality=vq, notes=vnotes)
        fields["p_fcf"] = (
            FieldValue(value=1 / fy_, quality=vq, notes=vnotes)
            if fy_ > 0
            else _missing("flusso di cassa libero negativo")
        )
    comps["rendimento_fcf"] = fields["rendimento_fcf"].value
    net = hist.years[-1].get(Item.FCF_AFTER_SBC) if hist.years else None
    if mc.value is None or net is None or hist.currency != mc.currency:
        fields["rendimento_fcf_netto_sbc"] = _missing(
            "stock option non riportate nel deposito o capitalizzazione non disponibile"
        )
    else:
        fields["rendimento_fcf_netto_sbc"] = FieldValue(
            value=float(net) / mc.value, quality=vq, notes=vnotes
        )
    fields["sconto_dcf"] = _dcf_discount(repo, item.id, series, as_of)
    comps["sconto_dcf"] = fields["sconto_dcf"].value
    fields["rendimento_utili_vs_storia"] = _ey_vs_history(
        hist, shares, src_bars, actions, fields["rendimento_utili"]
    )
    comps["utili_vs_storia"] = fields["rendimento_utili_vs_storia"].value
    warnings += list(mc.warnings)
    return Snapshot(
        id=item.id,
        sector=item.sector,
        fields=fields,
        components=comps,
        data_quality=dq,
        warnings=tuple(warnings),
    )


def _dcf_discount(repo: Repository, iid: str, series: ReturnSeries, as_of: datetime) -> FieldValue:
    found = _latest_dcf(repo, iid, as_of)
    if found is None:
        return _missing("nessuna valutazione DCF salvata a questa data (iip valuta)")
    run, run_as_of = found
    out = run.output or {}
    if out.get("currency") != series.currency:
        return _missing("valutazione DCF in una valuta diversa dal prezzo")
    try:
        value = float(out["scenarios"]["results"]["base"]["value_per_share"])
    except (KeyError, TypeError, ValueError):
        return _missing("valutazione DCF senza scenario base")
    price = series.points[-1].close
    age = (as_of - run_as_of).days
    stale = age > STALE_VALUATION_DAYS
    notes = (f"valutazione DCF del {run_as_of.date()} ({age} giorni prima)",) if stale else ()
    return FieldValue(value=value / price - 1, quality=STALE_FACTOR if stale else 1.0, notes=notes)


def _ey_vs_history(
    hist: FinancialHistory,
    shares: list[Any],
    bars: list[Any],
    actions: list[Any],
    current: FieldValue,
) -> FieldValue:
    if current.value is None:
        return _missing(current.reason or "rendimento degli utili attuale non disponibile")
    past: list[float] = []
    for y in hist.years[-HISTORY_YEARS - 1 : -1] if len(hist.years) > 1 else []:
        ni = y.get(Item.NET_INCOME)
        if ni is None:
            continue
        at = next_day_start(y.fiscal_year_end, NEW_YORK)
        mc = market_cap(shares, [b for b in bars if b.trade_date <= y.fiscal_year_end], actions, at)
        if mc.value and mc.currency == y.currency:
            past.append(float(ni) / mc.value)
    if len(past) < 3:
        return _missing("meno di 3 esercizi passati con prezzo e azioni note")
    med = statistics.median(past)
    if med <= 0:
        return _missing("rendimento degli utili storico mediano non positivo")
    return FieldValue(value=current.value / med - 1, quality=current.quality, notes=current.notes)


def run_screener(
    repo: Repository,
    wl: Watchlist,
    spec: ScreenSpec,
    as_of: datetime,
    now: Callable[[], datetime],
) -> dict[str, Any]:
    started = now()
    ids = spec.universo or default_universe(wl)
    unknown = [i for i in ids if wl.instrument(i) is None]
    if unknown:
        raise ValueError(f"titoli non presenti nella watchlist: {unknown}")
    snaps = [snapshot(repo, wl, wl.instrument(i), as_of) for i in ids]  # type: ignore[arg-type]
    result = evaluate(spec, snaps)
    out = result.model_dump(mode="json")
    out["as_of"] = as_of.isoformat()
    out["universo"] = ids
    out["avvertenza"] = DISCLAIMER
    out["avvisi"] = []
    if not spec.universo:
        out["avvisi"].append(
            "universo = watchlist: i punteggi sono relativi a questi titoli; con pochi titoli "
            "per settore il confronto e' sull'intero universo"
        )
    out["dettaglio"] = {
        s.id: {
            k: {"valore": v.value, "motivo": v.reason, "qualita": v.quality}
            for k, v in s.fields.items()
        }
        for s in snaps
    }
    run_id = repo.save_calc_run(
        MODEL,
        MODEL_VERSION,
        {"nome": spec.nome, "specifica": spec.model_dump(mode="json"), "as_of": as_of.isoformat()},
        {s.id: sorted(k for k, v in s.fields.items() if v.value is not None) for s in snaps},
        out,
        started,
        now(),
    )
    out["calc_run_id"] = run_id
    return out


def fields_catalog() -> list[dict[str, str]]:
    return [
        {
            "campo": f.name,
            "tipo": f.kind.value,
            "gruppo": f.group.value,
            "descrizione": f.description,
        }
        for f in FIELDS.values()
    ]
