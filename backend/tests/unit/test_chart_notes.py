from datetime import UTC, date, datetime
from pathlib import Path

import pytest
from pydantic import ValidationError

from iip.core.chart_notes import add, load_notes, remove, save_notes

AT = datetime(2026, 12, 17, 10, tzinfo=UTC)


def test_add_remove_roundtrip(tmp_path: Path) -> None:
    wl = tmp_path / "watchlist.json"
    assert load_notes(wl) == {}
    notes, n1 = add({}, "AAPL", date(2026, 3, 2), "  comprato   qui ", 180.5, AT)
    notes, n2 = add(notes, "AAPL", date(2025, 1, 5), "risultati", None, AT)
    assert n1.testo == "comprato qui" and n1.id != n2.id
    save_notes(wl, notes)
    loaded = load_notes(wl)
    assert [n.data for n in loaded["AAPL"]] == [date(2025, 1, 5), date(2026, 3, 2)]
    notes = remove(loaded, "AAPL", n1.id)
    assert [n.id for n in notes["AAPL"]] == [n2.id]
    with pytest.raises(KeyError):
        remove(notes, "AAPL", "nope")
    save_notes(wl, remove(notes, "AAPL", n2.id))
    assert load_notes(wl) == {}


def test_validation() -> None:
    with pytest.raises(ValidationError):
        add({}, "A", date(2026, 1, 1), "   ", None, AT)
    with pytest.raises(ValidationError):
        add({}, "A", date(2026, 1, 1), "x" * 201, None, AT)
    with pytest.raises(ValidationError):
        add({}, "A", date(2026, 1, 1), "x", -1.0, AT)
    with pytest.raises(ValueError, match="futuro"):
        add({}, "A", date(2027, 1, 1), "x", None, AT)
