"""Arena: le modalita' contro indici e gestori professionali, alle stesse regole (ADR 0090).

Concorrenti:
- indici: S&P 500 (SPY) e mondo (VWRL), il riferimento;
- modalita': Pilota automatico (ETF mondiale), Prudente 60/30/10 (mondo, titoli di Stato,
  oro, ribilanciata ogni mese) e Nucleo + satellite con la strategia promossa (ADR 0055);
- strategie della Taratura con l'universo storico (curve gia' al netto delle imposte);
- professionisti: i fondi e le societa' di ``config/arena.json``.
Tutto in euro al cambio BCE, rendimento totale, dati noti a ``as_of``.
"""

from __future__ import annotations

import json
from datetime import date, datetime
from pathlib import Path
from typing import Any

from iip.analysis import modes as modes_analysis
from iip.analysis.goals import eur_levels
from iip.core.watchlist import Watchlist
from iip.db.repository import Repository
from iip.engines.arena.compare import (
    CAPITAL,
    STAMP_DUTY,
    TAX_RATE,
    Contender,
    blend,
    compare,
    mix_net,
    month_end_levels,
)
from iip.engines.modes.profile import SATELLITE_SHARE
from iip.engines.modes.promotion import CANDIDATES, LONG_YEARS

FILE = "arena.json"
REFERENCE = "VWRL"
INDICES = {"VWRL": "Indice mondiale (FTSE All-World, VWRL)", "SPY": "S&P 500 (SPY)"}
PRUDENT = (("VWRL", 0.6), ("IEF", 0.3), ("GLD", 0.1))
NOTE = (
    "Stesso periodo e stesse regole per tutti: 10.000 EUR all'inizio, euro al cambio BCE, "
    "dividendi reinvestiti, bollo 0,2% l'anno e imposta del 26% sul guadagno come se si "
    "vendesse tutto alla fine. I fondi sono gia' al netto delle loro commissioni. I fondi "
    "americani non si comprano da un conto italiano: servono solo come paragone. Il passato "
    "non garantisce il futuro e questa non e' consulenza finanziaria."
)


def load_config(config_dir: Path) -> dict[str, Any]:
    path = config_dir / FILE
    if not path.exists():
        return {"professionisti": [], "spiva": None}
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data


def _levels(repo: Repository, wl: Watchlist, iid: str, as_of: datetime) -> list[tuple[date, float]]:
    lv, _ = eur_levels(repo, wl, iid, as_of)
    return month_end_levels(lv)


def _strategy_curves(repo: Repository) -> tuple[dict[str, list[tuple[date, float]]], int | None]:
    """Curve al netto delle strategie dalla taratura storica piu' lunga (o l'ultima)."""
    runs = repo.calc_runs(limit=modes_analysis.RUNS_TO_READ, model_name="taratura")
    hist = [r for r in runs if (r.params or {}).get("universo_storico")]
    if not hist:
        return {}, None
    best = max(hist, key=lambda r: ((r.output or {}).get("anni", 0) >= LONG_YEARS, r.id))
    res = ((best.output or {}).get("simulazione") or {}).get("risultati") or []
    out: dict[str, list[tuple[date, float]]] = {}
    for r in res:
        k = str(r.get("key", ""))
        if k.startswith("strategia_") and k.removeprefix("strategia_") in CANDIDATES:
            pts = [
                (date.fromisoformat(p["as_of"][:10]), float(p["value"]))
                for p in r.get("points") or []
            ]
            out[k.removeprefix("strategia_")] = month_end_levels(pts)
    return out, best.id


def arena(
    repo: Repository,
    wl: Watchlist,
    config_dir: Path,
    as_of: datetime,
    years: int | None = None,
) -> dict[str, Any]:
    cfg = load_config(config_dir)
    contenders: list[Contender] = []
    missing: dict[str, str] = {}
    cache: dict[str, list[tuple[date, float]]] = {}

    def get(iid: str) -> list[tuple[date, float]] | None:
        if iid not in cache:
            try:
                cache[iid] = _levels(repo, wl, iid, as_of)
            except (LookupError, ValueError) as exc:
                missing[iid] = str(exc)
                return None
        return cache[iid]

    for iid, name in INDICES.items():
        if (lv := get(iid)) is not None:
            contenders.append(Contender(key=iid, nome=name, gruppo="indice", levels=lv))
    world = get("VWRL")
    if world is not None:
        contenders.append(
            Contender(
                key="modo_pilota",
                nome="Modalita' Pilota automatico",
                gruppo="modalita",
                levels=world,
                nota="ETF mondiale (VWCE, storia da VWRL)",
            )
        )
    parts = [(lv, w) for iid, w in PRUDENT if (lv := get(iid)) is not None]
    if len(parts) == len(PRUDENT):
        contenders.append(
            Contender(
                key="modo_prudente",
                nome="Modalita' Prudente 60/30/10",
                gruppo="modalita",
                levels=blend(parts),
                nota="titoli di Stato approssimati con IEF in euro; "
                "ribilanciata ogni mese senza imposte sui ribilanciamenti",
            )
        )
    curves, run_id = _strategy_curves(repo)
    names = modes_analysis.STRATEGY_NAMES
    for k, lv in curves.items():
        contenders.append(
            Contender(
                key=f"strategia_{k}",
                nome=f"Strategia: {names.get(k, k)}",
                gruppo="strategia",
                levels=lv,
                net=True,
                nota=f"dalla taratura {run_id}, gia' al netto delle imposte "
                "(anche il calo massimo, che cosi' risulta un po' piu' piccolo)",
            )
        )
    promo = modes_analysis.promotion(repo)
    if world is not None and promo.scelta in curves:
        # il nucleo tassato come in compare(): bollo nel tempo e imposta alla fine
        contenders.append(
            Contender(
                key="modo_nucleo",
                nome="Modalita' Nucleo + satellite",
                gruppo="modalita",
                levels=mix_net(
                    [
                        (_net_curve(world), 1 - SATELLITE_SHARE),
                        (curves[promo.scelta or ""], SATELLITE_SHARE),
                    ]
                ),
                net=True,
                nota=f"75% mondo + 25% {names.get(promo.scelta or '', '')}, "
                "le due parti tenute separate; calo massimo al netto delle imposte",
            )
        )
    for f in cfg.get("professionisti", []):
        if (lv := get(f["id"])) is not None:
            contenders.append(
                Contender(
                    key=f["id"],
                    nome=f["nome"],
                    gruppo="professionista",
                    levels=lv,
                    nota=f.get("tipo"),
                )
            )
    result = compare(contenders, REFERENCE, years)
    pros = [r for r in result.righe if r.gruppo == "professionista"]
    beaten: dict[str, dict[str, Any]] = {}
    for r in result.righe:
        if r.gruppo in ("modalita", "strategia") and pros:
            below = [p.key for p in pros if p.rendimento_annuo < r.rendimento_annuo]
            beaten[r.key] = {"battuti": len(below), "su": len(pros)}
    return {
        **result.model_dump(mode="json"),
        "professionisti_battuti": beaten,
        "senza_dati": missing,
        "nucleo": None
        if promo.scelta in curves
        else (
            "Nessuna strategia promossa: oggi Nucleo + satellite coincide con il Pilota automatico."
        ),
        "spiva": cfg.get("spiva"),
        "avvertenza": NOTE,
    }


def _net_curve(levels: list[tuple[date, float]]) -> list[tuple[date, float]]:
    """Livelli lordi -> valore di liquidazione (bollo nel tempo, 26% sul guadagno)."""
    base = levels[0][1]
    out = []
    for i, (d, v) in enumerate(levels):
        x = CAPITAL * v / base * (1 - STAMP_DUTY) ** (i / 12)
        out.append((d, x - max(x - CAPITAL, 0.0) * TAX_RATE))
    return out
