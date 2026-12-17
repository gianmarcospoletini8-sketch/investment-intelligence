"""Note personali sul grafico dei prezzi: una data, un prezzo facoltativo e un testo breve
(ADR 0098), per esempio "comprato qui" o "risultati deludenti".

File config/note_grafico.json accanto alla watchlist, fuori da git, scritto dalla
piattaforma. Sono annotazioni dell'utente, non dati di mercato: non entrano in nessun calcolo.
"""

from __future__ import annotations

import json
import secrets
from datetime import date, datetime
from pathlib import Path

from pydantic import BaseModel, Field, field_validator

NOTES_FILE = "note_grafico.json"
MAX_TEXT = 200
MAX_PER_INSTRUMENT = 200
_NOTE = (
    "Note personali sui grafici dei prezzi. File scritto dalla piattaforma dalla pagina del "
    "titolo: non serve modificarlo a mano."
)


class ChartNote(BaseModel):
    id: str
    data: date
    prezzo: float | None = Field(default=None, gt=0)
    testo: str = Field(min_length=1, max_length=MAX_TEXT)
    creata: datetime

    @field_validator("testo")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = " ".join(v.split())
        if not v:
            raise ValueError("testo vuoto")
        return v


def notes_path(watchlist_path: Path) -> Path:
    return watchlist_path.parent / NOTES_FILE


def load_notes(watchlist_path: Path) -> dict[str, list[ChartNote]]:
    path = notes_path(watchlist_path)
    if not path.exists():
        return {}
    raw = json.loads(path.read_text()).get("note", {})
    return {k: [ChartNote.model_validate(n) for n in v] for k, v in raw.items()}


def save_notes(watchlist_path: Path, notes: dict[str, list[ChartNote]]) -> None:
    path = notes_path(watchlist_path)
    data = {
        "_nota": _NOTE,
        "note": {
            k: [n.model_dump(mode="json") for n in sorted(v, key=lambda n: (n.data, n.creata))]
            for k, v in sorted(notes.items())
            if v
        },
    }
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    tmp.replace(path)


def add(
    notes: dict[str, list[ChartNote]],
    instrument: str,
    day: date,
    text: str,
    price: float | None,
    at: datetime,
) -> tuple[dict[str, list[ChartNote]], ChartNote]:
    """Copia di ``notes`` con una nota in piu' per ``instrument``."""
    items = notes.get(instrument, [])
    if len(items) >= MAX_PER_INSTRUMENT:
        raise ValueError(f"al massimo {MAX_PER_INSTRUMENT} note per strumento")
    if day > at.date():
        raise ValueError("la data della nota e' nel futuro")
    note = ChartNote(id=secrets.token_hex(4), data=day, prezzo=price, testo=text, creata=at)
    return {**notes, instrument: [*items, note]}, note


def remove(
    notes: dict[str, list[ChartNote]], instrument: str, note_id: str
) -> dict[str, list[ChartNote]]:
    """Copia di ``notes`` senza la nota ``note_id``; KeyError se non c'e'."""
    items = notes.get(instrument, [])
    keep = [n for n in items if n.id != note_id]
    if len(keep) == len(items):
        raise KeyError(note_id)
    return {**notes, instrument: keep}
