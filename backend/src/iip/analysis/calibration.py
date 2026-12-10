"""Taratura storica: le schede decisionali rigiocate a fine mese (ADR 0031).

Per ogni fine mese del periodo:
1. le schede si ricalcolano con ``run_decisions`` alla data, con i soli dati noti allora
   (valutazioni, bilanci, prezzi as-of), dentro un punto di salvataggio del database che
   poi si annulla: nessuna scheda, valutazione o calcolo del passato resta salvato;
2. dal piano (ADR 0030) si prende l'azione, con il prezzo di ingresso calcolato e senza
   portafoglio (quindi niente "vendi");
3. con i prezzi di oggi si misura cosa e' successo nei 12 mesi dopo: rendimento totale del
   titolo e differenza con il suo indice di riferimento (``benchmark`` della watchlist),
   ognuno nella propria valuta.

Alla fine si salva un solo calcolo (modello ``taratura``) con il riepilogo e le
osservazioni, mostrato da ``iip taratura`` e dalla pagina Taratura.
"""

from __future__ import annotations

import calendar
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from typing import Any

from iip.analysis.decision import run_decisions
from iip.analysis.screener import default_universe
from iip.analysis.series import load_series
from iip.core.watchlist import Watchlist
from iip.db.repository import Repository
from iip.engines.decision.calibration import CALIBRATION_VERSION, Observation, calibrate
from iip.engines.decision.plan import plan_from_card
from iip.engines.series.returns import ReturnKind

MODEL = "taratura"
HORIZON_DAYS = 365
MAX_YEARS = 10
DISCLAIMER = (
    "La taratura rigioca regole meccaniche sul passato con l'universo di oggi: indica se le "
    "soglie sono sensate, non promette rendimenti futuri e non e' consulenza finanziaria."
)

Levels = list[tuple[date, float]]


def month_ends(end: date, years: int) -> list[datetime]:
    """Fine di ogni mese, dal piu' vecchio, fino al mese chiuso prima di ``end``."""
    out: list[datetime] = []
    y, m = end.year, end.month
    for _ in range(years * 12):
        m -= 1
        if m == 0:
            y, m = y - 1, 12
        day = calendar.monthrange(y, m)[1]
        out.append(datetime(y, m, day, 23, 59, 59, tzinfo=UTC))
    return sorted(out)


def level_on(levels: Levels, d: date) -> float | None:
    """Ultimo livello in data ``d`` o prima (None se la serie comincia dopo)."""
    lo, hi = 0, len(levels) - 1
    best = None
    while lo <= hi:
        mid = (lo + hi) // 2
        if levels[mid][0] <= d:
            best = levels[mid][1]
            lo = mid + 1
        else:
            hi = mid - 1
    return best


def forward_return(levels: Levels, d: date, days: int = HORIZON_DAYS) -> float | None:
    if not levels or d + timedelta(days=days) > levels[-1][0]:
        return None
    a, b = level_on(levels, d), level_on(levels, d + timedelta(days=days))
    if a is None or b is None or a <= 0:
        return None
    return b / a - 1


def _levels(repo: Repository, wl: Watchlist, iid: str | None, as_of: datetime) -> Levels:
    if not iid:
        return []
    item = wl.instrument(iid)
    if item is None:
        return []
    try:
        series, _ = load_series(repo, iid, list(item.sources), as_of, MAX_YEARS + 1)
        return series.levels(ReturnKind.TOTAL)
    except ValueError:
        return []


def run_calibration(
    repo: Repository,
    wl: Watchlist,
    now: Callable[[], datetime],
    years: int = 10,
    equity_risk_premium: float = 0.05,
    progress: Callable[[int, int], None] | None = None,
) -> dict[str, Any]:
    started = now()
    years = max(1, min(years, MAX_YEARS))
    today = now()
    dates = month_ends(today.date(), years)
    ids = default_universe(wl)
    levels = {iid: _levels(repo, wl, iid, today) for iid in ids}
    bench: dict[str, Levels] = {}
    for iid in ids:
        item = wl.instrument(iid)
        b = item.benchmark if item is not None else None
        if b and b not in bench:
            bench[b] = _levels(repo, wl, b, today)
    obs: list[Observation] = []
    errors: list[str] = []
    for i, as_of in enumerate(dates):
        if progress is not None:
            progress(i, len(dates))
        sp = repo.s.begin_nested()
        try:
            out = run_decisions(repo, wl, as_of, now, equity_risk_premium, save=False)
        except Exception as exc:  # una data che non si calcola non ferma le altre
            errors.append(f"{as_of.date()}: {exc}")
            continue
        finally:
            sp.rollback()
        d = as_of.date()
        for card in out["schede"]:
            plan = plan_from_card(card)
            facts = card.get("facts") or {}
            item = wl.instrument(card["id"])
            fwd = forward_return(levels.get(card["id"], []), d)
            b = item.benchmark if item is not None else None
            fb = forward_return(bench.get(b, []), d) if b else None
            obs.append(
                Observation(
                    as_of=d,
                    instrument=card["id"],
                    action=plan.action,
                    distance_to_entry=card.get("distance_to_entry"),
                    quality=(card.get("quality") or {}).get("level"),
                    confidence=card.get("confidence_level"),
                    judgment=card["judgment"],
                    fwd_return=fwd,
                    fwd_excess=fwd - fb if fwd is not None and fb is not None else None,
                    sector=card.get("sector"),
                    price=card.get("price"),
                    pe=facts.get("pe"),
                    fcf_yield=facts.get("rendimento_fcf"),
                    momentum=facts.get("momentum_12_1"),
                    above_sma200=facts.get("prezzo_su_sma200"),
                    quality_score=(card.get("quality") or {}).get("score"),
                )
            )
    if progress is not None:
        progress(len(dates), len(dates))
    cal = calibrate(obs)
    result: dict[str, Any] = {
        "creata": today.isoformat(),
        "anni": years,
        "erp": equity_risk_premium,
        "riepilogo": cal.model_dump(mode="json"),
        "osservazioni": [o.model_dump(mode="json") for o in obs],
        "errori": errors,
        "avvertenza": DISCLAIMER,
        "versione": CALIBRATION_VERSION,
    }
    run_id = repo.save_calc_run(
        MODEL,
        CALIBRATION_VERSION,
        {"anni": years, "erp": equity_risk_premium, "titoli": ids},
        {"date": [x.isoformat() for x in dates]},
        result,
        started,
        now(),
    )
    result["calc_run_id"] = run_id
    return result


def latest_calibration(repo: Repository) -> dict[str, Any] | None:
    runs = repo.calc_runs(limit=1, model_name=MODEL)
    if not runs:
        return None
    out = dict(runs[0].output or {})
    out["calc_run_id"] = runs[0].id
    return out


def format_calibration(out: dict[str, Any]) -> str:
    c = out["riepilogo"]
    lines = [
        f"Taratura {c['start']} - {c['end']}: {c['months']} fine mese, "
        f"{c['observations']} schede ({c['evaluable']} valutabili)",
        "",
        "Azioni: " + ", ".join(f"{k} {v}" for k, v in sorted(c["by_action"].items())),
        "",
    ]
    lines += [f"- {f}" for f in c["findings"]]
    lines += ["", "E se il prezzo di ingresso fosse piu' alto:"]
    for w in c["what_if"]:
        o = w["outcome"]
        exc = "n.d." if o["mean_excess"] is None else f"{o['mean_excess'] * 100:+.1f}%"
        lines.append(
            f"  +{w['entry_raised_by'] * 100:3.0f} punti: {w['buys']:4d} occasioni "
            f"({w['share'] * 100:4.1f}%), eccesso medio 12 mesi {exc} "
            f"(su {o['n_with_outcome']})"
        )
    if out.get("errori"):
        lines += ["", f"Date non calcolate: {len(out['errori'])}"]
    lines += ["", out["avvertenza"]]
    return "\n".join(lines)
