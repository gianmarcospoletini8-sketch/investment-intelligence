"""Dividendo netto reale dei titoli e degli ETF della watchlist (ADR 0046)."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from iip.analysis.series import load_series
from iip.config import Settings
from iip.core.watchlist import Watchlist
from iip.db.repository import Repository
from iip.engines.tax.dividends import (
    ITALIAN_RATE,
    RULES_VERSION,
    WITHHOLDING,
    country_of,
    net_dividend,
)

NOTE = (
    "Dividendi pagati negli ultimi 12 mesi (per azione, nella valuta del titolo) e prezzo "
    "di oggi: rendimento passato, non una previsione. Netto = lordo meno ritenuta estera "
    "meno 26% italiano sul resto. Per gli ETF a distribuzione le ritenute sui dividendi "
    "delle societa' sono gia' dentro il fondo: in Italia resta il 26%. Non e' consulenza "
    "fiscale: verificare con la banca."
)


def dividend_table(
    repo: Repository, wl: Watchlist, settings: Settings, as_of: datetime
) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    since = as_of.date() - timedelta(days=365)
    for item in wl.instruments:
        try:
            series, _ = load_series(repo, item.id, list(item.sources), as_of, 2)
        except ValueError:
            continue
        if not series.points:
            continue
        paid = [p for p in series.points if p.dividend and p.trade_date > since]
        gross = sum(p.dividend or 0.0 for p in paid)
        price = series.points[-1].close
        is_stock = bool(item.subject)
        if gross <= 0 or price <= 0:
            continue
        country = (
            country_of(item.isin, item.currency, (item.subject or "").startswith("CIK"))
            if is_stock
            else "IT"  # fondo: le ritenute sono dentro; resta solo il 26% italiano
        )
        nd = net_dividend(gross, country, settings.tax_w8ben)
        rows.append(
            {
                "id": item.id,
                "tipo": "titolo" if is_stock else "ETF",
                "paese": country if is_stock else None,
                "valuta": item.currency,
                "dividendi_12_mesi": gross,
                "pagamenti": len(paid),
                "prezzo": price,
                "rendimento_lordo": gross / price,
                "rendimento_netto": nd.net / price,
                "rendimento_netto_con_rimborso": nd.net_if_recovered / price,
                "ritenuta_estera": nd.foreign_withheld / gross,
                "imposta_italiana": nd.italian_tax / gross,
                "aliquota_effettiva": nd.effective_rate,
                "aliquota_effettiva_con_rimborso": nd.effective_rate_if_recovered,
                "recuperabile_per_azione": nd.recoverable,
                "nota": nd.note if is_stock else "ETF: ritenute gia' dentro il fondo",
            }
        )
    rows.sort(key=lambda r: r["rendimento_netto"], reverse=True)
    return {
        "titoli": rows,
        "ritenute": [w.model_dump() for w in WITHHOLDING.values()],
        "aliquota_italiana": ITALIAN_RATE,
        "w8ben": settings.tax_w8ben,
        "versione_regole": RULES_VERSION,
        "avvertenza": NOTE,
    }
