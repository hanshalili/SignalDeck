"""Turns a row of indicators into buy, hold or sell, with the reasons in plain words.

Three votes decide, each +1 (bullish), 0 or -1 (bearish):

    trend      the 5-day average price is above or below the 20-day average
    momentum   the price moved by more than 2% in 5 days and 5% in 20 days, the same way
    sentiment  both the headlines and the posts lean the same way

Two votes more for one side than for the other make a buy or a sell. Anything else is a hold.
Volatility never votes, because it says nothing about direction. It only lowers the confidence.
"""

from signaldeck import storage

WORDS = {1: "bullish", 0: "neutral", -1: "bearish"}


def decide(ticker: str) -> dict:
    """Work out and save the signal for the newest row of indicators."""
    indicators = storage.latest("processed_features", ticker)
    if not indicators:
        raise LookupError(f"there are no indicators for {ticker} yet, so run that step first")
    day = indicators["date"]
    row = {"signal_id": storage.stable_id("signal", ticker, day), "ticker": ticker, "date": day}
    row |= signal(indicators)
    storage.save("signal_history", [row])
    return row


def signal(indicators: dict) -> dict:
    trend, trend_reason = trend_vote(indicators["sma_5"], indicators["sma_20"])
    momentum, momentum_reason = momentum_vote(indicators["momentum_5d"], indicators["momentum_20d"])
    sentiment, sentiment_reason = sentiment_vote(
        indicators["avg_sentiment_score"], indicators["social_bullish_pct"]
    )
    volatility, penalty = volatility_level(indicators["volatility_20d"])

    votes = [trend, momentum, sentiment]
    score = sum(votes)
    direction = 1 if score >= 2 else -1 if score <= -2 else 0
    in_favour = votes.count(direction)
    return {
        "signal": {1: "buy", 0: "hold", -1: "sell"}[direction],
        "confidence_score": round(0.5 + 0.12 * in_favour - penalty, 2),
        "supporting_reason": (
            f"Trend is {WORDS[trend]}: {trend_reason}. "
            f"Momentum is {WORDS[momentum]}: {momentum_reason}. "
            f"Sentiment is {WORDS[sentiment]}: {sentiment_reason}. "
            f"Volatility is {volatility}."
        ),
        "trend_signal": WORDS[trend],
        "momentum_signal": WORDS[momentum],
        "sentiment_signal": WORDS[sentiment],
        "volatility_signal": volatility,
        "raw_score": score,
    }


def trend_vote(short: float | None, long: float | None) -> tuple[int, str]:
    if short is None or long is None:
        return 0, "there are fewer than 20 days of prices"
    vote = (short > long) - (short < long)
    place = {1: "above", 0: "at", -1: "below"}[vote]
    return vote, f"the 5-day average ({short:.2f}) is {place} the 20-day average ({long:.2f})"


def momentum_vote(week: float | None, month: float | None) -> tuple[int, str]:
    if week is None or month is None:
        return 0, "there are fewer than 21 days of prices"
    vote = (week > 2 and month > 5) - (week < -2 and month < -5)
    return vote, f"{week:+.1f}% in 5 days and {month:+.1f}% in 20 days"


def sentiment_vote(news: float | None, bullish: float | None) -> tuple[int, str]:
    if news is None or bullish is None:
        return 0, "there are not enough headlines and posts"
    vote = (news > 0.1 and bullish > 55) - (news < -0.1 and bullish < 45)
    return vote, f"headlines score {news:+.2f} and {bullish:.0f}% of posts expect a rise"


def volatility_level(volatility: float | None) -> tuple[str, float]:
    """The level in words, and how much confidence it costs."""
    if volatility is None:
        return "unknown", 0.0
    level, penalty = (
        ("very high", 0.10)
        if volatility > 0.45
        else ("raised", 0.05)
        if volatility > 0.25
        else ("normal", 0.0)
    )
    return f"{level} ({volatility:.0%} a year)", penalty
