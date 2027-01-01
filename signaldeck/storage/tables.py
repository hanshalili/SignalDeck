"""What every table holds. The SQLite file and the BigQuery dataset are both made from this list."""

from dataclasses import dataclass

TEXT, REAL, INTEGER, DATE, TIMESTAMP = "text", "real", "integer", "date", "timestamp"


@dataclass(frozen=True)
class Table:
    columns: dict[str, str]
    key: tuple[str, ...]
    """Saving a row replaces the row that has the same values in these columns."""
    newest: tuple[str, ...]
    """Rows are read back newest first, by these columns."""
    cluster: tuple[str, ...] = ("ticker",)
    """How BigQuery sorts the rows it keeps together, which makes reading one company cheaper."""


TABLES = {
    "stock_prices": Table(
        columns={
            "ticker": TEXT,
            "date": DATE,
            "open": REAL,
            "high": REAL,
            "low": REAL,
            "close": REAL,
            "volume": INTEGER,
            "source": TEXT,
            "ingested_at": TIMESTAMP,
        },
        key=("ticker", "date"),
        newest=("date",),
    ),
    "news_articles": Table(
        columns={
            "article_id": TEXT,
            "ticker": TEXT,
            "title": TEXT,
            "description": TEXT,
            "source_name": TEXT,
            "published_at": TIMESTAMP,
            "sentiment": TEXT,
            "sentiment_score": REAL,
            "url": TEXT,
            "ingested_at": TIMESTAMP,
        },
        key=("article_id",),
        newest=("published_at",),
    ),
    "sentiment_scores": Table(
        columns={
            "score_id": TEXT,
            "article_id": TEXT,
            "ticker": TEXT,
            "headline": TEXT,
            "compound": REAL,  # from -1 (negative) to 1 (positive)
            "positive": REAL,
            "negative": REAL,
            "neutral": REAL,
            "label": TEXT,
            "method": TEXT,  # "vader", or "provider" when the news source sent its own score
            "scored_at": TIMESTAMP,
        },
        key=("score_id",),
        newest=("scored_at",),
        cluster=("ticker", "label"),
    ),
    "social_signals": Table(
        columns={
            "signal_id": TEXT,
            "ticker": TEXT,
            "source": TEXT,
            "content": TEXT,
            "sentiment_score": REAL,
            "bullish_pct": REAL,  # 100 or 0, and empty when the post takes no side
            "bearish_pct": REAL,
            "volume": INTEGER,
            "published_at": TIMESTAMP,
            "ingested_at": TIMESTAMP,
        },
        key=("signal_id",),
        newest=("published_at",),
        cluster=("ticker", "source"),
    ),
    "fundamentals": Table(
        columns={
            "ticker": TEXT,
            "market_cap": REAL,
            "pe_ratio": REAL,
            "forward_pe": REAL,
            "peg_ratio": REAL,
            "price_to_book": REAL,
            "dividend_yield": REAL,  # 0.02 is 2%
            "eps": REAL,
            "revenue_ttm": REAL,
            "profit_margin": REAL,  # 0.25 is 25%
            "analyst_target": REAL,
            "week52_high": REAL,
            "week52_low": REAL,
            "beta": REAL,
            "sector": TEXT,
            "ingested_at": TIMESTAMP,
        },
        key=("ticker",),
        newest=("ingested_at",),
    ),
    "processed_features": Table(
        columns={
            "ticker": TEXT,
            "date": DATE,
            "close": REAL,
            "daily_return": REAL,  # percent
            "momentum_5d": REAL,  # percent
            "momentum_20d": REAL,  # percent
            "sma_5": REAL,
            "sma_20": REAL,
            "sma_50": REAL,
            "rsi_14": REAL,
            "volatility_20d": REAL,  # a year's worth, 0.28 is 28%
            "volume_avg_20d": REAL,
            "volume_change_pct": REAL,
            "avg_sentiment_score": REAL,
            "news_count": INTEGER,
            "social_bullish_pct": REAL,
            "created_at": TIMESTAMP,
        },
        key=("ticker", "date"),
        newest=("date",),
    ),
    "signal_history": Table(
        columns={
            "signal_id": TEXT,
            "ticker": TEXT,
            "date": DATE,
            "signal": TEXT,  # buy, hold or sell
            "confidence_score": REAL,
            "supporting_reason": TEXT,
            "trend_signal": TEXT,
            "momentum_signal": TEXT,
            "volatility_signal": TEXT,
            "sentiment_signal": TEXT,
            "raw_score": INTEGER,
            "created_at": TIMESTAMP,
        },
        key=("signal_id",),
        newest=("date", "created_at"),
        cluster=("ticker", "signal"),
    ),
    "llm_insights": Table(
        columns={
            "insight_id": TEXT,
            "ticker": TEXT,
            "date": DATE,
            "what_is_happening": TEXT,
            "why_signal_changed": TEXT,
            "bull_case": TEXT,
            "bear_case": TEXT,
            "summary": TEXT,
            "signal_ref": TEXT,
            "model_used": TEXT,
            "raw_response": TEXT,
            "created_at": TIMESTAMP,
        },
        key=("insight_id",),
        newest=("date", "created_at"),
    ),
    "llm_analysis": Table(
        columns={
            "analysis_id": TEXT,
            "ticker": TEXT,
            "date": DATE,
            "sentiment": TEXT,
            "trend": TEXT,
            "risk_level": TEXT,
            "recommendation": TEXT,
            "confidence": TEXT,
            "price_target": REAL,
            "key_observations": TEXT,  # a JSON list
            "model_used": TEXT,
            "raw_response": TEXT,
            "created_at": TIMESTAMP,
        },
        key=("analysis_id",),
        newest=("date", "created_at"),
        cluster=("ticker", "recommendation"),
    ),
    "agent_recommendations": Table(
        columns={
            "rec_id": TEXT,
            "ticker": TEXT,
            "date": DATE,
            "action": TEXT,
            "rationale": TEXT,
            "confidence_score": REAL,
            "entry_price": REAL,
            "stop_loss": REAL,
            "take_profit": REAL,
            "time_horizon": TEXT,
            "agent_trace": TEXT,  # a JSON list of the steps the agent took
            "created_at": TIMESTAMP,
        },
        key=("rec_id",),
        newest=("date", "created_at"),
        cluster=("ticker", "action"),
    ),
}
