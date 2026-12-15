"""PAC e simulatore di obiettivi dal database (ADR 0040).

Prezzi: serie a rendimento totale as-of (ADR 0013) convertita in euro con il cambio BCE
del giorno; solo i dati noti a ``as_of``.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from iip.analysis.calibration import _fx_levels, level_on
from iip.analysis.series import load_series
from iip.core.watchlist import Watchlist
from iip.db.repository import Repository
from iip.engines.goals.montecarlo import GoalSpec, simulate_goal
from iip.engines.goals.pac import PacSpec, rolling_pac, simulate_pac
from iip.engines.series.returns import ReturnKind

YEARS = 30  # tutto lo storico disponibile
NOTE = (
    "Simulazione su prezzi storici a rendimento totale in euro (dividendi reinvestiti), con "
    "costi, bollo e imposta del 26% sul guadagno finale. Lo storico disponibile e' breve e "
    "il passato non si ripete: per questo il simulatore mostra anche la variante prudente."
)


def eur_levels(
    repo: Repository, wl: Watchlist, instrument: str, as_of: datetime
) -> tuple[list[tuple[date, float]], list[str]]:
    item = wl.instrument(instrument)
    if item is None:
        raise LookupError(f"strumento non nella watchlist: {instrument}")
    series, notes = load_series(repo, instrument, list(item.sources), as_of, YEARS)
    levels = series.levels(ReturnKind.TOTAL)
    if item.currency == "EUR":
        return levels, notes
    fx = _fx_levels(repo, item.currency, as_of)
    out = []
    for d, lv in levels:
        k = level_on(fx, d)
        if k is not None:
            out.append((d, lv * k))
    if not out:
        raise ValueError(f"manca il cambio EUR/{item.currency} per {instrument}")
    return out, [*notes, f"convertito in euro al cambio BCE EUR/{item.currency} del giorno"]


def monthly_returns(levels: list[tuple[date, float]]) -> list[tuple[date, float]]:
    """Rendimenti mensili dall'ultimo livello di ogni mese (mesi completi)."""
    ends: dict[tuple[int, int], tuple[date, float]] = {}
    for d, lv in levels:
        ends[(d.year, d.month)] = (d, lv)
    keys = sorted(ends)
    return [(ends[b][0], ends[b][1] / ends[a][1] - 1) for a, b in zip(keys, keys[1:], strict=False)]


def blended_monthly(
    repo: Repository, wl: Watchlist, weights: dict[str, float], as_of: datetime
) -> tuple[list[float], dict[str, Any]]:
    """Rendimenti mensili di un portafoglio ribilanciato ogni mese, sui mesi comuni."""
    total = sum(w for w in weights.values() if w > 0)
    if total <= 0:
        raise ValueError("pesi del portafoglio mancanti")
    per: dict[str, dict[tuple[int, int], float]] = {}
    notes: list[str] = []
    for inst, w in weights.items():
        if w <= 0:
            continue
        lv, n = eur_levels(repo, wl, inst, as_of)
        notes += [f"{inst}: {x}" for x in n]
        per[inst] = {(d.year, d.month): r for d, r in monthly_returns(lv)}
    common = sorted(set.intersection(*(set(v) for v in per.values())))
    # l'ultimo mese puo' essere incompleto: si toglie se e' quello di as_of
    if common and common[-1] == (as_of.year, as_of.month):
        common = common[:-1]
    out = [sum(per[i][k] * weights[i] / total for i in per) for k in common]
    info = {
        "mesi": len(out),
        "dal": f"{common[0][0]}-{common[0][1]:02d}" if common else None,
        "al": f"{common[-1][0]}-{common[-1][1]:02d}" if common else None,
        "pesi": {i: weights[i] / total for i in per},
        "note": notes,
    }
    return out, info


def pac_history(
    repo: Repository,
    wl: Watchlist,
    instrument: str,
    spec: PacSpec,
    start: date | None,
    end: date | None,
    as_of: datetime,
    rolling_years: int = 5,
) -> dict[str, Any]:
    levels, notes = eur_levels(repo, wl, instrument, as_of)
    s = start or levels[0][0]
    e = end or levels[-1][0]
    out = simulate_pac(levels, spec, s, e)
    quarterly = simulate_pac(levels, spec.model_copy(update={"every_months": 3,
                             "amount_eur": spec.amount_eur * 3}), s, e)  # fmt: skip
    ruled = simulate_pac(levels, spec.model_copy(update={"rule": "cali"}), s, e)
    return {
        "titolo": instrument,
        "pac": out.model_dump(mode="json"),
        "con_regole": {k: v for k, v in ruled.model_dump(mode="json").items() if k != "curve"},
        "trimestrale": {k: v for k, v in quarterly.model_dump(mode="json").items() if k != "curve"},
        "finestre": rolling_pac(levels, spec, rolling_years),
        "storico_dal": levels[0][0].isoformat(),
        "note": notes,
        "avvertenza": NOTE,
    }


def goal(
    repo: Repository,
    wl: Watchlist,
    weights: dict[str, float],
    spec: GoalSpec,
    as_of: datetime,
) -> dict[str, Any]:
    rets, info = blended_monthly(repo, wl, weights, as_of)
    hist = simulate_goal(rets, spec, "storico")
    prudent = simulate_goal(rets, spec, "prudente")
    return {
        "dati": info,
        "storico": hist.model_dump(mode="json"),
        "prudente": prudent.model_dump(mode="json"),
        "ipotesi": {
            "inflazione": spec.inflation,
            "costi_annui": spec.annual_costs,
            "bollo": spec.stamp_duty,
            "imposta": spec.tax_rate,
            "rendimento_prudente": spec.prudent_return,
            "blocchi_mesi": spec.block_months,
            "simulazioni": spec.simulations,
        },
        "avvertenza": NOTE,
    }
