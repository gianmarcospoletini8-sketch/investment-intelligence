"""Movimenti anomali e prossimi risultati (ADR 0052). Solo calcoli.

- **Movimento anomalo** di una seduta: rendimento del titolo meno quello atteso dal modello
  di mercato stimato sulle sedute prima (stesso metodo dello studio degli eventi, ADR 0036);
  e' "anomalo" se supera ``Z_ALERT`` volte la deviazione tipica dei residui e almeno
  ``MIN_ABS`` in valore assoluto (sui titoli poco volatili anche un 1% puo' superare 3 volte).
- **Prossimi risultati stimati**: se la fonte non da' la data, la si stima dai comunicati sui
  risultati (8-K item 2.02) passati: ultima data piu' l'intervallo mediano degli ultimi
  quattro, solo se gli intervalli sono trimestrali (tra 70 e 110 giorni).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from statistics import median

from iip.engines.news.impact import Event, event_study

Z_ALERT = 3.0
MIN_ABS = 0.02
Z_MARK = 2.5  # per evidenziare le sedute nella pagina del titolo
QUARTER_GAPS = (70, 110)


@dataclass(frozen=True)
class Move:
    session: date
    abnormal: float  # rendimento anomalo del giorno
    z: float  # quante deviazioni tipiche
    stock_return: float
    market_return: float
    beta: float

    @property
    def alert(self) -> bool:
        return abs(self.z) >= Z_ALERT and abs(self.abnormal) >= MIN_ABS


def moves(
    stock: Sequence[tuple[date, float]],
    market: Sequence[tuple[date, float]],
    sessions: Sequence[date],
) -> list[Move]:
    """Movimento anomalo di ciascuna delle ``sessions`` (quelle senza dati sono saltate)."""
    events = [Event(d, "seduta") for d in sessions]
    study = event_study(stock, market, events)
    s, m = dict(stock), dict(market)
    out = []
    for r in study.results:
        d = r.event.session
        out.append(Move(d, r.ar[0], r.z0, s[d], m[d], r.beta))
    return out


def estimate_next_earnings(past: Sequence[date], today: date) -> date | None:
    """Prossima data stimata dai risultati passati (date in qualsiasi ordine)."""
    days = sorted(set(past))
    if len(days) < 3:
        return None
    gaps = [(b - a).days for a, b in zip(days, days[1:], strict=False)][-4:]
    if not all(QUARTER_GAPS[0] <= g <= QUARTER_GAPS[1] for g in gaps):
        return None
    nxt = days[-1] + timedelta(days=round(median(gaps)))
    # Gia' passata da piu' di qualche giorno senza comunicato: la stima non regge.
    return nxt if nxt >= today - timedelta(days=3) else None
