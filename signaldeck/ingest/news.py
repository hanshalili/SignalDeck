"""Headlines from Alpha Vantage, and from NewsAPI when it has a key."""

from datetime import UTC, datetime

from signaldeck import config, storage
from signaldeck.analysis.sentiment import label
from signaldeck.ingest import samples, web
from signaldeck.log import log


def ingest(ticker: str) -> int:
    """Save recent articles. Returns how many."""
    if config.uses_sample_data():
        return storage.save("news_articles", samples.news(ticker))
    articles = from_alpha_vantage(ticker)
    if config.NEWS_API_KEY:
        try:
            articles += from_newsapi(ticker)
        except web.SourceError as error:
            log.warning("{}: {}", ticker, error)
    return storage.save("news_articles", articles)


def from_alpha_vantage(ticker: str) -> list[dict]:
    answer = web.alpha_vantage("NEWS_SENTIMENT", tickers=ticker, sort="LATEST", limit=50)
    articles = []
    for item in answer.get("feed", []):
        # An article can be about several companies, each with its own score.
        scores = {s["ticker"]: s["ticker_sentiment_score"] for s in item["ticker_sentiment"]}
        if ticker not in scores:
            continue
        score = float(scores[ticker])
        published = datetime.strptime(item["time_published"], "%Y%m%dT%H%M%S").replace(tzinfo=UTC)
        articles.append(
            {
                "article_id": storage.stable_id(ticker, item["url"]),
                "ticker": ticker,
                "title": item["title"],
                "description": item["summary"],
                "source_name": item["source"],
                "published_at": storage.utc_text(published),
                "sentiment": label(score, neutral_below=0.15),  # Alpha Vantage's own limit
                "sentiment_score": score,
                "url": item["url"],
            }
        )
    return articles


def from_newsapi(ticker: str) -> list[dict]:
    answer = web.get_json(
        "https://newsapi.org/v2/everything",
        params={
            "q": f'"{ticker}" stock',
            "language": "en",
            "sortBy": "publishedAt",
            "pageSize": 20,
        },
        headers={"X-Api-Key": config.NEWS_API_KEY},
    )
    return [
        {
            "article_id": storage.stable_id(ticker, article["url"]),
            "ticker": ticker,
            "title": article["title"],
            "description": article["description"],
            "source_name": article["source"]["name"],
            "published_at": article["publishedAt"],
            "url": article["url"],
            # NewsAPI sends no sentiment. The sentiment step works one out from the words.
        }
        for article in answer["articles"]
    ]
