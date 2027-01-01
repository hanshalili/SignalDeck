"""Posts about a company from Reddit and StockTwits."""

from datetime import UTC, datetime

from signaldeck import config, storage
from signaldeck.analysis.sentiment import score_text
from signaldeck.ingest import samples, web
from signaldeck.log import log


def ingest(ticker: str) -> int:
    """Save recent posts. Returns how many."""
    if config.uses_sample_data():
        return storage.save("social_signals", samples.posts(ticker))
    posts, problems = [], []
    for source in (from_reddit, from_stocktwits):
        try:
            posts += source(ticker)
        except web.SourceError as error:
            problems.append(str(error))
    if problems and not posts:
        raise web.SourceError("; ".join(problems))
    for problem in problems:
        log.warning("{}: {}", ticker, problem)
    return storage.save("social_signals", posts)


def post(ticker: str, source: str, post_id: object, text: str, score: float, **more) -> dict:
    """One row. A score of 0 means that the post takes no side."""
    return {
        "signal_id": storage.stable_id(ticker, source, post_id),
        "ticker": ticker,
        "source": source,
        "content": text[:500],
        "sentiment_score": score,
        "bullish_pct": None if score == 0 else 100.0 * (score > 0),
        "bearish_pct": None if score == 0 else 100.0 * (score < 0),
        **more,
    }


def from_reddit(ticker: str) -> list[dict]:
    headers = {"User-Agent": config.REDDIT_USER_AGENT}
    address = "https://www.reddit.com/search.json"
    if config.REDDIT_CLIENT_ID and config.REDDIT_CLIENT_SECRET:
        headers["Authorization"] = f"Bearer {_reddit_token()}"
        address = "https://oauth.reddit.com/search"
    search = {"q": f"{ticker} stock", "sort": "new", "limit": 25}
    answer = web.get_json(address, params=search, headers=headers)
    return [
        post(
            ticker,
            "reddit",
            item["data"]["id"],
            item["data"]["title"],
            score_text(item["data"]["title"])["compound"],
            volume=item["data"]["score"],
            published_at=storage.utc_text(datetime.fromtimestamp(item["data"]["created_utc"], UTC)),
        )
        for item in answer["data"]["children"]
    ]


def _reddit_token() -> str:
    answer = web.post_json(
        "https://www.reddit.com/api/v1/access_token",
        auth=(config.REDDIT_CLIENT_ID, config.REDDIT_CLIENT_SECRET),
        data={"grant_type": "client_credentials"},
        headers={"User-Agent": config.REDDIT_USER_AGENT},
    )
    return answer["access_token"]


def from_stocktwits(ticker: str) -> list[dict]:
    answer = web.get_json(f"https://api.stocktwits.com/api/2/streams/symbol/{ticker}.json")
    sides = {"Bullish": 1.0, "Bearish": -1.0}
    posts = []
    for message in answer["messages"]:
        tag = (message["entities"].get("sentiment") or {}).get("basic")
        posts.append(
            post(
                ticker,
                "stocktwits",
                message["id"],
                message["body"],
                sides.get(tag, 0.0),
                volume=message.get("likes", {}).get("total", 0),
                published_at=message["created_at"],
            )
        )
    return posts
