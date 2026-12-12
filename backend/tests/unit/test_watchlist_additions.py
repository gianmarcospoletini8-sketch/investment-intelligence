"""Titoli aggiunti dall'utente accanto alla watchlist (ADR 0034)."""

import json
from pathlib import Path

from iip.core.watchlist import (
    WatchedInstrument,
    load_additions,
    load_watchlist,
    save_additions,
)

BASE = {
    "instruments": [
        {"id": "AAA", "currency": "USD", "sources": {"yfinance": "AAA"}, "subject": "CIK0000000001"}
    ],
    "sec_ciks": ["1"],
}


def test_additions_merge_into_watchlist(tmp_path: Path) -> None:
    path = tmp_path / "watchlist.json"
    path.write_text(json.dumps(BASE))
    assert load_additions(path) == []
    assert [i.id for i in load_watchlist(path).instruments] == ["AAA"]
    save_additions(
        path,
        [
            WatchedInstrument(
                id="BBB",
                currency="USD",
                sources={"yfinance": "BBB"},
                subject="CIK0000000042",
                benchmark="SPY",
            ),
            # gia' nella watchlist: resta la versione del file principale
            WatchedInstrument(id="AAA", currency="EUR", sources={"yfinance": "X"}),
            WatchedInstrument(
                id="VTI", currency="USD", sources={"yfinance": "VTI"}, riferimento=True
            ),
        ],
    )
    wl = load_watchlist(path)
    assert [i.id for i in wl.instruments] == ["AAA", "BBB", "VTI"]
    assert wl.instrument("AAA").currency == "USD"  # type: ignore[union-attr]
    assert wl.sec_ciks == ["1", "42"]
    assert not (tmp_path / "watchlist_aggiunti.tmp").exists()
    saved = json.loads((tmp_path / "watchlist_aggiunti.json").read_text())
    assert saved["instruments"][2] == {
        "id": "VTI",
        "currency": "USD",
        "sources": {"yfinance": "VTI"},
        "riferimento": True,
    }
