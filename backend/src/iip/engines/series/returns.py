"""Rendimenti giornalieri calcolati dagli eventi, con i soli dati noti a una data.

Formula (docs/METHODOLOGY-quant.md, convenzione CRSP: il dividendo si reinveste alla
chiusura del giorno di stacco):

    rendimento totale   r_t = s_t * (P_t + D_t) / P_(t-1) - 1
    rendimento di prezzo     = s_t * P_t / P_(t-1) - 1

P = chiusura grezza, s = rapporto degli split con data di stacco tra le due sedute
(2 = due azioni per una), D = dividendo per azione nella stessa finestra.

Perche' non usare prezzi gia' rettificati: una serie rettificata scaricata oggi contiene
gli split e i dividendi successivi alla data del backtest (look-ahead). Qui i livelli
rettificati si ricostruiscono a ritroso dai rendimenti, per ogni data as-of.

Regole:
- si usano solo barre ed eventi con ``known_at`` <= as_of, della stessa fonte delle barre;
- prezzi a rettifica sconosciuta rifiutati; una sola fonte, un solo titolo, una sola valuta;
- nessun riempimento dei giorni mancanti: oltre ``MAX_HOLIDAY_WEEKDAYS`` giorni feriali
  saltati il rendimento resta nel livello ma e' escluso dalle statistiche (buco dichiarato);
- un dividendo in una valuta diversa da quella del prezzo non viene sommato: e' segnalato.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from datetime import date, datetime, timedelta
from enum import StrEnum

import numpy as np
from pydantic import BaseModel, ConfigDict

from iip.core.provenance import Nature, SourceTier
from iip.dal.models import CorporateAction, CorporateActionKind, PriceAdjustment, PriceBar
from iip.dal.quality import quality_score

# Giorni feriali consecutivi senza seduta considerati festivita' (es. Venerdi' Santo e
# Lunedi' dell'Angelo). Oltre, il rendimento copre un buco e resta fuori dalle statistiche.
MAX_HOLIDAY_WEEKDAYS = 2
# Variazione giornaliera (in valore assoluto) da cui il giorno viene segnalato (non escluso: la
# validazione dei prezzi lo ha gia' accettato).
LARGE_MOVE = 0.5
# Copertura attesa: circa 9 giorni feriali di borsa chiusa l'anno (3,5%).
EXPECTED_COVERAGE = 0.95
# Oltre questo numero di giorni feriali senza prezzi rispetto alla data as-of la serie e'
# considerata non aggiornata.
STALE_WEEKDAYS = 5
ADJUSTMENT_FACTOR = {
    PriceAdjustment.RAW: 1.0,
    PriceAdjustment.SPLIT: 0.9,  # livelli scaricati dopo: contengono split successivi
    PriceAdjustment.SPLIT_DIVIDEND: 0.85,  # dividendi non separabili dal prezzo
}


class ReturnKind(StrEnum):
    TOTAL = "total"  # split e dividendi
    PRICE = "price"  # solo split: e' la serie dell'analisi tecnica


class DayPoint(BaseModel):
    model_config = ConfigDict(frozen=True)

    trade_date: date
    close: float  # come fornita dalla fonte
    price_return: float | None  # None il primo giorno o se la fonte non lo consente
    total_return: float | None
    split: float | None = None  # rapporto applicato in questo giorno
    dividend: float | None = None  # dividendo per azione applicato in questo giorno
    missing_weekdays: int = 0  # giorni feriali senza seduta prima di questo
    excluded: str | None = None  # perche' il rendimento non entra nelle statistiche
    flag: str | None = None  # segnalazione che non esclude


class Gap(BaseModel):
    model_config = ConfigDict(frozen=True)

    after: date
    before: date
    missing_weekdays: int


class SeriesQuality(BaseModel):
    """Qualita' della serie da 0 a 1 e i fattori che la compongono, con i motivi."""

    model_config = ConfigDict(frozen=True)

    score: float
    coverage: float  # sedute disponibili / giorni feriali tra prima e ultima seduta
    factors: dict[str, float]
    reasons: tuple[str, ...]


class ReturnSeries(BaseModel):
    model_config = ConfigDict(frozen=True)

    instrument: str
    source_id: str
    currency: str
    adjustment: PriceAdjustment
    as_of: datetime
    points: tuple[DayPoint, ...]
    gaps: tuple[Gap, ...]
    warnings: tuple[str, ...]
    quality: SeriesQuality

    @property
    def start(self) -> date:
        return self.points[0].trade_date

    @property
    def end(self) -> date:
        return self.points[-1].trade_date

    def returns(self, kind: ReturnKind = ReturnKind.TOTAL) -> list[tuple[date, float]]:
        """Rendimenti utilizzabili per le statistiche (esclusi buchi e primo giorno)."""
        out = []
        for p in self.points:
            r = p.total_return if kind is ReturnKind.TOTAL else p.price_return
            if r is not None and p.excluded is None:
                out.append((p.trade_date, r))
        return out

    def levels(self, kind: ReturnKind = ReturnKind.TOTAL) -> list[tuple[date, float]]:
        """Livelli rettificati: l'ultimo coincide con l'ultima chiusura, i precedenti si
        ottengono a ritroso dai rendimenti. Calcolati con i soli eventi noti a ``as_of``.
        I buchi non interrompono il livello (il rendimento sul buco e' comunque corretto)."""
        if not self.points:
            return []
        level = self.points[-1].close
        out = [(self.points[-1].trade_date, level)]
        for cur, prev in zip(self.points[:0:-1], self.points[-2::-1], strict=True):
            r = cur.total_return if kind is ReturnKind.TOTAL else cur.price_return
            if r is None:
                raise ValueError(f"livelli {kind.value} non disponibili per questa fonte")
            level = level / (1 + r)
            out.append((prev.trade_date, level))
        out.reverse()
        return out


def weekdays_between(a: date, b: date) -> int:
    """Giorni feriali (lun-ven) strettamente compresi tra a e b."""
    if b <= a:
        return 0
    return int(np.busday_count(a + timedelta(days=1), b))


def _known(items: Iterable[PriceBar] | Iterable[CorporateAction], as_of: datetime) -> list:  # type: ignore[type-arg]
    return [x for x in items if x.provenance.known_at <= as_of]


def _dedupe(bars: list[PriceBar]) -> list[PriceBar]:
    by_day: dict[date, PriceBar] = {}
    for b in sorted(bars, key=lambda b: (b.trade_date, b.provenance.known_at)):
        by_day[b.trade_date] = b  # vince l'ultima versione nota
    return [by_day[d] for d in sorted(by_day)]


def build_return_series(
    bars: Sequence[PriceBar],
    actions: Sequence[CorporateAction],
    as_of: datetime,
    *,
    source_tier: SourceTier = SourceTier.THIRD_PARTY,
    agreeing_sources: int = 1,
) -> ReturnSeries:
    """Serie dei rendimenti di un titolo da una fonte, con i soli dati noti a ``as_of``."""
    if as_of.tzinfo is None:
        raise ValueError("as_of deve avere un fuso orario")
    known: list[PriceBar] = _known(bars, as_of)
    if not known:
        raise ValueError("nessun prezzo noto alla data")
    for attr, what in (("instrument", "titoli"), ("currency", "valute")):
        values = {getattr(b, attr) for b in known}
        if len(values) > 1:
            raise ValueError(f"{what} diversi nella stessa serie: {sorted(values)}")
    sources = {b.provenance.source_id for b in known}
    if len(sources) > 1:
        raise ValueError(f"fonti diverse nella stessa serie: {sorted(sources)}")
    kinds = {b.adjustment for b in known}
    if len(kinds) > 1:
        raise ValueError(f"rettifiche diverse nella stessa serie: {sorted(kinds)}")
    kind = kinds.pop()
    if kind is PriceAdjustment.UNKNOWN:
        raise ValueError("rettifica dei prezzi sconosciuta: verificare la fonte")
    source = sources.pop()
    ordered = _dedupe(known)
    currency = ordered[0].currency
    warnings: list[str] = []

    acts: list[CorporateAction] = [
        a
        for a in _known(actions, as_of)
        if a.provenance.source_id == source and a.instrument == ordered[0].instrument
    ]
    splits = sorted(
        (a for a in acts if a.kind is CorporateActionKind.SPLIT and a.value > 0),
        key=lambda a: a.ex_date,
    )
    divs = []
    for a in sorted(acts, key=lambda a: a.ex_date):
        if a.kind is not CorporateActionKind.CASH_DIVIDEND or a.value <= 0:
            continue
        if a.currency is not None and a.currency != currency:
            warnings.append(
                f"dividendo del {a.ex_date} in {a.currency}, prezzo in {currency}: non sommato"
            )
            continue
        divs.append(a)
    if kind is PriceAdjustment.SPLIT_DIVIDEND:
        warnings.append("prezzi gia' rettificati per i dividendi: rendimento di prezzo assente")
    elif kind is PriceAdjustment.SPLIT:
        warnings.append(
            "prezzi gia' rettificati per gli split dalla fonte: i livelli possono contenere "
            "split successivi alla data; i rendimenti restano corretti"
        )

    points: list[DayPoint] = []
    gaps: list[Gap] = []
    prev: PriceBar | None = None
    for b in ordered:
        close = float(b.close)
        if prev is None:
            points.append(
                DayPoint(
                    trade_date=b.trade_date,
                    close=close,
                    price_return=None,
                    total_return=None,
                    excluded="primo giorno",
                )
            )
            prev = b
            continue
        window = (prev.trade_date, b.trade_date)
        s = 1.0
        if kind is PriceAdjustment.RAW:
            for a in splits:
                if window[0] < a.ex_date <= window[1]:
                    s *= float(a.value)
        d = sum(float(a.value) for a in divs if window[0] < a.ex_date <= window[1])
        p0 = float(prev.close)
        if p0 <= 0 or close <= 0:
            raise ValueError(f"prezzo non positivo vicino al {b.trade_date}")
        if kind is PriceAdjustment.SPLIT_DIVIDEND:
            price_r, total_r = None, close / p0 - 1
        else:
            price_r = s * close / p0 - 1
            total_r = s * (close + d) / p0 - 1
        missing = weekdays_between(prev.trade_date, b.trade_date)
        excluded = None
        if missing > MAX_HOLIDAY_WEEKDAYS:
            excluded = f"buco di {missing} giorni feriali senza prezzi"
            gaps.append(Gap(after=prev.trade_date, before=b.trade_date, missing_weekdays=missing))
        ref = total_r if price_r is None else price_r
        flag = f"variazione di {ref:+.1%} in una seduta" if abs(ref) >= LARGE_MOVE else None
        points.append(
            DayPoint(
                trade_date=b.trade_date,
                close=close,
                price_return=price_r,
                total_return=total_r,
                split=s if s != 1.0 else None,
                dividend=d or None,
                missing_weekdays=missing,
                excluded=excluded,
                flag=flag,
            )
        )
        prev = b

    quality = _quality(points, gaps, kind, as_of, source_tier, agreeing_sources)
    return ReturnSeries(
        instrument=ordered[0].instrument,
        source_id=source,
        currency=currency,
        adjustment=kind,
        as_of=as_of,
        points=tuple(points),
        gaps=tuple(gaps),
        warnings=tuple(warnings),
        quality=quality,
    )


def _quality(
    points: list[DayPoint],
    gaps: list[Gap],
    kind: PriceAdjustment,
    as_of: datetime,
    tier: SourceTier,
    agreeing_sources: int,
) -> SeriesQuality:
    first, last = points[0].trade_date, points[-1].trade_date
    expected = weekdays_between(first - timedelta(days=1), last + timedelta(days=1))
    coverage = len(points) / expected if expected else 1.0
    reasons: list[str] = []
    factors = {
        "fonte": quality_score(Nature.OBSERVED, tier, agreeing_sources, 0.0, False),
        "copertura": min(1.0, coverage / EXPECTED_COVERAGE),
        "rettifica": ADJUSTMENT_FACTOR[kind],
    }
    if factors["copertura"] < 1:
        reasons.append(f"copertura {coverage:.1%} dei giorni feriali")
    if kind is not PriceAdjustment.RAW:
        reasons.append(f"prezzi forniti gia' rettificati ({kind.value})")
    returns = max(len(points) - 1, 1)
    excluded = sum(1 for p in points[1:] if p.excluded)
    factors["buchi"] = 1 - excluded / returns
    if gaps:
        reasons.append(f"{len(gaps)} buchi oltre {MAX_HOLIDAY_WEEKDAYS} giorni feriali")
    behind = weekdays_between(last, as_of.date() + timedelta(days=1))
    factors["aggiornamento"] = 1.0 if behind <= STALE_WEEKDAYS else 0.8
    if behind > STALE_WEEKDAYS:
        reasons.append(f"ultimo prezzo del {last}, {behind} giorni feriali prima della data")
    if agreeing_sources <= 1:
        reasons.append(
            "prezzi da una sola fonte" if agreeing_sources == 1 else "fonti in disaccordo"
        )
    score = 1.0
    for v in factors.values():
        score *= v
    return SeriesQuality(
        score=round(min(max(score, 0.0), 1.0), 4),
        coverage=round(coverage, 4),
        factors={k: round(v, 4) for k, v in factors.items()},
        reasons=tuple(reasons),
    )


def to_eur(
    series: ReturnSeries,
    eur_rates: Sequence[tuple[date, float]],
    kind: ReturnKind = ReturnKind.TOTAL,
    max_lag_days: int = 5,
) -> tuple[list[tuple[date, float]], list[str]]:
    """Rendimenti in euro: (1 + r) * X_(t-1) / X_t - 1, con X = unita' di valuta per 1 EUR
    (cambio di riferimento BCE) e t-1 la seduta precedente. Si usa l'ultimo cambio
    pubblicato entro ciascuna seduta; se manca da piu' di ``max_lag_days`` giorni il
    rendimento e' escluso e segnalato."""
    if series.currency == "EUR":
        return series.returns(kind), []
    rates = sorted(eur_rates)
    days = np.array([d for d, _ in rates], dtype="datetime64[D]")

    def rate_at(d: date) -> float | None:
        i = int(np.searchsorted(days, np.datetime64(d), "right"))
        if i == 0:
            return None
        rd, rv = rates[i - 1]
        return rv if (d - rd).days <= max_lag_days else None

    out: list[tuple[date, float]] = []
    skipped = 0
    for prev, cur in zip(series.points, series.points[1:], strict=False):
        r = cur.total_return if kind is ReturnKind.TOTAL else cur.price_return
        if r is None or cur.excluded is not None:
            continue
        x0, x1 = rate_at(prev.trade_date), rate_at(cur.trade_date)
        if x0 is None or x1 is None:
            skipped += 1
            continue
        out.append((cur.trade_date, (1 + r) * x0 / x1 - 1))
    warnings = []
    if skipped:
        warnings.append(f"{skipped} rendimenti esclusi per cambio EUR/{series.currency} mancante")
    return out, warnings


class Ohlcv(BaseModel):
    """Prezzi giornalieri rettificati per gli split (scala dell'ultima seduta), per l'analisi
    tecnica. Valori mancanti della fonte restano None; il volume e' moltiplicato per lo
    stesso rapporto con cui il prezzo e' diviso, cosi' il controvalore non cambia."""

    model_config = ConfigDict(frozen=True)

    dates: tuple[date, ...]
    open: tuple[float | None, ...]
    high: tuple[float | None, ...]
    low: tuple[float | None, ...]
    close: tuple[float, ...]
    volume: tuple[float | None, ...]
    basis: ReturnKind  # PRICE di norma; TOTAL se la fonte da' solo prezzi con dividendi


def adjusted_ohlcv(series: ReturnSeries, bars: Sequence[PriceBar]) -> Ohlcv:
    """Applica a apertura, massimo, minimo e volume lo stesso fattore della chiusura."""
    basis = (
        ReturnKind.TOTAL
        if series.adjustment is PriceAdjustment.SPLIT_DIVIDEND
        else ReturnKind.PRICE
    )
    levels = dict(series.levels(basis))
    by_day = {
        b.trade_date: b
        for b in sorted(bars, key=lambda b: b.provenance.known_at)
        if b.provenance.source_id == series.source_id and b.provenance.known_at <= series.as_of
    }
    out: dict[str, list[float | None]] = {k: [] for k in ("open", "high", "low", "volume")}
    closes: list[float] = []
    dates: list[date] = []
    for p in series.points:
        b = by_day.get(p.trade_date)
        level = levels[p.trade_date]
        factor = level / p.close
        dates.append(p.trade_date)
        closes.append(level)
        for k in ("open", "high", "low"):
            v = getattr(b, k) if b is not None else None
            out[k].append(float(v) * factor if v is not None else None)
        vol = b.volume if b is not None else None
        out["volume"].append(float(vol) / factor if vol is not None else None)
    return Ohlcv(
        dates=tuple(dates),
        open=tuple(out["open"]),
        high=tuple(out["high"]),
        low=tuple(out["low"]),
        close=tuple(closes),
        volume=tuple(out["volume"]),
        basis=basis,
    )
