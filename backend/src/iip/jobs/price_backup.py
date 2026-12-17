"""Fonte di riserva automatica per i prezzi (ADR 0088).

Se nessuna delle fonti indicate nella watchlist restituisce prezzi e l'ultimo prezzo
salvato e' vecchio, il lavoro notturno prova una fonte di riserva ricavata dal simbolo
Yahoo: Tiingo per i simboli USA (stesso simbolo), EODHD per le borse europee che il piano
gratuito copre (suffisso Yahoo tradotto nel codice di borsa EODHD). Funzioni pure.
"""

from __future__ import annotations

from datetime import date

from iip.core.watchlist import WatchedInstrument

STALE_DAYS = 4  # oltre un fine settimana lungo senza prezzi nuovi
MAX_PER_NIGHT = 15  # Tiingo gratuito: 50 richieste l'ora; EODHD gratuito: 20 al giorno
# suffisso Yahoo -> codice di borsa EODHD (Borsa Italiana non e' nel piano gratuito)
EODHD_EXCHANGE = {
    "DE": "XETRA",
    "AS": "AS",
    "PA": "PA",
    "L": "LSE",
    "SW": "SW",
    "MC": "MC",
    "BR": "BR",
    "LS": "LS",
}


def backup_source(item: WatchedInstrument, available: set[str]) -> tuple[str, str] | None:
    """(fonte, simbolo) di riserva, o None se non ce n'e' una adatta."""
    symbol = item.sources.get("yfinance")
    if not symbol or symbol.startswith("^"):
        return None
    if "." not in symbol:
        if item.currency == "USD" and "tiingo" in available and "tiingo" not in item.sources:
            return "tiingo", symbol
        return None
    base, suffix = symbol.rsplit(".", 1)
    exchange = EODHD_EXCHANGE.get(suffix.upper())
    if exchange and "eodhd" in available and "eodhd" not in item.sources:
        return "eodhd", f"{base}.{exchange}"
    return None


def is_stale(last: date | None, day: date) -> bool:
    return last is None or (day - last).days >= STALE_DAYS


def with_backup(item: WatchedInstrument, source: str, symbol: str) -> WatchedInstrument:
    return item.model_copy(update={"sources": {source: symbol}})
