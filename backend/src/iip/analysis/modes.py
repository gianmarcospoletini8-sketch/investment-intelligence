"""Modalita' guidate: profilo salvato, strategia promossa, piano del mese (ADR 0055).

Legge i testi e i prodotti da ``config/modalita.json``, il profilo dell'utente da
``config/profilo_investitore.json`` (scritto dalla pagina, fuori da git), le ultime tarature
salvate e le schede decisionali; i calcoli sono nei motori ``iip.engines.modes``.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import date, datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from iip.analysis import goals as goals_analysis
from iip.analysis.ucits import load_pairs
from iip.core.watchlist import Watchlist
from iip.db.repository import Repository
from iip.engines.decision.strategies import STRATEGY_LABELS
from iip.engines.goals.montecarlo import GoalSpec
from iip.engines.modes.monthly import MAX_ORDER_COST, Holding, Target, monthly_plan
from iip.engines.modes.profile import (
    TIME_LABELS,
    Mode,
    Profile,
    sleeves,
    suggest,
)
from iip.engines.modes.promotion import CANDIDATES, STALE_DAYS, Promotion, evaluate, summarize

CONFIG_FILE = "modalita.json"
PROFILE_FILE = "profilo_investitore.json"
CALIBRATION_MODEL = "taratura"
RUNS_TO_READ = 30
MAX_STOCK_SHARE = 0.10  # un solo titolo delle occasioni non supera il 10% del totale
MIN_POSITION_EUR = 250.0  # sotto questa cifra per titolo il satellite non si costruisce
STRATEGY_NAMES = {
    "momentum": "Momentum: 20 titoli piu' forti",
    "qualita_momentum": "Qualita' + momentum",
    "rotazione_etf": "Rotazione fra gli ETF",
    "multifattore": "Multifattore: qualita' + valore + momentum",
    "maestri": "Copia i maestri: idee migliori dei grandi gestori (13F)",
} | {k: STRATEGY_LABELS[k] for k in CANDIDATES if k in STRATEGY_LABELS}
DISCLAIMER = (
    "Le modalita' applicano regole fissate in anticipo e provate sul passato: non promettono "
    "rendimenti, non conoscono la tua situazione completa e non sono consulenza finanziaria. "
    "Prima di comprare ricontrolla prodotto, costi e documento KID."
)


class Saved(BaseModel):
    """Il file del profilo: risposte, modalita' scelta e quanto possiedi oggi."""

    model_config = ConfigDict(frozen=True)

    profilo: Profile
    modalita: Mode
    posizioni: dict[str, Holding] = Field(default_factory=dict)
    commissione_eur: float = Field(default=0.0, ge=0)
    aggiornato: str | None = None


def load_config(config_dir: Path) -> dict[str, Any]:
    path = config_dir / CONFIG_FILE
    if not path.exists():
        raise LookupError(f"manca {CONFIG_FILE} nella cartella config")
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data


def load_saved(config_dir: Path) -> Saved | None:
    path = config_dir / PROFILE_FILE
    if not path.exists():
        return None
    return Saved.model_validate(json.loads(path.read_text(encoding="utf-8")))


def save_saved(config_dir: Path, saved: Saved, now: Callable[[], datetime]) -> Saved:
    out = saved.model_copy(update={"aggiornato": now().isoformat()})
    path = config_dir / PROFILE_FILE
    tmp = path.with_suffix(".tmp")
    data = {
        "_nota": "Profilo delle modalita' guidate, scritto dalla pagina Inizia qui (ADR 0055).",
        **out.model_dump(mode="json"),
    }
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(path)
    return out


def promotion(repo: Repository) -> Promotion:
    runs = [
        summarize(r.id, r.output or {}, r.params or {})
        for r in repo.calc_runs(limit=RUNS_TO_READ, model_name=CALIBRATION_MODEL)
    ]
    return evaluate(runs)


def overview(repo: Repository, config_dir: Path) -> dict[str, Any]:
    cfg = load_config(config_dir)
    saved = load_saved(config_dir)
    promo = promotion(repo)
    return {
        "modalita": cfg["modalita"],
        "prodotti": cfg["prodotti"],
        "verificato": cfg.get("verificato"),
        "tempi": {k.value: v for k, v in TIME_LABELS.items()},
        "promozione": promo.model_dump(mode="json"),
        "nomi_strategie": STRATEGY_NAMES,
        "salvato": saved.model_dump(mode="json") if saved else None,
        "avvertenza": DISCLAIMER,
    }


def _data_weights(
    cfg: dict[str, Any], mode: Mode, profile: Profile
) -> tuple[dict[str, float], list[str]]:
    """Pesi sugli strumenti con storia per la simulazione dell'obiettivo. Satellite e
    occasioni si approssimano con l'ETF mondiale (ipotesi prudente: non si conta un
    vantaggio che il futuro potrebbe non dare)."""
    prods = cfg["prodotti"]
    out: dict[str, float] = {}
    notes: list[str] = []
    for sleeve, q in sleeves(mode, profile).items():
        src = prods.get(sleeve) or prods["mondo"]
        if sleeve not in prods:
            notes.append(f"la quota '{sleeve}' e' simulata come l'ETF mondiale")
        elif src.get("nota_dati"):
            notes.append(f"{src['id']}: {src['nota_dati']}")
        out[src["dati"]] = out.get(src["dati"], 0.0) + q
    return out, notes


def suggestion(
    repo: Repository,
    wl: Watchlist,
    config_dir: Path,
    profile: Profile,
    as_of: datetime,
) -> dict[str, Any]:
    cfg = load_config(config_dir)
    promo = promotion(repo)
    sug = suggest(profile, promo.scelta == "multifattore")
    out: dict[str, Any] = {
        **sug.model_dump(mode="json"),
        "quote": sleeves(sug.consigliata, profile),
        "obiettivo": None,
        "obiettivo_motivo": None,
    }
    if profile.obiettivo_eur is None:
        out["obiettivo_motivo"] = "indica una cifra obiettivo per calcolare la probabilita'"
        return out
    weights, notes = _data_weights(cfg, sug.consigliata, profile)
    spec = GoalSpec(
        initial_eur=profile.iniziale_eur,
        monthly_eur=profile.mensile_eur,
        years=profile.anni,
        target_eur=profile.obiettivo_eur,
        simulations=5_000,
    )
    try:
        res = goals_analysis.goal(repo, wl, weights, spec, as_of)
        res["note_modalita"] = notes
        out["obiettivo"] = res
    except (LookupError, ValueError) as exc:
        out["obiettivo_motivo"] = str(exc)
    return out


def _product_target(cfg: dict[str, Any], sleeve: str, quota: float) -> Target:
    p = cfg["prodotti"][sleeve]
    return Target(
        id=p["id"],
        nome=p["nome"],
        quota=quota,
        gruppo=sleeve,
        isin=p.get("isin"),
        codice=p.get("codice"),
    )


def _ucits_map(config_dir: Path) -> dict[str, dict[str, Any]]:
    return {c["usa"]: c for c in load_pairs(config_dir).get("coppie", [])}


def build_targets(
    cfg: dict[str, Any],
    saved: Saved,
    promo: Promotion,
    occasions: list[dict[str, Any]],
    ucits_pairs: dict[str, dict[str, Any]],
    total_eur: float,
    today: date,
) -> tuple[list[Target], list[str], dict[str, Any]]:
    """Dalle quote della modalita' agli strumenti da comprare davvero."""
    notes: list[str] = []
    info: dict[str, Any] = {"satellite": None, "occasioni": None}
    targets: list[Target] = []
    to_world = 0.0
    min_pos = max(MIN_POSITION_EUR, saved.commissione_eur / MAX_ORDER_COST)
    for sleeve, q in sleeves(saved.modalita, saved.profilo).items():
        if sleeve in cfg["prodotti"]:
            targets.append(_product_target(cfg, sleeve, q))
        elif sleeve == "satellite":
            weights = (promo.pesi or {}).get("pesi") if promo.scelta else None
            if not weights:
                to_world += q
                notes.append(
                    "Nessuna strategia ha superato tutte le prove: la quota del satellite resta "
                    "nell'ETF mondiale finche' una non viene promossa (vedi le prove)."
                )
                continue
            when = (promo.pesi or {}).get("data")
            info["satellite"] = {
                "strategia": promo.scelta,
                "data_pesi": when,
                "nome": STRATEGY_NAMES.get(promo.scelta or "", promo.scelta),
            }
            if when and (today - date.fromisoformat(when[:10])).days > STALE_DAYS:
                notes.append(
                    f"La lista del satellite e' del {when[:10]}: rifai la taratura per aggiornarla."
                )
            n = len(weights)
            if n and total_eur * q / n < min_pos:
                to_world += q
                notes.append(
                    f"Il satellite avrebbe {n} posizioni da circa {total_eur * q / n:,.0f} EUR: "
                    f"sotto {min_pos:,.0f} EUR per posizione le commissioni pesano troppo. "
                    f"Per ora resta nell'ETF mondiale; parte quando il totale arriva a circa "
                    f"{min_pos * n / q:,.0f} EUR."
                )
                continue
            for iid, w in sorted(weights.items()):
                pair = ucits_pairs.get(iid)
                if pair is not None:
                    targets.append(
                        Target(
                            id=pair["ucits"],
                            nome=pair["nome"],
                            quota=q * w,
                            gruppo="satellite",
                            isin=pair.get("isin"),
                            codice=pair.get("borsa_italiana") or pair.get("xetra"),
                            nota=f"equivalente europeo di {iid}",
                        )
                    )
                elif iid == "VWRL":  # gia' il nucleo
                    to_world += q * w
                else:
                    targets.append(Target(id=iid, nome=iid, quota=q * w, gruppo="satellite"))
        elif sleeve == "occasioni":
            buys = [
                r
                for r in occasions
                if r.get("evaluable") and (r.get("piano") or {}).get("action") == "compra"
            ]
            info["occasioni"] = [r["id"] for r in buys]
            if not buys:
                to_world += q
                notes.append(
                    "Nessun titolo e' oggi sotto il prezzo di ingresso: la quota delle occasioni "
                    "aspetta nell'ETF mondiale."
                )
                continue
            each = min(q / len(buys), MAX_STOCK_SHARE)
            if total_eur * each < min_pos:
                to_world += q
                notes.append(
                    f"Le occasioni ({', '.join(r['id'] for r in buys)}) avrebbero meno di "
                    f"{min_pos:,.0f} EUR ciascuna: per ora la quota resta nell'ETF mondiale."
                )
                continue
            for r in buys:
                targets.append(
                    Target(
                        id=r["id"],
                        nome=r["id"],
                        quota=each,
                        gruppo="occasioni",
                        nota="sotto il prezzo di ingresso nella scheda decisionale",
                    )
                )
            to_world += q - each * len(buys)
    if to_world > 1e-9:
        world = next((t for t in targets if t.gruppo == "mondo"), None)
        if world is None:
            targets.append(_product_target(cfg, "mondo", to_world))
        else:
            targets = [
                t.model_copy(update={"quota": t.quota + to_world}) if t is world else t
                for t in targets
            ]
    return targets, notes, info


def plan(
    repo: Repository,
    config_dir: Path,
    saved: Saved,
    occasions: list[dict[str, Any]],
    as_of: datetime,
) -> dict[str, Any]:
    cfg = load_config(config_dir)
    promo = promotion(repo)
    total = sum(h.valore_eur for h in saved.posizioni.values()) + saved.profilo.mensile_eur
    targets, notes, info = build_targets(
        cfg, saved, promo, occasions, _ucits_map(config_dir), total, as_of.date()
    )
    mp = monthly_plan(targets, saved.posizioni, saved.profilo.mensile_eur, saved.commissione_eur)
    return {
        "modalita": saved.modalita.value,
        "nome": cfg["modalita"][saved.modalita.value]["nome"],
        "mese": as_of.strftime("%Y-%m"),
        "piano": mp.model_dump(mode="json"),
        "note": notes,
        "dettagli": info,
        "promozione": promo.model_dump(mode="json"),
        "avvertenza": DISCLAIMER,
    }
