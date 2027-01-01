"""Daily prices."""

from signaldeck import config, storage
from signaldeck.ingest import samples, web


def ingest(ticker: str) -> int:
    """Save about 100 trading days of prices. Returns how many."""
    rows = samples.prices(ticker) if config.uses_sample_data() else from_alpha_vantage(ticker)
    return storage.save("stock_prices", rows)


def from_alpha_vantage(ticker: str) -> list[dict]:
    answer = web.alpha_vantage("TIME_SERIES_DAILY", symbol=ticker, outputsize="compact")
    return [
        {
            "ticker": ticker,
            "date": day,
            "open": float(values["1. open"]),
            "high": float(values["2. high"]),
            "low": float(values["3. low"]),
            "close": float(values["4. close"]),
            "volume": int(values["5. volume"]),
            "source": "alpha_vantage",
        }
        for day, values in answer["Time Series (Daily)"].items()
    ]
