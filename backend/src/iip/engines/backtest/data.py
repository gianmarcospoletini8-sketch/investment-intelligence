"""Dati del backtest e vista as-of che le strategie ricevono (ADR 0016).

La strategia non riceve mai i dati completi: a ogni data di ribilanciamento T il motore
costruisce una ``MarketView`` che contiene solo le righe note alla decisione (dopo la
chiusura di T) e con data di negoziazione non successiva a T. Un oggetto con date future
non esiste dentro la vista, quindi una strategia non puo' usarlo nemmeno per errore.

Momento della decisione: inizio del giorno dopo T a New York (stessa regola prudenziale
con cui le fonti datano i prezzi, ``core.periods.next_day_start``). Le barre di T sono
note a quel momento, quelle di T+1 no.
"""

from __future__ import annotations

from bisect import bisect_right
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from iip.core.periods import NEW_YORK, next_day_start
from iip.core.provenance import SourceTier
from iip.dal.models import CorporateAction, PriceBar
from iip.dal.universe import ListingEvent, ListingEventType, universe_as_of
from iip.engines.series.returns import ReturnSeries, build_return_series, weekdays_between

# Un titolo senza eventi di quotazione noti e' considerato nell'universo se ha un prezzo
# noto negli ultimi giorni feriali (universo dedotto dai prezzi, dichiarato).
PRICE_UNIVERSE_WEEKDAYS = 5
# Cambio: si usa l'ultimo pubblicato entro questi giorni di calendario.
FX_MAX_LAG_DAYS = 7
OFFICIAL_EVENTS = {ListingEventType.LISTED, ListingEventType.DELISTED}
EXIT_EVENTS = {ListingEventType.DELISTED, ListingEventType.MISSING}


def decision_time(t: date) -> datetime:
    return next_day_start(t, NEW_YORK)


@dataclass(frozen=True)
class InstrumentInput:
    """Tutto cio' che il database conosce di un titolo, con ogni versione e il suo
    ``known_at``: il filtro temporale lo fa il motore, non chi carica i dati."""

    instrument: str
    currency: str
    bars: tuple[PriceBar, ...]  # una sola fonte, tutte le versioni validate
    actions: tuple[CorporateAction, ...] = ()
    listing: tuple[ListingEvent, ...] = ()  # eventi di quotazione di questo titolo
    isin_country: str | None = None  # per le imposte sulle transazioni
    source_tier: SourceTier = SourceTier.THIRD_PARTY
    agreeing_sources: int = 1


@dataclass(frozen=True)
class FxPoint:
    day: date
    per_eur: float  # unita' di valuta per 1 EUR (cambio di riferimento BCE)
    known_at: datetime


@dataclass(frozen=True)
class BacktestData:
    instruments: dict[str, InstrumentInput]
    fx: dict[str, tuple[FxPoint, ...]] = field(default_factory=dict)
    # Tasso giornaliero sulla liquidita' in euro (data, tasso per seduta), opzionale.
    cash_rate: tuple[tuple[date, float], ...] = ()
    data_as_of: datetime = field(default_factory=lambda: datetime.now(NEW_YORK))

    def calendar(self, start: date, end: date) -> list[date]:
        days = {
            b.trade_date
            for inp in self.instruments.values()
            for b in inp.bars
            if start <= b.trade_date <= end and b.provenance.known_at <= self.data_as_of
        }
        return sorted(days)


def fx_rate(points: Sequence[FxPoint], day: date, as_of: datetime | None = None) -> float | None:
    """Ultimo cambio con data <= ``day`` (e noto a ``as_of`` se indicato)."""
    best: FxPoint | None = None
    for p in points:
        if p.day <= day and (as_of is None or p.known_at <= as_of):
            if (
                best is None
                or p.day > best.day
                or (p.day == best.day and p.known_at > best.known_at)
            ):
                best = p
    if best is None or (day - best.day).days > FX_MAX_LAG_DAYS:
        return None
    return best.per_eur


class MarketView:
    """Cio' che era noto alla decisione di T. Costruita dal motore con dati gia' filtrati."""

    def __init__(
        self,
        t: date,
        as_of: datetime,
        universe: tuple[str, ...],
        inputs: dict[str, InstrumentInput],
        fx: dict[str, tuple[FxPoint, ...]],
        deduced: frozenset[str],
    ):
        self.date = t
        self.as_of = as_of
        self.universe = universe
        self.deduced_from_prices = deduced  # titoli nell'universo senza eventi di quotazione
        self._inputs = inputs
        self._fx = fx
        self._series: dict[str, ReturnSeries | None] = {}
        self._fx_table: dict[str, tuple[list[date], list[float]]] = {}
        self.errors: dict[str, str] = {}

    def currency(self, instrument: str) -> str:
        return self._inputs[instrument].currency

    def bars(self, instrument: str) -> tuple[PriceBar, ...]:
        return self._inputs[instrument].bars

    def series(self, instrument: str) -> ReturnSeries | None:
        """Serie dei rendimenti as-of (ADR 0013) sulla finestra della vista; None se i dati
        non bastano, con il motivo in ``errors``."""
        if instrument not in self._series:
            inp = self._inputs[instrument]
            try:
                self._series[instrument] = build_return_series(
                    inp.bars,
                    inp.actions,
                    self.as_of,
                    source_tier=inp.source_tier,
                    agreeing_sources=inp.agreeing_sources,
                )
            except ValueError as e:
                self._series[instrument] = None
                self.errors[instrument] = str(e)
        return self._series[instrument]

    def eur_per_unit(self, currency: str) -> float | None:
        if currency == "EUR":
            return 1.0
        rate = fx_rate(self._fx.get(currency, ()), self.date, self.as_of)
        return 1 / rate if rate else None

    def eur_per_unit_on(self, currency: str, day: date) -> float | None:
        """Euro per unita' di valuta al cambio BCE di ``day`` (ultimo entro
        ``FX_MAX_LAG_DAYS``) noto alla decisione."""
        if currency == "EUR":
            return 1.0
        if currency not in self._fx_table:
            by_day: dict[date, float] = {}
            for p in sorted(self._fx.get(currency, ()), key=lambda p: (p.day, p.known_at)):
                if p.known_at <= self.as_of:
                    by_day[p.day] = p.per_eur
            days = sorted(by_day)
            self._fx_table[currency] = (days, [by_day[d] for d in days])
        days, vals = self._fx_table[currency]
        j = bisect_right(days, day)
        if not j or (day - days[j - 1]).days > FX_MAX_LAG_DAYS:
            return None
        return 1 / vals[j - 1]

    def adv_eur(self, instrument: str, days: int) -> float | None:
        """Controvalore medio scambiato nelle ultime ``days`` sedute, in euro."""
        vals = [
            float(b.close) * float(b.volume)
            for b in self._inputs[instrument].bars[-days:]
            if b.volume is not None and b.volume > 0
        ]
        if len(vals) < days // 2:
            return None
        k = self.eur_per_unit(self.currency(instrument))
        return sum(vals) / len(vals) * k if k else None


def drop_contradicted_exits(
    events: Sequence[ListingEvent], last_trade: date | None
) -> tuple[list[ListingEvent], list[ListingEvent]]:
    """Separa le uscite dal listino smentite dai prezzi: se il titolo ha ancora scambi oltre
    ``PRICE_UNIVERSE_WEEKDAYS`` giorni feriali dopo la data di uscita, l'evento riguardava
    un'altra classe di titoli (es. un modulo SEC 25 per obbligazioni scadute) e non vale
    per le azioni. Restituisce (eventi validi, eventi smentiti)."""
    kept: list[ListingEvent] = []
    dropped: list[ListingEvent] = []
    for e in events:
        if (
            e.event_type in EXIT_EVENTS
            and last_trade is not None
            and weekdays_between(e.event_date, last_trade + timedelta(days=1))
            > PRICE_UNIVERSE_WEEKDAYS
        ):
            dropped.append(e)
        else:
            kept.append(e)
    return kept, dropped


def _latest_versions(bars: Sequence[PriceBar]) -> list[PriceBar]:
    by_day: dict[date, PriceBar] = {}
    for b in sorted(bars, key=lambda b: (b.trade_date, b.provenance.known_at)):
        by_day[b.trade_date] = b
    return [by_day[d] for d in sorted(by_day)]


class ViewFactory:
    """Costruisce (e conserva) le viste per data: le configurazioni provate condividono le
    stesse viste, quindi gli stessi dati, e il costo di calcolo non si moltiplica."""

    def __init__(self, data: BacktestData, window_days: int, universe: Sequence[str]):
        self.data = data
        self.window_days = window_days
        self.universe = tuple(universe)
        self._views: dict[date, MarketView] = {}
        # Barre ordinate per data di negoziazione, per tagliare la finestra con bisect.
        self._sorted = {
            k: sorted(v.bars, key=lambda b: (b.trade_date, b.provenance.known_at))
            for k, v in data.instruments.items()
        }
        self._dates = {k: [b.trade_date for b in v] for k, v in self._sorted.items()}

    def view(self, t: date) -> MarketView:
        if t in self._views:
            return self._views[t]
        as_of = decision_time(t)
        start = t - timedelta(days=self.window_days)
        inputs: dict[str, InstrumentInput] = {}
        active: list[str] = []
        deduced: set[str] = set()
        for inst in self.universe:
            inp = self.data.instruments.get(inst)
            if inp is None:
                continue
            bars_sorted = self._sorted[inst]
            dates = self._dates[inst]
            lo = bisect_right(dates, start - timedelta(days=1))
            hi = bisect_right(dates, t)
            known = [b for b in bars_sorted[lo:hi] if b.provenance.known_at <= as_of]
            last_known = next(
                (
                    b.trade_date
                    for b in reversed(bars_sorted[:hi])
                    if b.provenance.known_at <= as_of
                ),
                None,
            )
            events, _ = drop_contradicted_exits(
                [e for e in inp.listing if e.provenance.known_at <= as_of], last_known
            )
            if events:
                # eventi gia' riferiti a questo titolo: basta una coppia attiva
                is_active = bool(universe_as_of(events, as_of))
            else:
                last = max((b.trade_date for b in known), default=None)
                is_active = last is not None and (
                    weekdays_between(last, t + timedelta(days=1)) <= PRICE_UNIVERSE_WEEKDAYS
                )
                if is_active:
                    deduced.add(inst)
            if not is_active or not known:
                continue
            active.append(inst)
            inputs[inst] = InstrumentInput(
                instrument=inst,
                currency=inp.currency,
                bars=tuple(_latest_versions(known)),
                actions=tuple(a for a in inp.actions if a.provenance.known_at <= as_of),
                listing=tuple(events),
                isin_country=inp.isin_country,
                source_tier=inp.source_tier,
                agreeing_sources=inp.agreeing_sources,
            )
        fx = {
            c: tuple(p for p in pts if p.known_at <= as_of and p.day <= t)
            for c, pts in self.data.fx.items()
        }
        view = MarketView(t, as_of, tuple(active), inputs, fx, frozenset(deduced))
        self._views[t] = view
        return view
