"""Scores how positive or negative each headline is, from -1 to 1."""

from functools import cache

from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer

from signaldeck import storage


@cache
def _vader() -> SentimentIntensityAnalyzer:
    return SentimentIntensityAnalyzer()


def score_text(text: str) -> dict[str, float]:
    """VADER's scores: "compound" from -1 to 1, and the shares "pos", "neg" and "neu"."""
    return _vader().polarity_scores(text)


def label(score: float, neutral_below: float = 0.05) -> str:
    """VADER's authors suggest 0.05 as the limit for neutral."""
    if abs(score) < neutral_below:
        return "neutral"
    return "positive" if score > 0 else "negative"


def score_news(ticker: str) -> int:
    """Score the articles that have no score yet. Returns how many."""
    scored = {row["article_id"] for row in storage.read("sentiment_scores", ticker, limit=1000)}
    articles = storage.read("news_articles", ticker, limit=200)
    new = [score_article(a) for a in articles if a["article_id"] not in scored]
    return storage.save("sentiment_scores", new)


def score_article(article: dict) -> dict:
    row = {
        "score_id": storage.stable_id("score", article["article_id"]),
        "article_id": article["article_id"],
        "ticker": article["ticker"],
        "headline": article["title"],
    }
    if article["sentiment_score"] is not None:
        return row | {
            "compound": article["sentiment_score"],
            "label": article["sentiment"],
            "method": "provider",
        }
    scores = score_text(f"{article['title']}. {article['description'] or ''}")
    return row | {
        "compound": scores["compound"],
        "positive": scores["pos"],
        "negative": scores["neg"],
        "neutral": scores["neu"],
        "label": label(scores["compound"]),
        "method": "vader",
    }
