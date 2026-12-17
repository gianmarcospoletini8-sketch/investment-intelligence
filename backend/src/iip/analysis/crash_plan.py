"""Piano per i crolli (ADR 0050).

Si scrive oggi, a mente fredda, cosa fare se il mercato scende del 20%, del 30% o del 40%
dal massimo; quando succede, l'avviso su Telegram ripete il piano con le parole scritte
allora. Il piano sta in ``config/piano_crolli.json`` (fuori da git, scritto dalla pagina).
Il calo si misura sull'indice scelto (di norma il FTSE All-World, ETF VWRL), a rendimento
totale, dal massimo degli ultimi 12 mesi.
"""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from iip.analysis.series import load_series
from iip.core.watchlist import Watchlist
from iip.db.repository import Repository
from iip.engines.alerts.rules import Alert, crash_alert
from iip.engines.series.returns import ReturnKind

FILE = "piano_crolli.json"
DEFAULT_INDEX = "VWRL"
LEVELS = (0.20, 0.30, 0.40)


class CrashStep(BaseModel):
    drop: float = Field(gt=0, lt=1)  # 0.20 = -20% dal massimo
    plan: str = Field(max_length=2000)


class CrashPlan(BaseModel):
    index: str = DEFAULT_INDEX
    steps: list[CrashStep] = Field(default_factory=list)
    written_at: datetime | None = None


def plan_path(watchlist_path: Path) -> Path:
    return watchlist_path.parent / FILE


def load_plan(watchlist_path: Path) -> CrashPlan:
    path = plan_path(watchlist_path)
    if not path.exists():
        return CrashPlan()
    return CrashPlan.model_validate(json.loads(path.read_text(encoding="utf-8")))


def save_plan(watchlist_path: Path, plan: CrashPlan) -> None:
    path = plan_path(watchlist_path)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(plan.model_dump_json(indent=2), encoding="utf-8")
    tmp.replace(path)


def drawdown(repo: Repository, wl: Watchlist, index: str, as_of: datetime) -> dict[str, Any]:
    """Calo dell'indice dal massimo degli ultimi 12 mesi (livelli a rendimento totale)."""
    item = wl.instrument(index)
    if item is None:
        raise LookupError(f"{index} non e' nella watchlist")
    series, _ = load_series(repo, index, list(item.sources), as_of, 2)
    levels = series.levels(ReturnKind.TOTAL)
    if not levels:
        raise ValueError(f"nessun prezzo per {index}")
    since = as_of.date() - timedelta(days=365)
    recent = [(d, v) for d, v in levels if d >= since] or levels[-1:]
    peak_day, peak = max(recent, key=lambda x: x[1])
    last_day, last = levels[-1]
    return {
        "indice": index,
        "massimo": peak_day.isoformat(),
        "ultimo": last_day.isoformat(),
        "calo": last / peak - 1,
    }


def plan_view(
    repo: Repository, wl: Watchlist, watchlist_path: Path, as_of: datetime
) -> dict[str, Any]:
    plan = load_plan(watchlist_path)
    try:
        state: dict[str, Any] | None = drawdown(repo, wl, plan.index, as_of)
        reason = None
    except (LookupError, ValueError) as exc:
        state, reason = None, str(exc)
    return {
        "piano": plan.model_dump(mode="json"),
        "livelli_suggeriti": list(LEVELS),
        "stato": state,
        "motivo": reason,
        "scattati": [s.drop for s in plan.steps if state is not None and state["calo"] <= -s.drop],
    }


def crash_alerts(
    repo: Repository, wl: Watchlist, watchlist_path: Path, as_of: datetime
) -> list[Alert]:
    plan = load_plan(watchlist_path)
    if not plan.steps:
        return []
    try:
        st = drawdown(repo, wl, plan.index, as_of)
    except (LookupError, ValueError):
        return []
    return [
        crash_alert(plan.index, s.drop, st["calo"], date.fromisoformat(st["massimo"]), s.plan)
        for s in sorted(plan.steps, key=lambda x: x.drop)
        if st["calo"] <= -s.drop
    ]
