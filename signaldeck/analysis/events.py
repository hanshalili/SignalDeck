"""Days on which something stood out: a big move, heavy trading or a strongly worded headline."""

from statistics import fmean

from signaldeck import storage
from signaldeck.analysis.indicators import change

BIG_MOVE = 3  # percent in a day
HEAVY_TRADING = 2  # times the average volume of the 20 days before
STRONG_HEADLINE = 0.5  # how far the score is from neutral


def find(ticker: str) -> list[dict]:
    """Everything that stood out in the stored days, newest first."""
    days = storage.read("stock_prices", ticker, limit=100)[::-1]
    events = []
    for number in range(20, len(days)):
        day = days[number]
        move = change([days[number - 1]["close"], day["close"]], 1)
        if abs(move) >= BIG_MOVE:
            events.append((day["date"], "Big move", f"{move:+.1f}% in a day"))
        times = day["volume"] / fmean(before["volume"] for before in days[number - 20 : number])
        if times >= HEAVY_TRADING:
            events.append((day["date"], "Heavy trading", f"{times:.1f} times the usual volume"))

    published = {
        article["article_id"]: article["published_at"][:10]
        for article in storage.read("news_articles", ticker, limit=200)
    }
    for score in storage.read("sentiment_scores", ticker, limit=1000):
        if abs(score["compound"]) >= STRONG_HEADLINE and score["article_id"] in published:
            tone = "Good headline" if score["compound"] > 0 else "Bad headline"
            events.append((published[score["article_id"]], tone, score["headline"]))

    names = ("date", "what", "detail")
    newest_first = sorted(events, key=lambda event: event[0], reverse=True)
    return [{"ticker": ticker, **dict(zip(names, event, strict=True))} for event in newest_first]
