"""Made-up data, so that everything can be tried without a key or a network.

Every number comes from the ticker and the date alone. Two runs give the same data, and a day that
has passed never changes.
"""

import math
import random
from datetime import UTC, date, datetime, timedelta
from itertools import pairwise

from signaldeck import storage

FIRST_DAY = date(2025, 1, 1)

HEADLINES = {
    "positive": [
        "{ticker} beats expectations with strong quarterly growth",
        "Analysts raise their price targets for {ticker} after a great launch",
        "{ticker} wins a major new customer",
    ],
    "neutral": [
        "{ticker} to report its quarterly results next week",
        "{ticker} names a new head of operations",
    ],
    "negative": [
        "{ticker} warns of weak demand and falling margins",
        "Regulators open an investigation into {ticker}",
        "{ticker} misses expectations as costs hurt profit",
    ],
}
POSTS = {
    1.0: ["Loading up on {ticker}", "{ticker} looks strong this week"],
    0.0: ["What does everyone think about {ticker}?", "{ticker} earnings are next week"],
    -1.0: ["Sold my {ticker}, too much risk", "{ticker} is overpriced"],
}


def _dice(*seed: object) -> random.Random:
    return random.Random("|".join(map(str, seed)))


def today() -> date:
    return datetime.now(UTC).date()


def trading_days(first: date, last: date) -> list[date]:
    """Monday to Friday. Holidays are not left out."""
    days = (first + timedelta(days=n) for n in range((last - first).days + 1))
    return [day for day in days if day.weekday() < 5]


def prices(ticker: str, days: int = 100) -> list[dict]:
    """The newest days of a random walk that always starts on the same day at the same price."""
    dice = _dice(ticker, "prices")
    close = dice.uniform(80, 400)
    swing = dice.uniform(0.01, 0.025)
    usual_volume = dice.uniform(5e6, 50e6)
    rows = []
    for day in trading_days(FIRST_DAY, today()):
        opening = close * math.exp(dice.gauss(0, swing / 4))
        close = opening * math.exp(dice.gauss(0.0006, swing))
        rows.append(
            {
                "ticker": ticker,
                "date": day.isoformat(),
                "open": round(opening, 2),
                "high": round(max(opening, close) * (1 + dice.uniform(0, swing / 2)), 2),
                "low": round(min(opening, close) * (1 - dice.uniform(0, swing / 2)), 2),
                "close": round(close, 2),
                "volume": int(usual_volume * math.exp(dice.gauss(0, 0.35))),
                "source": "sample",
            }
        )
    return rows[-days:]


def _mood(ticker: str, day: str) -> float:
    """What the price did that day, from -1 to 1, so that news and posts fit the chart."""
    walk = prices(ticker, days=30)
    moves = {new["date"]: new["close"] / old["close"] - 1 for old, new in pairwise(walk)}
    return max(-1.0, min(1.0, moves.get(day, 0.0) * 40))


def news(ticker: str, days: int = 10) -> list[dict]:
    """One headline for each of the newest days."""
    articles = []
    for day in [row["date"] for row in prices(ticker, days)]:
        dice = _dice(ticker, "news", day)
        feeling = _mood(ticker, day) + dice.uniform(-0.6, 0.6)
        tone = "positive" if feeling > 0.35 else "negative" if feeling < -0.35 else "neutral"
        title = dice.choice(HEADLINES[tone]).format(ticker=ticker)
        articles.append(
            {
                "article_id": storage.stable_id("sample", ticker, day),
                "ticker": ticker,
                "title": title,
                "description": "A made-up headline.",
                "source_name": "Sample",
                "published_at": f"{day}T{dice.randint(8, 20):02}:00:00Z",
                "url": "",
            }
        )
    return articles


def posts(ticker: str, days: int = 3, each_day: int = 5) -> list[dict]:
    rows = []
    for day in [row["date"] for row in prices(ticker, days)]:
        mood = _mood(ticker, day)
        for number in range(each_day):
            dice = _dice(ticker, "post", day, number)
            feeling = mood + dice.uniform(-1, 1)
            side = 1.0 if feeling > 0.25 else -1.0 if feeling < -0.25 else 0.0
            rows.append(
                {
                    "signal_id": storage.stable_id("sample", ticker, day, number),
                    "ticker": ticker,
                    "source": "sample",
                    "content": dice.choice(POSTS[side]).format(ticker=ticker),
                    "sentiment_score": side,
                    "bullish_pct": None if side == 0 else 100.0 * (side > 0),
                    "bearish_pct": None if side == 0 else 100.0 * (side < 0),
                    "volume": dice.randint(1, 400),
                    "published_at": f"{day}T{dice.randint(8, 20):02}:{dice.randint(0, 59):02}:00Z",
                }
            )
    return rows


def figures(ticker: str) -> dict:
    """Company figures that fit the sample prices."""
    dice = _dice(ticker, "figures")
    year = [row["close"] for row in prices(ticker, days=252)]
    price = year[-1]
    earnings = round(price / dice.uniform(15, 40), 2)
    shares = dice.uniform(1e9, 15e9)
    margin = round(dice.uniform(0.05, 0.35), 3)
    return {
        "ticker": ticker,
        "market_cap": round(price * shares),
        "pe_ratio": round(price / earnings, 1),
        "forward_pe": round(price / earnings * dice.uniform(0.75, 0.95), 1),
        "peg_ratio": round(dice.uniform(1, 3), 1),
        "price_to_book": round(dice.uniform(2, 15), 1),
        "dividend_yield": round(dice.uniform(0, 0.02), 4),
        "eps": earnings,
        "revenue_ttm": round(earnings * shares / margin),
        "profit_margin": margin,
        "analyst_target": round(price * dice.uniform(0.95, 1.2), 2),
        "week52_high": max(year),
        "week52_low": min(year),
        "beta": round(dice.uniform(0.8, 1.8), 2),
        "sector": "Sample",
    }
