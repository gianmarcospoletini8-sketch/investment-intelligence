"""'E se avessi...' (ADR 0122): legge i prezzi noti, li porta in euro e chiede al motore
quanto varrebbe oggi l'investimento, accanto a un riferimento."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from iip.analysis.series import load_series
from iip.core.watchlist import Watchlist
from iip.db.repository import Repository
from iip.engines import what_if as wi
from iip.engines.series.returns import ReturnKind, to_eur

MAX_YEARS = 30
NOTE = (
    "Acquisto alla chiusura della prima seduta dopo la data, vendita all'ultima chiusura nota. "
    "Dividendi reinvestiti al netto del 26%, bollo 0,2% l'anno, 26% sulla plusvalenza; cambio "
    "BCE per i titoli in altre valute. E' un calcolo sul passato: non dice nulla sul futuro."
)


def _eur_returns(
    repo: Repository, wl: Watchlist, instrument: str, as_of: datetime, years: int
) -> tuple[list[tuple[date, float]], list[str]]:
    item = wl.instrument(instrument)
    if item is None:
        raise LookupError(f"titolo sconosciuto: {instrument}")
    series, notes = load_series(repo, instrument, list(item.sources), as_of, years)
    if series.currency == "EUR":
        price, total = series.returns(ReturnKind.PRICE), series.returns(ReturnKind.TOTAL)
    else:
        fx = repo.subject_facts_as_of(f"FX:EUR/{series.currency}", ["ecb_reference_rate"], as_of)
        rates = [(f.period.end, float(f.value)) for f in fx]
        price, w1 = to_eur(series, rates, ReturnKind.PRICE)
        total, w2 = to_eur(series, rates, ReturnKind.TOTAL)
        notes = [*notes, *dict.fromkeys(w1 + w2)]
    return wi.net_daily(price, total), notes


def view(
    repo: Repository,
    wl: Watchlist,
    instrument: str,
    start: date,
    amount: float,
    benchmark: str | None,
    commission: float,
    as_of: datetime,
) -> dict[str, Any]:
    if start >= as_of.date():
        raise ValueError("la data deve essere nel passato")
    years = min(MAX_YEARS, as_of.year - start.year + 1)
    out: dict[str, Any] = {"as_of": as_of.isoformat(), "nota": NOTE, "avvisi": []}
    for key, iid in (("titolo", instrument), ("riferimento", benchmark)):
        if not iid:
            out[key] = None
            continue
        rets, notes = _eur_returns(repo, wl, iid, as_of, years)
        sim = wi.simulate(rets, start, amount, commission)
        if (
            sim is not None
            and sim["dal"] > start.isoformat()
            and (date.fromisoformat(sim["dal"]) - start).days > 10
        ):
            notes.append(f"{iid}: i prezzi salvati partono dal {sim['dal']}")
        out[key] = {"id": iid, **sim} if sim else None
        out["avvisi"] += [n for n in notes if n not in out["avvisi"]]
        if sim is None:
            out["avvisi"].append(f"{iid}: nessun prezzo dopo il {start.isoformat()}")
    return out
