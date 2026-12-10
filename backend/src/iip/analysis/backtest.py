"""Backtest dal database (``iip backtest strategia.json``, API ``/api/v1/backtest``; ADR 0016).

Carica per ogni titolo dell'universo tutte le versioni dei prezzi validati della fonte
scelta, gli eventi societari e di quotazione, i cambi BCE e il tasso a breve in euro, con
la conoscenza disponibile a ``as_of``; il motore (``engines.backtest``) fa il resto.

Registro in ``calc_run`` (modello ``backtest``):
- ogni esecuzione salva parametri, universo, data di conoscenza, seme, configurazioni
  provate e risultato: lo Sharpe deflazionato conta anche le prove delle esecuzioni
  precedenti dello stesso studio (stesso ``nome``);
- l'apertura della cassaforte resta registrata: una seconda apertura per lo stesso studio
  e lo stesso periodo e' segnalata, perche' il risultato non e' piu' fuori campione.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from datetime import date, datetime, timedelta
from typing import Any

from iip.analysis.quant import daily_risk_free
from iip.analysis.series import choose_source
from iip.core.provenance import SourceTier
from iip.core.watchlist import WatchedInstrument, Watchlist
from iip.db.repository import Repository
from iip.engines.backtest.data import BacktestData, FxPoint, InstrumentInput
from iip.engines.backtest.strategies import STRATEGIES
from iip.engines.backtest.study import StudySpec, configs, run_study
from iip.engines.quant.stats import BOOTSTRAP_SEED

MODEL = "backtest"
MODEL_VERSION = "1.0"
AGREED_SHARE = 0.5
HISTORY_MARGIN_DAYS = 800  # storia prima di ``dal`` per i segnali (fino a 24 mesi)
DISCLAIMER = (
    "Risultato simulato su dati storici: non garantisce risultati futuri. Strumento di "
    "ricerca, non consulenza finanziaria."
)


def default_universe(wl: Watchlist, spec: StudySpec) -> list[str]:
    """Titoli della watchlist esclusi indici ed ETF usati come benchmark."""
    benchmarks = {i.benchmark for i in wl.instruments if i.benchmark} | {spec.benchmark}
    return [i.id for i in wl.instruments if i.id not in benchmarks and not i.riferimento]


def _listing_ids(item: WatchedInstrument | None) -> set[str]:
    if item is None:
        return set()
    # Gli eventi SEC (CIK) valgono per la quotazione USA: un titolo europeo che deposita
    # alla SEC (es. SAP, 20-F) si segue solo con l'ISIN.
    us_listing = item.subject and item.subject.startswith("CIK") and item.currency == "USD"
    ids = {item.subject} if us_listing and item.subject else set()
    if item.isin:
        ids.add(f"ISIN:{item.isin}")
    return ids


def load_data(
    repo: Repository, wl: Watchlist, ids: list[str], start: date, as_of: datetime
) -> tuple[BacktestData, dict[str, Any]]:
    """Dati del backtest e le informazioni sulle fonti per il rapporto di copertura."""
    begin = start - timedelta(days=HISTORY_MARGIN_DAYS)
    end = as_of.date()
    events = repo.listing_events_known_at(as_of)
    instruments: dict[str, InstrumentInput] = {}
    sources: dict[str, Any] = {}
    for iid in ids:
        item = wl.instrument(iid)
        latest = repo.bars_as_of(iid, begin, end, as_of)
        source, notes = choose_source(latest, list(item.sources) if item else [])
        if source is None:
            raise ValueError(f"{iid}: nessun prezzo validato utilizzabile ({'; '.join(notes)})")
        recon = repo.bar_reconciliation(iid, source, begin, end, as_of)
        days = sum(recon.values()) or 1
        single = 1 - recon.get("agreed", 0) / days
        bars = repo.bar_versions(iid, source, begin, end, as_of)
        lids = _listing_ids(item)
        instruments[iid] = InstrumentInput(
            instrument=iid,
            currency=bars[-1].currency,
            bars=tuple(bars),
            actions=tuple(repo.actions_as_of(iid, as_of)),
            listing=tuple(e for e in events if e.instrument in lids),
            isin_country=item.isin[:2] if item and item.isin else None,
            source_tier=repo.source_tier(source) or SourceTier.UNOFFICIAL,
            agreeing_sources=2 if single <= 1 - AGREED_SHARE else 1,
        )
        sources[iid] = {
            "fonte": source,
            "rettifica": bars[-1].adjustment.value,
            "quota_giorni_fonte_singola": round(single, 4),
            "note": notes,
        }
    fx: dict[str, tuple[FxPoint, ...]] = {}
    for ccy in sorted({i.currency for i in instruments.values()} - {"EUR"}):
        facts = repo.subject_facts_as_of(f"FX:EUR/{ccy}", ["ecb_reference_rate"], as_of)
        fx[ccy] = tuple(FxPoint(f.period.end, float(f.value), f.provenance.known_at) for f in facts)
    data = BacktestData(instruments=instruments, fx=fx, data_as_of=as_of)
    return data, sources


def run_backtest(
    repo: Repository,
    wl: Watchlist,
    spec: StudySpec,
    as_of: datetime,
    now: Callable[[], datetime],
    open_vault: bool = False,
) -> dict[str, Any]:
    started = now()
    universe = spec.universo or default_universe(wl, spec)
    if not universe:
        raise ValueError("universo vuoto: indicare 'universo' o aggiungere titoli alla watchlist")
    ids = sorted(set(universe) | ({spec.benchmark} if spec.benchmark else set()))
    data, sources = load_data(repo, wl, ids, spec.dal, as_of)
    end = spec.al or as_of.date()
    calendar = data.calendar(spec.dal, end)
    warnings: list[str] = []
    if calendar:
        rf, label, rf_warn = daily_risk_free(repo, "EUR", calendar, as_of)
        if rf is not None:
            data = replace(data, cash_rate=tuple(zip(calendar, rf, strict=True)))
        else:
            warnings += [f"liquidita' senza interessi: {w}" for w in rf_warn]

    past = [
        r
        for r in repo.calc_runs(limit=10_000, model_name=MODEL)
        if (r.params or {}).get("nome") == spec.nome
    ]
    previous_trials = sum(int((r.params or {}).get("configurazioni", 0)) for r in past)
    result = run_study(data, spec, universe, open_vault, previous_trials)
    vault_key = [result.vault_start.isoformat() if result.vault_start else None]
    earlier_openings = [
        r
        for r in past
        if (r.output or {}).get("cassaforte", {}).get("aperta")
        and (r.output or {}).get("cassaforte", {}).get("dal") == vault_key[0]
    ]
    vault_status: dict[str, Any] = {
        "dal": vault_key[0],
        "al": result.vault_end.isoformat() if result.vault_end else None,
        "aperta": open_vault,
        "aperture_precedenti": [
            {"calc_run": r.id, "il": r.started_at.isoformat()} for r in earlier_openings
        ],
    }
    if open_vault and earlier_openings:
        warnings.append(
            f"cassaforte gia' aperta in precedenza per questo studio ({len(earlier_openings)}): "
            "il risultato non e' piu' fuori campione (ogni modifica dopo un'apertura la consuma)"
        )
    if not open_vault:
        warnings.append(
            "cassaforte chiusa: aprirla una sola volta, a strategia decisa (--apri-cassaforte)"
        )
    if not spec.universo:
        warnings.append(
            "universo = watchlist di oggi: i titoli falliti o usciti che non sono nella "
            "watchlist mancano (survivorship bias), i risultati sono probabilmente ottimisti"
        )
    out = result.model_dump(mode="json")
    out["cassaforte"] = vault_status
    out["fonti"] = sources
    out["avvisi"] = warnings + out.pop("warnings")
    out["avvertenza"] = DISCLAIMER
    out["as_of"] = as_of.isoformat()
    out["universo"] = universe
    params = {
        "nome": spec.nome,
        "specifica": spec.model_dump(mode="json"),
        "universo": universe,
        "configurazioni": len(configs(spec)),
        "apri_cassaforte": open_vault,
        "as_of": as_of.isoformat(),
        "seme_bootstrap": BOOTSTRAP_SEED,
    }
    inputs = {
        k: {
            "barre": len(v.bars),
            "ultima": v.bars[-1].trade_date.isoformat(),
            "eventi": len(v.actions),
            "quotazione": len(v.listing),
        }
        for k, v in data.instruments.items()
    }
    run_id = repo.save_calc_run(MODEL, MODEL_VERSION, params, inputs, out, started, now())
    out["calc_run_id"] = run_id
    return out


def strategies_catalog() -> list[dict[str, Any]]:
    return [
        {
            "nome": s.name,
            "descrizione": s.description,
            "parametri": {
                k: {
                    "predefinito": p.default,
                    "minimo": p.low,
                    "massimo": p.high,
                    "intero": p.integer,
                    "descrizione": p.description,
                }
                for k, p in s.params.items()
            },
        }
        for s in STRATEGIES.values()
    ]


def compact(report: dict[str, Any]) -> dict[str, Any]:
    """Versione per la riga di comando: senza le serie giornaliere."""
    out = dict(report)
    for key in ("development", "walk_forward_oos", "vault"):
        if isinstance(out.get(key), dict):
            out[key] = {k: v for k, v in out[key].items() if k not in ("nav", "benchmark_nav")}
    return out
