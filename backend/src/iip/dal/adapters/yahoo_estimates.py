"""Stime degli analisti da Yahoo Finance (yfinance): consenso su utile per azione e ricavi,
prezzi obiettivo (ADR 0040).

Sono **stime di terzi, non verificate**: fonte non ufficiale, metodologia e numero di
analisti dichiarati da Yahoo e non controllabili. Si salvano con natura ``estimate`` sotto il
soggetto ``EST:<titolo>``, separate dai bilanci ufficiali, e nessun motore di calcolo le usa:
servono solo come confronto (es. con la crescita implicita nel prezzo del DCF inverso).

Periodi: Yahoo indica l'esercizio o il trimestre in corso e il successivo (``0y``, ``+1y``,
``0q``, ``+1q``) con la data di fine; l'inizio si ricava come fine meno 12 o 3 mesi.
I prezzi obiettivo sono un'istantanea alla data dello scarico, nella valuta di quotazione
del simbolo Yahoo del titolo.
"""

from __future__ import annotations

import calendar
from collections.abc import Callable
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any

from iip.core.periods import Period, PeriodType, classify_duration
from iip.core.provenance import Nature, Provenance
from iip.core.units import ISO_4217, Unit, UnitKind
from iip.dal.adapters.common import Clock, utcnow
from iip.dal.adapters.yahoo import INFO
from iip.dal.contracts import ProviderError
from iip.dal.models import Fact, FetchResult, Quarantined

SUBJECT_PREFIX = "EST:"
PERIODS = {"0q": 3, "+1q": 3, "0y": 12, "+1y": 12}
# blocco di Yahoo -> (prefisso della grandezza, chiave della valuta)
BLOCKS = {
    "earningsEstimate": ("consensus:eps", "earningsCurrency"),
    "revenueEstimate": ("consensus:revenue", "revenueCurrency"),
}
STATS = ("avg", "low", "high")
TARGETS = ("mean", "median", "low", "high")
METRICS = sorted(
    [f"{p}_{s}" for p, _ in BLOCKS.values() for s in (*STATS, "analysts")]
    + [f"consensus:target_{k}" for k in TARGETS]
)

# simbolo -> (modulo 'earningsTrend' di Yahoo, prezzi obiettivo)
EstimatesFn = Callable[[str], tuple[dict[str, Any], dict[str, Any]]]


def _yfinance_estimates(symbol: str) -> tuple[dict[str, Any], dict[str, Any]]:
    try:
        import yfinance as yf  # noqa: PLC0415 - dipendenza opzionale
    except ImportError as exc:  # pragma: no cover
        raise ProviderError("yfinance non installato: pip install -e '.[unofficial]'") from exc
    t = yf.Ticker(symbol)
    try:
        # La tabella pubblica di yfinance scarta la data di fine del periodo: serve il modulo
        # grezzo. Metodo interno: se cambia, il job fallisce e il controllo di salute lo dice.
        trend = t._analysis._fetch_earnings_trend(None)  # noqa: SLF001
        targets = t.get_analyst_price_targets()
    except Exception as exc:  # noqa: BLE001 - libreria non ufficiale, errori di ogni tipo
        raise ProviderError(f"yfinance {symbol}: stime non disponibili ({exc})") from None
    return dict(trend or {}), dict(targets or {})


def months_before(end: date, months: int) -> date:
    """Primo giorno di un periodo di ``months`` mesi che finisce il giorno ``end``."""
    after = end + timedelta(days=1)
    month = after.month - months
    year = after.year
    while month < 1:
        month += 12
        year -= 1
    return date(year, month, min(after.day, calendar.monthrange(year, month)[1]))


def _raw(v: Any) -> Decimal | None:
    if isinstance(v, dict):
        v = v.get("raw")
    if v is None or isinstance(v, bool):
        return None
    try:
        d = Decimal(str(v))
    except InvalidOperation:
        return None
    return d if d.is_finite() else None


def parse_estimates(
    instrument: str,
    quote_currency: str,
    trend: dict[str, Any],
    targets: dict[str, Any],
    today: date,
    clock: Clock = utcnow,
) -> FetchResult:
    now = clock()
    out = FetchResult()
    subject = SUBJECT_PREFIX + instrument

    def prov(ref: str) -> Provenance:
        return Provenance(
            source_id=INFO.source_id,
            source_ref=ref,
            nature=Nature.ESTIMATE,
            known_at=now,
            retrieved_at=now,
        )

    def reject(entity: str, reason: str, payload: dict[str, Any]) -> None:
        out.quarantined.append(
            Quarantined(
                source_id=INFO.source_id,
                entity=f"{subject}:{entity}",
                reason=reason,
                payload=payload,
                detected_at=now,
            )
        )

    for item in trend.get("trend", []) or []:
        code = item.get("period")
        if code not in PERIODS:
            continue  # crescita a 5 anni e simili: nessuna data di fine
        try:
            end = date.fromisoformat(str(item.get("endDate")))
        except ValueError:
            reject(
                str(code),
                "data di fine del periodo assente o non valida",
                {"item": str(item)[:500]},
            )
            continue
        start = months_before(end, PERIODS[code])
        ptype = classify_duration(start, end)
        if ptype not in (PeriodType.QUARTER, PeriodType.YEAR):
            reject(str(code), f"durata del periodo inattesa ({ptype})", {"end": end.isoformat()})
            continue
        period = Period(type=ptype, start=start, end=end)
        for block, (prefix, ccy_key) in BLOCKS.items():
            data = item.get(block) or {}
            if not data:
                continue
            ccy = data.get(ccy_key) or quote_currency
            if isinstance(ccy, dict):
                ccy = ccy.get("raw") or quote_currency
            ccy = str(ccy).upper()
            if ccy not in ISO_4217:
                reject(f"{code}:{block}", f"valuta sconosciuta {ccy!r}", {"data": str(data)[:500]})
                continue
            kind = UnitKind.MONEY_PER_SHARE if prefix.endswith("eps") else UnitKind.MONEY
            unit = Unit(
                kind=kind,
                currency=ccy,
                label=f"{ccy}/azione" if kind is UnitKind.MONEY_PER_SHARE else ccy,
            )
            ref = f"Yahoo earningsTrend {code} fine {end.isoformat()}"
            values = {s: _raw(data.get(s)) for s in STATS}
            low, high = values["low"], values["high"]
            if low is not None and high is not None and low > high:
                reject(
                    f"{code}:{block}",
                    "stima minima superiore alla massima",
                    {"data": str(data)[:500]},
                )
                continue
            for s, v in values.items():
                if v is not None:
                    out.facts.append(
                        Fact(
                            subject=subject,
                            metric=f"{prefix}_{s}",
                            value=v,
                            unit=unit,
                            period=period,
                            provenance=prov(ref),
                        )
                    )
            n = _raw(data.get("numberOfAnalysts"))
            if n is not None and n > 0:
                out.facts.append(
                    Fact(
                        subject=subject,
                        metric=f"{prefix}_analysts",
                        value=n,
                        unit=Unit(kind=UnitKind.OTHER, label="analisti"),
                        period=period,
                        provenance=prov(ref),
                    )
                )

    snapshot = Period(type=PeriodType.INSTANT, end=today)
    price_unit = Unit(
        kind=UnitKind.MONEY_PER_SHARE, currency=quote_currency, label=f"{quote_currency}/azione"
    )
    tvals = {k: _raw(targets.get(k)) for k in TARGETS}
    if any(v is not None and v <= 0 for v in tvals.values()):
        reject("target", "prezzo obiettivo non positivo", {k: str(v) for k, v in targets.items()})
    else:
        for k, v in tvals.items():
            if v is not None:
                out.facts.append(
                    Fact(
                        subject=subject,
                        metric=f"consensus:target_{k}",
                        value=v,
                        unit=price_unit,
                        period=snapshot,
                        provenance=prov("Yahoo financialData target*"),
                    )
                )
    return out


class YahooEstimatesAdapter:
    def __init__(self, fn: EstimatesFn | None = None, clock: Clock = utcnow):
        self._fn = fn or _yfinance_estimates
        self._clock = clock

    def estimates(
        self, symbol: str, instrument: str, quote_currency: str, today: date
    ) -> FetchResult:
        trend, targets = self._fn(symbol)
        return parse_estimates(instrument, quote_currency, trend, targets, today, self._clock)


def changed_only(new: list[Fact], stored: list[Fact]) -> list[Fact]:
    """Tiene solo le stime nuove o cambiate rispetto all'ultima versione salvata, cosi' lo
    storico registra le revisioni del consenso senza copie identiche ogni giorno. I prezzi
    obiettivo (istantanee datate) si confrontano con l'istantanea piu' recente."""

    def key(f: Fact) -> tuple[object, ...]:
        if f.period.type is PeriodType.INSTANT:
            return (f.metric, "istantanea", f.unit.label)
        return (f.metric, f.period, f.unit.label)

    last: dict[tuple[object, ...], tuple[date, Decimal]] = {}
    for f in stored:
        k = key(f)
        if k not in last or f.period.end >= last[k][0]:
            last[k] = (f.period.end, f.value)
    return [f for f in new if key(f) not in last or last[key(f)][1] != f.value]


__all__ = [
    "METRICS",
    "SUBJECT_PREFIX",
    "YahooEstimatesAdapter",
    "changed_only",
    "months_before",
    "parse_estimates",
]
