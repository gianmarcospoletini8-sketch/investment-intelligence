"""Etichette personali sugli strumenti: piu' liste ("dividendi", "da studiare", "Europa")
senza duplicare la watchlist (ADR 0097).

File config/etichette.json accanto alla watchlist, fuori da git, scritto dalla piattaforma.
Un'etichetta vale per qualunque strumento noto (watchlist o universo storico): serve solo a
raggruppare e filtrare, non cambia cosa si scarica ogni notte.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

LABELS_FILE = "etichette.json"
MAX_LABEL_CHARS = 30
MAX_LABELS_PER_ITEM = 10
_NOTE = (
    "Etichette personali (liste) sugli strumenti. File scritto dalla piattaforma dalla "
    "pagina Titoli: non serve modificarlo a mano."
)


def labels_path(watchlist_path: Path) -> Path:
    return watchlist_path.parent / LABELS_FILE


def clean(labels: list[str]) -> list[str]:
    """Spazi singoli, niente vuote, niente doppioni (maiuscole/minuscole uguali), al massimo
    MAX_LABELS_PER_ITEM. Un'etichetta troppo lunga e' un errore, non si taglia."""
    out: list[str] = []
    seen: set[str] = set()
    for raw in labels:
        label = re.sub(r"\s+", " ", raw).strip()
        if not label:
            continue
        if len(label) > MAX_LABEL_CHARS:
            raise ValueError(f"etichetta troppo lunga (max {MAX_LABEL_CHARS} caratteri): {label!r}")
        key = label.casefold()
        if key in seen:
            continue
        seen.add(key)
        out.append(label)
    if len(out) > MAX_LABELS_PER_ITEM:
        raise ValueError(f"al massimo {MAX_LABELS_PER_ITEM} etichette per strumento")
    return out


def load_labels(watchlist_path: Path) -> dict[str, list[str]]:
    path = labels_path(watchlist_path)
    if not path.exists():
        return {}
    data = json.loads(path.read_text())
    raw = data.get("etichette", {}) if isinstance(data, dict) else {}
    return {str(k): clean([str(x) for x in v]) for k, v in raw.items() if isinstance(v, list)}


def save_labels(watchlist_path: Path, labels: dict[str, list[str]]) -> None:
    """Scrive il file in modo atomico; gli strumenti senza etichette non si salvano."""
    path = labels_path(watchlist_path)
    data = {"_nota": _NOTE, "etichette": {k: v for k, v in sorted(labels.items()) if v}}
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    tmp.replace(path)


def with_item(
    labels: dict[str, list[str]], instrument: str, new: list[str]
) -> dict[str, list[str]]:
    """Copia di ``labels`` con le etichette di ``instrument`` sostituite. Un'etichetta che
    esiste gia' su un altro strumento riprende la stessa scrittura (es. "Europa")."""
    existing = {x.casefold(): x for v in labels.values() for x in v}
    cleaned = [existing.get(x.casefold(), x) for x in clean(new)]
    out = {k: v for k, v in labels.items() if k != instrument}
    if cleaned:
        out[instrument] = cleaned
    return out


def summary(labels: dict[str, list[str]]) -> list[dict[str, object]]:
    """Ogni etichetta con quanti e quali strumenti la portano, in ordine alfabetico."""
    groups: dict[str, list[str]] = {}
    for iid, items in labels.items():
        for label in items:
            groups.setdefault(label, []).append(iid)
    return [
        {"nome": k, "conteggio": len(v), "strumenti": sorted(v)}
        for k, v in sorted(groups.items(), key=lambda x: x[0].casefold())
    ]
