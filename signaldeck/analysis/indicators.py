"""Turns raw prices, headlines and posts into one row of indicators a day for each company."""

import math
from itertools import pairwise
from statistics import fmean, pstdev

from signaldeck import storage

TRADING_DAYS_A_YEAR = 252


def compute(ticker: str) -> dict:
    """Work out and save the indicators as of the newest trading day."""
    days = storage.read("stock_prices", ticker, limit=300)[::-1]
    if not days:
        raise LookupError(f"there are no prices for {ticker} yet, so run the prices step first")
    closes = [day["close"] for day in days]
    volumes = [day["volume"] for day in days]
    articles = news_scores(ticker)
    row = {
        "ticker": ticker,
        "date": days[-1]["date"],
        "close": closes[-1],
        "daily_return": change(closes, 1),
        "momentum_5d": change(closes, 5),
        "momentum_20d": change(closes, 20),
        "sma_5": average(closes, 5),
        "sma_20": average(closes, 20),
        "sma_50": average(closes, 50),
        "rsi_14": rsi(closes),
        "volatility_20d": volatility(closes),
        "volume_avg_20d": average(volumes, 20),
        "volume_change_pct": change(volumes, 1),
        "avg_sentiment_score": round(fmean(articles), 4) if articles else None,
        "news_count": len(articles),
        "social_bullish_pct": bullish_share(ticker),
    }
    storage.save("processed_features", [row])
    return row


def change(values: list[float], days: int) -> float | None:
    """Percent change over this many days."""
    if len(values) <= days or not values[-1 - days]:
        return None
    return round((values[-1] / values[-1 - days] - 1) * 100, 4)


def average(values: list[float], days: int) -> float | None:
    return round(fmean(values[-days:]), 4) if len(values) >= days else None


def rsi(closes: list[float], days: int = 14) -> float | None:
    """Wilder's relative strength index: 0 when the price only fell, 100 when it only rose."""
    moves = [new - old for old, new in pairwise(closes)]
    if len(moves) < days:
        return None
    gain = fmean(max(move, 0) for move in moves[:days])
    loss = fmean(max(-move, 0) for move in moves[:days])
    for move in moves[days:]:
        gain = (gain * (days - 1) + max(move, 0)) / days
        loss = (loss * (days - 1) + max(-move, 0)) / days
    if gain + loss == 0:
        return 50.0
    return round(100 * gain / (gain + loss), 2)


def volatility(closes: list[float], days: int = 20) -> float | None:
    """How much the daily return varies, scaled to a year. 0.28 means 28%."""
    if len(closes) <= days:
        return None
    returns = [new / old - 1 for old, new in pairwise(closes[-days - 1 :])]
    return round(pstdev(returns) * math.sqrt(TRADING_DAYS_A_YEAR), 4)


def news_scores(ticker: str) -> list[float]:
    """The scores of the 20 newest articles."""
    scores = storage.read("sentiment_scores", ticker, limit=1000)
    by_article = {row["article_id"]: row["compound"] for row in scores}
    newest = [article["article_id"] for article in storage.read("news_articles", ticker, limit=20)]
    return [by_article[article] for article in newest if article in by_article]


def bullish_share(ticker: str) -> float | None:
    """Of the 50 newest posts, the percentage of those taking a side that expect a rise."""
    posts = storage.read("social_signals", ticker, limit=50)
    sides = [post["bullish_pct"] for post in posts if post["bullish_pct"] is not None]
    return round(fmean(sides), 1) if sides else None
