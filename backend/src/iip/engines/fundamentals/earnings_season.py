"""Stagione delle trimestrali (ADR 0090): quante societa' guadagnano piu' dell'anno prima e
di quanto crescono, tutte insieme, utili e ricavi. Dati depositati alla SEC, nessuna stima
degli analisti (non gratuita): il confronto e' con lo stesso trimestre dell'anno prima."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date
from typing import Any

MODEL_VERSION = "1.0"
FILING_DAYS = 45  # le grandi societa' depositano il 10-Q entro 40 giorni dalla chiusura

Values = Mapping[str, float]  # CIK -> valore


def quarter_end(year: int, quarter: int) -> date:
    month = quarter * 3
    return date(year, month, 30 if month in (6, 9) else 31)


def recent_quarters(today: date, n: int) -> list[tuple[int, int]]:
    """Gli ultimi ``n`` trimestri di calendario gia' chiusi, dal piu' vecchio."""
    y, q = today.year, (today.month - 1) // 3 + 1
    out = []
    for _ in range(n):
        q -= 1
        if q == 0:
            y, q = y - 1, 4
        out.append((y, q))
    return out[::-1]


def _growth(cur: float, prev: float) -> float | None:
    return cur / prev - 1 if prev > 0 else None


def quarter_stats(
    current: Mapping[str, Values],
    year_ago: Mapping[str, Values],
    universe: Mapping[str, str],
    year: int,
    quarter: int,
    today: date,
) -> dict[str, Any]:
    """``current`` e ``year_ago``: per voce ('utile', 'ricavi', 'eps') i valori per CIK.
    ``universe``: CIK -> id del titolo."""
    cur_ni, prev_ni = current.get("utile", {}), year_ago.get("utile", {})
    cur_eps, prev_eps = current.get("eps", {}), year_ago.get("eps", {})
    cur_rev, prev_rev = current.get("ricavi", {}), year_ago.get("ricavi", {})
    reported = [c for c in universe if c in cur_ni or c in cur_eps]
    up = compared = rev_up = rev_compared = 0
    ni_sum = ni_prev_sum = rev_sum = rev_prev_sum = 0.0
    rows = []
    for cik in reported:
        if cik in cur_eps and cik in prev_eps:
            better: bool | None = cur_eps[cik] > prev_eps[cik]
        elif cik in cur_ni and cik in prev_ni:
            better = cur_ni[cik] > prev_ni[cik]
        else:
            better = None
        if better is not None:
            compared += 1
            up += int(better)
        if cik in cur_ni and cik in prev_ni:
            ni_sum += cur_ni[cik]
            ni_prev_sum += prev_ni[cik]
        rev_growth = None
        if cik in cur_rev and cik in prev_rev:
            rev_compared += 1
            rev_up += int(cur_rev[cik] > prev_rev[cik])
            rev_sum += cur_rev[cik]
            rev_prev_sum += prev_rev[cik]
            rev_growth = _growth(cur_rev[cik], prev_rev[cik])
        rows.append(
            {
                "id": universe[cik],
                "utile_sopra_anno_prima": better,
                "crescita_utile": (
                    _growth(cur_ni[cik], prev_ni[cik]) if cik in cur_ni and cik in prev_ni else None
                ),
                "crescita_ricavi": rev_growth,
            }
        )
    end = quarter_end(year, quarter)
    days = (today - end).days
    return {
        "trimestre": f"{year}Q{quarter}",
        "chiuso_il": end.isoformat(),
        "in_corso": days <= FILING_DAYS,
        "universo": len(universe),
        "riportati": len(reported),
        "confrontabili": compared,
        "quota_utile_in_crescita": up / compared if compared else None,
        "quota_ricavi_in_crescita": rev_up / rev_compared if rev_compared else None,
        "crescita_utili_aggregata": _growth(ni_sum, ni_prev_sum) if ni_prev_sum else None,
        "crescita_ricavi_aggregata": _growth(rev_sum, rev_prev_sum) if rev_prev_sum else None,
        "titoli": sorted(rows, key=lambda r: r["id"]),
    }
