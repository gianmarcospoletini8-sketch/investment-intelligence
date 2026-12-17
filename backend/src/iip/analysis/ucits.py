"""Equivalenti europei degli ETF americani usati nei test (ADR 0045)."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from iip.analysis.goals import eur_levels, monthly_returns
from iip.core.watchlist import Watchlist
from iip.db.repository import Repository
from iip.engines.etf.equivalents import compare

FILE = "ucits.json"
NOTE = (
    "Gli ETF americani non si possono comprare da un conto italiano (manca il documento "
    "KID richiesto dalle regole europee PRIIPs): nei test servono come storia lunga, "
    "nell'acquisto vero si usa l'equivalente. Confronto in euro, rendimento totale, sui "
    "mesi in cui esistono entrambi. Il passato non garantisce che la differenza resti "
    "uguale; non e' consulenza finanziaria."
)


def load_pairs(config_dir: Path) -> dict[str, Any]:
    path = config_dir / FILE
    if not path.exists():
        return {"coppie": [], "verificato": None}
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data


def equivalents(
    repo: Repository, wl: Watchlist, config_dir: Path, as_of: datetime
) -> dict[str, Any]:
    cfg = load_pairs(config_dir)
    rows = []
    for pair in cfg.get("coppie", []):
        row = {k: v for k, v in pair.items()}
        row["confronto"] = None
        row["motivo"] = None
        try:
            us, _ = eur_levels(repo, wl, pair["usa"], as_of)
            eu, notes = eur_levels(repo, wl, pair["ucits"], as_of)
            row["confronto"] = compare(dict(monthly_returns(us)), dict(monthly_returns(eu)))
            if row["confronto"] is None:
                row["motivo"] = "meno di 12 mesi in comune"
            row["note_dati"] = notes
        except (LookupError, ValueError) as exc:
            row["motivo"] = str(exc)
        rows.append(row)
    return {"coppie": rows, "verificato": cfg.get("verificato"), "avvertenza": NOTE}
