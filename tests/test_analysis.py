import pytest

from signaldeck import storage
from signaldeck.analysis import events, indicators, sentiment, signals

# The worked example from StockCharts' page about the RSI.
CLOSES = """44.3389 44.0902 44.1497 43.6124 44.3278 44.8264 45.0955 45.4245 45.8433 46.0826
    45.8931 46.0328 45.6140 46.2820 46.2820 46.0028 46.0328 46.4116 46.2222 45.6439"""
EXAMPLE = [float(close) for close in CLOSES.split()]


def save_prices(closes: list[float], volume: int = 1000, newest_first: bool = False) -> None:
    rows = [
        {"ticker": "AAPL", "date": f"2026-{1 + n // 28:02}-{1 + n % 28:02}", "close": close}
        | {"volume": volume}
        for n, close in enumerate(closes)
    ]
    storage.save("stock_prices", rows[::-1] if newest_first else rows)


def save_article(number: int, title: str, **more) -> None:
    article = {"article_id": str(number), "ticker": "AAPL", "title": title}
    storage.save("news_articles", [article | {"published_at": "2026-02-01T10:00:00Z"} | more])


@pytest.mark.parametrize(
    ("days", "result"),
    [(15, 70.53), (16, 66.32), (17, 66.55), (18, 69.41), (19, 66.36), (20, 57.97)],
)
def test_rsi_matches_the_published_example(days, result):
    assert indicators.rsi(EXAMPLE[:days]) == pytest.approx(result, abs=0.07)


def test_rsi_at_its_limits():
    assert indicators.rsi(list(range(1, 30))) == 100
    assert indicators.rsi(list(range(30, 1, -1))) == 0
    assert indicators.rsi([5.0] * 30) == 50
    assert indicators.rsi([1.0, 2.0]) is None


def test_change_average_and_volatility():
    assert indicators.change([100, 110], 1) == 10
    assert indicators.change([100], 1) is None
    assert indicators.average([1, 2, 3, 4], 2) == 3.5
    assert indicators.average([1], 2) is None
    assert indicators.volatility([100.0] * 21) == 0
    up_and_down = [100 * 1.01 ** (day % 2) for day in range(21)]
    assert indicators.volatility(up_and_down) == pytest.approx(0.158, abs=0.001)


@pytest.mark.parametrize("newest_first", [True, False])
def test_indicators_describe_the_newest_day(newest_first):
    save_prices([float(close) for close in range(100, 160)], newest_first=newest_first)
    row = indicators.compute("AAPL")
    assert row["date"] == storage.latest("stock_prices", "AAPL")["date"]
    assert (row["close"], row["sma_5"]) == (159, 157)
    assert row["daily_return"] == pytest.approx(100 / 158, abs=0.0001)


def test_headlines_without_a_score_get_one_and_it_counts():
    save_prices([100.0] * 30)
    save_article(1, "Wonderful, a great success")
    save_article(2, "The source scored this one", sentiment="negative", sentiment_score=-0.3)
    assert sentiment.score_news("AAPL") == 2
    assert sentiment.score_news("AAPL") == 0
    scores = {row["article_id"]: row for row in storage.read("sentiment_scores", "AAPL")}
    assert scores["1"]["compound"] > 0.8
    assert (scores["1"]["method"], scores["2"]["method"]) == ("vader", "provider")
    average = (scores["1"]["compound"] - 0.3) / 2
    assert indicators.compute("AAPL")["avg_sentiment_score"] == pytest.approx(average, abs=0.0001)


def test_only_posts_that_take_a_side_count():
    save_prices([100.0] * 30)
    sides = [100.0, 100.0, 0.0, None, None, None]
    posts = [{"signal_id": str(n), "ticker": "AAPL", "bullish_pct": s} for n, s in enumerate(sides)]
    storage.save("social_signals", posts)
    assert indicators.compute("AAPL")["social_bullish_pct"] == 66.7


CALM = {
    "sma_5": 100.0,
    "sma_20": 100.0,
    "momentum_5d": 0.0,
    "momentum_20d": 0.0,
    "avg_sentiment_score": 0.0,
    "social_bullish_pct": 50.0,
    "volatility_20d": 0.1,
}
RISING = {"sma_5": 110.0, "momentum_5d": 4.0, "momentum_20d": 9.0}
FALLING = {"sma_5": 90.0, "momentum_5d": -4.0, "momentum_20d": -9.0}
LIKED = {"avg_sentiment_score": 0.4, "social_bullish_pct": 70.0}
DISLIKED = {"avg_sentiment_score": -0.4, "social_bullish_pct": 30.0}


@pytest.mark.parametrize(
    ("changes", "result", "confidence"),
    [
        ({}, "hold", 0.86),
        (RISING, "buy", 0.74),
        (RISING | LIKED, "buy", 0.86),
        (RISING | DISLIKED, "hold", 0.5),
        (FALLING, "sell", 0.74),
        (FALLING | DISLIKED, "sell", 0.86),
        (LIKED, "hold", 0.74),
        (RISING | {"volatility_20d": 0.3}, "buy", 0.69),
        (RISING | {"volatility_20d": 0.6}, "buy", 0.64),
        (dict.fromkeys(CALM), "hold", 0.86),
    ],
)
def test_signals(changes, result, confidence):
    row = signals.signal(CALM | changes)
    assert (row["signal"], row["confidence_score"]) == (result, confidence)


def test_a_signal_gives_its_reasons():
    reason = signals.signal(CALM | RISING)["supporting_reason"]
    assert "the 5-day average (110.00) is above the 20-day average (100.00)" in reason
    assert "+4.0% in 5 days and +9.0% in 20 days" in reason


def test_steps_out_of_order_say_what_is_missing():
    with pytest.raises(LookupError, match="run the prices step first"):
        indicators.compute("AAPL")
    with pytest.raises(LookupError, match="run that step first"):
        signals.decide("AAPL")


def test_events():
    save_prices([100.0] * 29 + [104.0])
    newest = storage.latest("stock_prices", "AAPL")
    storage.save("stock_prices", [newest | {"volume": 2500}])
    save_article(1, "Wonderful, a great success")
    save_article(2, "A meeting on Tuesday")
    sentiment.score_news("AAPL")
    found = {(event["what"], event["detail"]) for event in events.find("AAPL")}
    assert found == {
        ("Big move", "+4.0% in a day"),
        ("Heavy trading", "2.5 times the usual volume"),
        ("Good headline", "Wonderful, a great success"),
    }
