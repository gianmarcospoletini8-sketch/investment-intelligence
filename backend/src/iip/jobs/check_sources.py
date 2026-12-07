"""Verifica delle fonti reali, da lanciare al primo avvio sul computer personale.

Fa una richiesta piccola a ogni fonte configurata e riporta: raggiungibile o no, formato
come previsto o no, quante righe. Per Stooq deduce anche il tipo di rettifica dei prezzi
confrontandolo con Tiingo, che fornisce sia il prezzo grezzo sia quello rettificato.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from iip.config import Settings
from iip.dal.adapters import (
    ecb_fx,
    ecb_yc,
    eodhd,
    esef,
    esma_firds,
    fred,
    sec_edgar,
    sec_listings,
    stooq,
    tiingo,
    yahoo,
)
from iip.dal.contracts import ProviderError
from iip.dal.http import SourceClient
from iip.dal.models import PriceAdjustment

TOLERANCE = Decimal("0.001")


@dataclass
class CheckResult:
    source: str
    ok: bool
    detail: str
    # Fonte disattivata di proposito: non e' un errore e non cambia l'esito del comando.
    skipped: bool = False

    @property
    def label(self) -> str:
        return "-- " if self.skipped else ("OK " if self.ok else "ERR")


STOOQ_UNAVAILABLE = (
    "non disponibile: dal 2026 Stooq accetta solo browser (controllo anti-robot); "
    "i prezzi arrivano da Yahoo e Tiingo"
)


def infer_adjustment(
    candidate: dict[date, Decimal],
    raw: dict[date, Decimal],
    adjusted: dict[date, Decimal],
    min_share: float = 0.95,
) -> PriceAdjustment:
    """Confronta le chiusure di una fonte con quelle grezze e rettificate (split e dividendi)
    di un riferimento. Servono giorni in cui grezzo e rettificato differiscono, cioe' una
    serie che attraversa almeno un dividendo; altrimenti il risultato resta UNKNOWN."""

    def share(ref: dict[date, Decimal]) -> float:
        days = [d for d in candidate if d in ref and raw.get(d) != adjusted.get(d)]
        if not days:
            return 0.0
        hits = sum(abs(candidate[d] / ref[d] - 1) <= TOLERANCE for d in days)
        return hits / len(days)

    if share(raw) >= min_share:
        return PriceAdjustment.RAW
    if share(adjusted) >= min_share:
        return PriceAdjustment.SPLIT_DIVIDEND
    return PriceAdjustment.UNKNOWN


def _check(name: str, fn: Callable[[], str]) -> CheckResult:
    try:
        return CheckResult(name, True, fn())
    except (ProviderError, ValueError, KeyError) as exc:
        return CheckResult(name, False, str(exc))


def check_all(settings: Settings, today: date) -> list[CheckResult]:
    week_ago = today - timedelta(days=10)
    ua = settings.sec_user_agent

    def ecb() -> str:
        n = len(ecb_fx.EcbFxAdapter().rates("USD", week_ago, today).facts)
        return f"{n} cambi EUR/USD"

    def yc() -> str:
        n = len(ecb_yc.EcbYieldCurveAdapter().spot_rates("10Y", week_ago, today).facts)
        return f"{n} tassi a 10 anni della curva AAA nell'ultima settimana"

    def sec() -> str:
        n = len(sec_edgar.SecEdgarAdapter(ua).company_facts("320193").facts)
        return f"{n} fatti (CIK 320193)"

    def secl() -> str:
        n = len(sec_listings.SecListingsAdapter(ua).current_snapshot()[0])
        return f"{n} titoli quotati"

    def fr() -> str:
        res = fred.FredAdapter(settings.fred_api_key).series("GDP", vintages=False)
        return f"{len(res.facts)} osservazioni GDP"

    def firds() -> str:
        n = len(esma_firds.FirdsAdapter().list_files(today - timedelta(days=1)))
        return f"{n} file pubblicati ieri"

    def yf() -> str:
        n = len(yahoo.YahooAdapter().daily_bars("AAPL", week_ago, today).bars)
        return f"{n} barre AAPL"

    def ti() -> str:
        adapter = tiingo.TiingoAdapter(settings.tiingo_token)
        return f"{len(adapter.daily_bars('AAPL', week_ago, today).bars)} barre AAPL"

    def eo() -> str:
        adapter = eodhd.EodhdAdapter(settings.eodhd_api_key)
        return f"{len(adapter.daily_bars('SAP.XETRA', week_ago, today).bars)} barre SAP.XETRA"

    out = [_check("ecb_exr", ecb), _check("ecb_yc", yc)]
    if "@" in ua:
        out += [_check("sec_edgar", sec), _check("sec_listings", secl)]
    else:
        out.append(CheckResult("sec", False, "IIP_SEC_USER_AGENT senza contatto email"))
    if settings.fred_api_key:
        out.append(_check("fred", fr))
    else:
        out.append(CheckResult("fred", False, "IIP_FRED_API_KEY mancante"))
    out += [_check("esma_firds", firds), _check("xbrl_filings", _esef_probe)]
    out.append(_check("yfinance", yf))
    if settings.tiingo_token:
        out.append(_check("tiingo", ti))
    else:
        out.append(CheckResult("tiingo", False, "IIP_TIINGO_TOKEN mancante"))
    if settings.eodhd_api_key:
        out.append(_check("eodhd", eo))
    else:
        out.append(CheckResult("eodhd", False, "IIP_EODHD_API_KEY mancante"))
    if settings.stooq_api_key:
        out.append(_check("stooq", lambda: _stooq_probe(settings, today)))
    else:
        out.append(CheckResult("stooq", True, STOOQ_UNAVAILABLE, skipped=True))
    return out


def _esef_probe() -> str:
    client = SourceClient(esef.INFO.source_id, esef.INFO.max_requests_per_second)
    data: dict[str, Any] = client.get(f"{esef.BASE}/api/filings", params={"page[size]": "1"}).json()
    attrs = sorted((data.get("data") or [{}])[0].get("attributes", {}))
    return f"attributi dell'indice: {', '.join(attrs)}"


def _stooq_probe(settings: Settings, today: date) -> str:
    start = today - timedelta(days=400)
    st = stooq.StooqAdapter(settings.stooq_api_key, settings.stooq_key_param)
    bars = st.daily_bars("aapl.us", start, today, instrument="AAPL").bars
    detail = f"{len(bars)} barre aapl.us"
    if not settings.tiingo_token:
        return detail + "; rettifica non verificabile senza Tiingo"
    client = SourceClient(
        tiingo.INFO.source_id, 1.0, headers={"Authorization": f"Token {settings.tiingo_token}"}
    )
    rows = client.get(
        tiingo.URL.format(ticker="aapl"),
        params={"startDate": start.isoformat(), "endDate": today.isoformat()},
    ).json()
    raw = {date.fromisoformat(r["date"][:10]): Decimal(str(r["close"])) for r in rows}
    adj = {date.fromisoformat(r["date"][:10]): Decimal(str(r["adjClose"])) for r in rows}
    verdict = infer_adjustment({b.trade_date: b.close for b in bars}, raw, adj)
    return f"{detail}; rettifica dedotta: {verdict.value} (impostare IIP_STOOQ_ADJUSTMENT)"
