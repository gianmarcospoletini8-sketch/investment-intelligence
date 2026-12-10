from iip.analysis.screener import default_universe
from iip.core.watchlist import Watchlist


def test_reference_instrument_is_not_analysed() -> None:
    wl = Watchlist.model_validate(
        {
            "instruments": [
                {
                    "id": "AAA",
                    "currency": "USD",
                    "sources": {"yfinance": "AAA"},
                    "benchmark": "SPY",
                },
                {"id": "SPY", "currency": "USD", "sources": {"yfinance": "SPY"}},
                {
                    "id": "VWRL",
                    "currency": "EUR",
                    "sources": {"yfinance": "VWRL.AS"},
                    "riferimento": True,
                },
            ]
        }
    )
    assert default_universe(wl) == ["AAA"]
