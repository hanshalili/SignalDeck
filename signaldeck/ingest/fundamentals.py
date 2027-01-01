"""Company figures: valuation, profit, the year's range."""

from signaldeck import config, storage
from signaldeck.ingest import samples, web

ALPHA_VANTAGE_NAMES = {
    "market_cap": "MarketCapitalization",
    "pe_ratio": "PERatio",
    "forward_pe": "ForwardPE",
    "peg_ratio": "PEGRatio",
    "price_to_book": "PriceToBookRatio",
    "dividend_yield": "DividendYield",
    "eps": "EPS",
    "revenue_ttm": "RevenueTTM",
    "profit_margin": "ProfitMargin",
    "analyst_target": "AnalystTargetPrice",
    "week52_high": "52WeekHigh",
    "week52_low": "52WeekLow",
    "beta": "Beta",
}


def ingest(ticker: str) -> int:
    figures = samples.figures(ticker) if config.uses_sample_data() else from_alpha_vantage(ticker)
    return storage.save("fundamentals", [figures])


def from_alpha_vantage(ticker: str) -> dict:
    answer = web.alpha_vantage("OVERVIEW", symbol=ticker)
    if "Symbol" not in answer:
        raise web.SourceError(f"Alpha Vantage has no company figures for {ticker}")
    figures = {ours: number(answer.get(theirs)) for ours, theirs in ALPHA_VANTAGE_NAMES.items()}
    return {"ticker": ticker, "sector": answer.get("Sector"), **figures}


def number(text: str | None) -> float | None:
    """Alpha Vantage writes a missing figure as "None" or "-"."""
    try:
        return float(text or "")
    except ValueError:
        return None
