"""Inflazione personale (ADR 0079): il paniere di spesa di chi usa la piattaforma contro
l'indice generale dei prezzi, con gli indici ufficiali per capitolo di spesa.

Inflazione personale di un mese = media dei rendimenti mensili degli indici dei capitoli,
pesati con la quota di spesa indicata; l'indice personale e' la loro composizione. Sui 12
mesi e' una buona approssimazione di come ISTAT ed Eurostat aggregano i capitoli (pesi
fissi nell'anno).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import date
from typing import Any

MODEL_VERSION = "1.0"
YEARS = 5

Index = Sequence[tuple[date, float]]  # (fine mese, indice)


def _by_month(points: Index) -> dict[tuple[int, int], float]:
    return {(d.year, d.month): v for d, v in points}


def _back(month: tuple[int, int], n: int) -> tuple[int, int]:
    y, m = month
    k = y * 12 + (m - 1) - n
    return k // 12, k % 12 + 1


def _label(month: tuple[int, int]) -> str:
    return f"{month[0]}-{month[1]:02d}"


def personal(
    total: Index,
    divisions: Mapping[str, Index],
    weights: Mapping[str, float],
    names: Mapping[str, str],
) -> dict[str, Any]:
    base: dict[str, Any] = {"model_version": MODEL_VERSION}
    tot = _by_month(total)
    div = {k: _by_month(v) for k, v in divisions.items() if v}
    w = {k: float(v) for k, v in weights.items() if k in div and v and v > 0}
    if not tot:
        return base | {"stato": "non_valutabile", "motivo": "indici dei prezzi non scaricati"}
    last = max(tot)
    if w:
        common = set(tot).intersection(*(div[k] for k in w))
        if common:
            last = max(common)
    prev = _back(last, 12)
    official = tot[last] / tot[prev] - 1 if prev in tot else None
    rows = []
    total_w = sum(w.values())
    for k, name in names.items():
        series = div.get(k, {})
        yoy = series[last] / series[prev] - 1 if last in series and prev in series else None
        share = w.get(k, 0.0) / total_w if total_w else 0.0
        rows.append(
            {
                "capitolo": k,
                "nome": name,
                "variazione_12m": yoy,
                "peso": share,
                "contributo": share * yoy if yoy is not None else None,
            }
        )
    out: dict[str, Any] = base | {
        "mese": _label(last),
        "ufficiale_12m": official,
        "capitoli": rows,
    }
    usable = {k: v for k, v in w.items() if last in div[k] and prev in div[k]}
    if not usable:
        return out | {"stato": "solo_ufficiale", "motivo": "nessun peso indicato"}
    sw = sum(usable.values())
    # indice personale mese per mese sugli ultimi anni
    months = [_back(last, n) for n in range(12 * YEARS, -1, -1)]
    level, off_level = 1.0, 1.0
    chain: list[dict[str, Any]] = []
    for a, b in zip(months, months[1:], strict=False):
        if not all(a in div[k] and b in div[k] for k in usable) or a not in tot or b not in tot:
            chain = []
            level = off_level = 1.0
            continue
        level *= 1 + sum(v / sw * (div[k][b] / div[k][a] - 1) for k, v in usable.items())
        off_level *= tot[b] / tot[a]
        chain.append({"mese": _label(b), "personale": level, "ufficiale": off_level})
    personal_12 = sum(v / sw * (div[k][last] / div[k][prev] - 1) for k, v in usable.items())
    return out | {
        "stato": "ok",
        "personale_12m": personal_12,
        "differenza_12m": personal_12 - official if official is not None else None,
        "cumulata_personale": chain[-1]["personale"] - 1 if chain else None,
        "cumulata_ufficiale": chain[-1]["ufficiale"] - 1 if chain else None,
        "dal": chain[0]["mese"] if chain else None,
        "serie": chain,
        "pesi_senza_dati": sorted(set(weights) - set(usable)),
    }
