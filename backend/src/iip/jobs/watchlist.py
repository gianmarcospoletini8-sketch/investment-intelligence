"""Compatibilita': la watchlist e' in ``iip.core.watchlist`` (serve anche all'API)."""

from iip.core.watchlist import WatchedInstrument, Watchlist, load_watchlist

__all__ = ["WatchedInstrument", "Watchlist", "load_watchlist"]
