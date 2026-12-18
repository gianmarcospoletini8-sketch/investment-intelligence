"""Look-through del portafoglio (ADR 0135): posizioni dell'utente, settore e paese dei titoli
noti dalla watchlist, composizione degli ETF dai file caricati."""

from __future__ import annotations

from typing import Any

from iip.core.watchlist import Watchlist
from iip.engines import look_through as lt

MAX_POSITIONS = 200
NOTE = (
    "Pesi degli ETF dal file di composizione che hai caricato, alla data del file: cambiano "
    "nel tempo. Settore e paese dei titoli comprati direttamente dalla watchlist (n.d. se non "
    "indicati). Valori in euro come li hai inseriti. Non e' un consiglio di investimento."
)


def view(wl: Watchlist, positions: list[dict[str, Any]]) -> dict[str, Any]:
    if not positions or len(positions) > MAX_POSITIONS:
        raise ValueError(f"da 1 a {MAX_POSITIONS} posizioni")
    built: list[lt.Position] = []
    files: list[dict[str, Any]] = []
    for p in positions:
        iid = str(p.get("id", "")).strip().upper()
        value = float(p.get("valore") or 0)
        if not iid:
            raise ValueError("ogni posizione ha bisogno di un identificativo")
        item = wl.instrument(iid)
        text = p.get("composizione_csv")
        comp = None
        if text:
            parsed = lt.parse_holdings(str(text))
            if not parsed.holdings:
                raise ValueError(
                    f"{iid}: composizione non letta ({'; '.join(parsed.scartate[:3])})"
                )
            comp = tuple(parsed.holdings)
            files.append(
                {
                    "id": iid,
                    "formato": parsed.formato,
                    "righe": len(parsed.holdings),
                    "somma_pesi": parsed.somma,
                    "scartate": parsed.scartate[:10],
                }
            )
        built.append(
            lt.Position(
                id=iid,
                valore=value,
                settore=(item.sector if item and item.sector else "n.d."),
                paese=(item.country if item and item.country else "n.d."),
                composizione=comp,
            )
        )
    return {**lt.combine(built), "file": files, "nota": NOTE}
