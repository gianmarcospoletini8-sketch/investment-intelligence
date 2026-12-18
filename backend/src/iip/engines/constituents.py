"""Costituenti di un indice a una data e ingressi/uscite (ADR 0133), dai periodi di
appartenenza (oggi: S&P 500 dal file storico ``sp500_membri.csv``)."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from datetime import date
from typing import Any, Protocol


class Membership(Protocol):
    """Un periodo nell'indice (``iip.dal.historical_universe.Membership``)."""

    ticker: str
    start: date
    end: date | None

    def contains(self, d: date) -> bool: ...


def last_known_date(ms: Iterable[Membership]) -> date:
    return max(max(m.start, m.end or m.start) for m in ms)


def members_at(ms: Iterable[Membership], d: date) -> set[str]:
    return {m.ticker for m in ms if m.contains(d)}


def as_of_day(ms: Sequence[Membership], day: date) -> date:
    """Il file e' aggiornato fino all'ultima data che cita: oltre, la composizione e' quella
    di quel giorno (detto chiaramente in pagina)."""
    return min(day, last_known_date(ms))


def changes(ms: Iterable[Membership], since: date, until: date) -> list[dict[str, Any]]:
    """Ingressi e uscite tra ``since`` e ``until``, dal piu' recente. Un ingresso il primo
    giorno del file non e' un ingresso vero (e' l'inizio dei dati)."""
    ms = list(ms)
    first = min(m.start for m in ms) if ms else since
    out: list[dict[str, Any]] = []
    for m in ms:
        if since <= m.start <= until and m.start != first:
            out.append({"data": m.start.isoformat(), "ticker": m.ticker, "evento": "ingresso"})
        if m.end is not None and since <= m.end <= until:
            out.append({"data": m.end.isoformat(), "ticker": m.ticker, "evento": "uscita"})
    return sorted(out, key=lambda r: (r["data"], r["evento"], r["ticker"]), reverse=True)


def members(ms: Sequence[Membership], day: date) -> list[dict[str, Any]]:
    """Membri al giorno con la data di (ultimo) ingresso e da quanti anni sono dentro."""
    current = members_at(ms, day)
    since: dict[str, date] = {}
    for m in ms:
        if m.ticker in current and m.contains(day):
            since[m.ticker] = m.start
    return [
        {"ticker": t, "dal": since[t].isoformat(), "anni": round((day - since[t]).days / 365.25, 1)}
        for t in sorted(current)
    ]


def turnover(ms: Sequence[Membership], day: date, years: int = 10) -> dict[str, Any]:
    """Quanti dei membri di ``years`` anni fa sono ancora dentro: misura della sopravvivenza."""
    past = date(day.year - years, day.month, min(day.day, 28))
    then, now = members_at(ms, past), members_at(ms, day)
    still = then & now
    return {
        "anni": years,
        "membri_allora": len(then),
        "ancora_dentro": len(still),
        "quota": len(still) / len(then) if then else None,
    }
