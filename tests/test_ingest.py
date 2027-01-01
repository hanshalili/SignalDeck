"""Loading data: made up without a key, and the real sources' answers, replayed."""

import time
from datetime import date

import pytest
import requests
import responses

from signaldeck import config, storage
from signaldeck.ingest import fundamentals, news, prices, samples, social, web

ALPHA_VANTAGE = "https://www.alphavantage.co/query"
REDDIT = "https://www.reddit.com/search.json"
STOCKTWITS = "https://api.stocktwits.com/api/2/streams/symbol/AAPL.json"
KEY = "SECRETKEY"


def day(close: float) -> dict:
    names = ("1. open", "2. high", "3. low", "4. close")
    return {name: str(close) for name in names} | {"5. volume": "1000"}


# Alpha Vantage sends the newest day first.
PRICES = {
    "Time Series (Daily)": {"2026-05-15": day(102), "2026-05-14": day(101), "2026-05-13": day(100)}
}


@pytest.fixture
def internet(monkeypatch):
    monkeypatch.setattr(config, "ALPHA_VANTAGE_API_KEY", KEY)
    monkeypatch.setattr(time, "sleep", lambda seconds: None)
    with responses.RequestsMock() as mock:
        yield mock


def test_sample_data_needs_no_network():
    assert prices.ingest("AAPL") == 100
    assert news.ingest("AAPL") > 0
    assert social.ingest("AAPL") > 0
    assert fundamentals.ingest("AAPL") == 1
    assert {row["source"] for row in storage.read("stock_prices", "AAPL")} == {"sample"}


def test_sample_prices_keep_the_past_as_the_days_go_by(monkeypatch):
    monkeypatch.setattr(samples, "today", lambda: date(2026, 5, 14))
    before = {row["date"]: row for row in samples.prices("AAPL")}
    monkeypatch.setattr(samples, "today", lambda: date(2026, 5, 15))
    after = {row["date"]: row for row in samples.prices("AAPL")}
    assert set(after) - set(before) == {"2026-05-15"}
    assert all(after[day] == before[day] for day in set(after) & set(before))


def test_sample_prices_are_possible_prices():
    for row in samples.prices("AAPL"):
        assert row["low"] <= min(row["open"], row["close"])
        assert row["high"] >= max(row["open"], row["close"])
        assert date.fromisoformat(row["date"]).weekday() < 5


def test_the_newest_price_is_the_latest(internet):
    internet.get(ALPHA_VANTAGE, json=PRICES)
    assert prices.ingest("AAPL") == 3
    assert storage.latest("stock_prices", "AAPL")["close"] == 102
    assert storage.latest("stock_prices", "AAPL")["source"] == "alpha_vantage"


def test_a_used_up_limit_keeps_the_stored_prices_and_the_key_secret(internet):
    internet.get(ALPHA_VANTAGE, json=PRICES)
    prices.ingest("AAPL")
    stored = storage.read("stock_prices", "AAPL")
    internet.replace("GET", ALPHA_VANTAGE, json={"Information": f"Your key {KEY} allows 25 a day"})
    with pytest.raises(web.SourceError, match="25 a day") as problem:
        prices.ingest("AAPL")
    assert KEY not in str(problem.value)
    assert storage.read("stock_prices", "AAPL") == stored


@pytest.mark.parametrize(
    "answer",
    [{"status": 500}, {"body": requests.ConnectionError(f"{ALPHA_VANTAGE}?apikey={KEY}")}],
    ids=["error page", "no connection"],
)
def test_a_failed_request_never_shows_the_key(internet, answer):
    internet.get(ALPHA_VANTAGE, **answer)
    with pytest.raises(web.SourceError) as problem:
        prices.ingest("AAPL")
    assert "alphavantage.co" in str(problem.value)
    assert KEY not in str(problem.value)


def test_news_uses_the_score_for_this_company(internet):
    article = {
        "title": "Two companies",
        "summary": "One up, one down",
        "source": "A paper",
        "time_published": "20260514T133000",
        "url": "https://example.com/1",
        "ticker_sentiment": [
            {"ticker": "MSFT", "ticker_sentiment_score": "-0.6"},
            {"ticker": "AAPL", "ticker_sentiment_score": "0.4"},
        ],
    }
    about_another = article | {
        "url": "https://example.com/2",
        "ticker_sentiment": [{"ticker": "MSFT", "ticker_sentiment_score": "0.9"}],
    }
    internet.get(ALPHA_VANTAGE, json={"feed": [article, about_another]})
    assert news.ingest("AAPL") == 1
    saved = storage.latest("news_articles", "AAPL")
    assert (saved["sentiment_score"], saved["sentiment"]) == (0.4, "positive")
    assert saved["published_at"] == "2026-05-14T13:30:00Z"


def test_missing_company_figures_stay_empty(internet):
    internet.get(
        ALPHA_VANTAGE, json={"Symbol": "AAPL", "PERatio": "31.5", "PEGRatio": "None", "Beta": "-"}
    )
    fundamentals.ingest("AAPL")
    saved = storage.latest("fundamentals", "AAPL")
    assert (saved["pe_ratio"], saved["peg_ratio"], saved["beta"]) == (31.5, None, None)


STOCKTWITS_ANSWER = {
    "messages": [
        {
            "id": 1,
            "body": "Up!",
            "created_at": "2026-05-14T10:00:00Z",
            "entities": {"sentiment": {"basic": "Bullish"}},
        },
        {
            "id": 2,
            "body": "Hm.",
            "created_at": "2026-05-14T11:00:00Z",
            "entities": {"sentiment": None},
        },
    ]
}


def test_a_post_without_a_tag_takes_no_side(internet):
    internet.get(REDDIT, status=429)
    internet.get(STOCKTWITS, json=STOCKTWITS_ANSWER)
    assert social.ingest("AAPL") == 2
    untagged, tagged = storage.read("social_signals", "AAPL")
    assert (tagged["bullish_pct"], tagged["bearish_pct"]) == (100, 0)
    assert (untagged["bullish_pct"], untagged["bearish_pct"]) == (None, None)


def test_no_posts_at_all_is_reported(internet):
    internet.get(REDDIT, status=403)
    internet.get(STOCKTWITS, status=500)
    with pytest.raises(
        web.SourceError, match=r"reddit\.com answered 403.*stocktwits\.com answered 500"
    ):
        social.ingest("AAPL")
