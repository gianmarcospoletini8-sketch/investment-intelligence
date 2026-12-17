from pathlib import Path

import pytest

from iip.core.labels import clean, load_labels, save_labels, summary, with_item


def test_clean() -> None:
    assert clean([" da  studiare ", "", "Europa", "europa"]) == ["da studiare", "Europa"]
    with pytest.raises(ValueError):
        clean(["x" * 31])
    with pytest.raises(ValueError):
        clean([f"e{i}" for i in range(11)])


def test_with_item_reuses_spelling_and_removes() -> None:
    labels = with_item({}, "ENI", ["Europa", "dividendi"])
    labels = with_item(labels, "SAP", ["EUROPA"])
    assert labels == {"ENI": ["Europa", "dividendi"], "SAP": ["Europa"]}
    labels = with_item(labels, "SAP", [])
    assert labels == {"ENI": ["Europa", "dividendi"]}


def test_summary() -> None:
    s = summary({"ENI": ["Europa", "dividendi"], "SAP": ["Europa"]})
    assert s == [
        {"nome": "dividendi", "conteggio": 1, "strumenti": ["ENI"]},
        {"nome": "Europa", "conteggio": 2, "strumenti": ["ENI", "SAP"]},
    ]


def test_save_and_load(tmp_path: Path) -> None:
    wl = tmp_path / "watchlist.json"
    assert load_labels(wl) == {}
    save_labels(wl, {"ENI": ["Europa"], "X": []})
    assert load_labels(wl) == {"ENI": ["Europa"]}
    assert not (tmp_path / "etichette.tmp").exists()
