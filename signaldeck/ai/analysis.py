"""A second opinion on the signal: one recommendation with its risk and reasons."""

import json
from typing import Literal

from pydantic import BaseModel, Field

from signaldeck import storage
from signaldeck.ai import models
from signaldeck.log import log

INSTRUCTIONS = """You are a careful market analyst. Weigh the facts you are given about a company
and recommend buy, hold or sell. The signal from fixed rules is one fact among others, and you may
disagree with it. Use only these facts, and say so when they are too thin for a clear view."""


class Analysis(BaseModel):
    recommendation: Literal["BUY", "HOLD", "SELL"]
    sentiment: Literal["bullish", "neutral", "bearish"]
    trend: Literal["uptrend", "sideways", "downtrend"]
    risk_level: Literal["low", "medium", "high"]
    confidence: Literal["low", "medium", "high"]
    price_target: float | None = Field(description="Null when the facts do not support one")
    key_observations: list[str] = Field(description="Three to five short reasons")


def write(ticker: str) -> dict:
    """Write and save the analysis for the newest signal."""
    facts = models.facts(ticker)
    signal = storage.latest("signal_history", ticker)
    analysis, author = None, "rules"
    if models.chat_model():
        try:
            analysis, author = models.ask(INSTRUCTIONS, facts, Analysis), models.model_name()
        except Exception as error:
            log.warning("{}: {} gave no analysis ({})", ticker, models.model_name(), error)
    analysis = analysis or from_rules(
        storage.latest("processed_features", ticker),
        signal,
        storage.latest("fundamentals", ticker) or {},
    )
    row = {
        "analysis_id": storage.stable_id("analysis", ticker, signal["date"]),
        "ticker": ticker,
        "date": signal["date"],
        "model_used": author,
        "raw_response": analysis.model_dump_json(),
        **analysis.model_dump(),
        "key_observations": json.dumps(analysis.key_observations),
    }
    storage.save("llm_analysis", [row])
    return row


def from_rules(indicators: dict, signal: dict, company: dict) -> Analysis:
    """Without a language model the recommendation is the signal itself."""
    confidence = signal["confidence_score"]
    volatility = indicators["volatility_20d"] or 0
    reasons = signal["supporting_reason"].rstrip(".").split(". ")
    return Analysis(
        recommendation=signal["signal"].upper(),
        sentiment=signal["sentiment_signal"],
        trend={"bullish": "uptrend", "bearish": "downtrend"}.get(
            signal["trend_signal"], "sideways"
        ),
        risk_level="high" if volatility > 0.45 else "medium" if volatility > 0.25 else "low",
        confidence="high" if confidence >= 0.8 else "medium" if confidence >= 0.6 else "low",
        price_target=company.get("analyst_target"),
        key_observations=reasons,
    )
