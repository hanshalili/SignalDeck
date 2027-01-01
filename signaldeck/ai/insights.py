"""A short explanation of the signal in plain sentences."""

from pydantic import BaseModel, Field

from signaldeck import storage
from signaldeck.ai import models
from signaldeck.log import log

INSTRUCTIONS = """You explain stock signals to someone who is not a trader.
Use only the facts you are given. Do not add news, events or numbers of your own.
Write plain sentences, without jargon or formatting. If something is unknown, say so."""


class Insight(BaseModel):
    what_is_happening: str = Field(description="One or two sentences on price, trend and RSI")
    why_signal_changed: str = Field(description="One sentence on what drives the signal")
    bull_case: str = Field(description="One or two sentences on what would support a rise")
    bear_case: str = Field(description="One or two sentences on what would confirm a fall")
    summary: str = Field(description="One sentence that sums it up")


def write(ticker: str) -> dict:
    """Write and save the explanation for the newest signal."""
    facts = models.facts(ticker)
    signal = storage.latest("signal_history", ticker)
    insight, author = None, "rules"
    if models.chat_model():
        try:
            insight, author = models.ask(INSTRUCTIONS, facts, Insight), models.model_name()
        except Exception as error:
            log.warning("{}: {} gave no explanation ({})", ticker, models.model_name(), error)
    insight = insight or from_rules(ticker, storage.latest("processed_features", ticker), signal)
    row = {
        "insight_id": storage.stable_id("insight", ticker, signal["date"]),
        "ticker": ticker,
        "date": signal["date"],
        "signal_ref": signal["signal_id"],
        "model_used": author,
        "raw_response": insight.model_dump_json(),
        **insight.model_dump(),
    }
    storage.save("llm_insights", [row])
    return row


def from_rules(ticker: str, indicators: dict, signal: dict) -> Insight:
    """The same five fields, filled in from the numbers."""
    trend, momentum, sentiment = (
        signal[f"{vote}_signal"] for vote in ("trend", "momentum", "sentiment")
    )
    rsi = indicators["rsi_14"]
    heat = (
        "RSI is not known yet"
        if rsi is None
        else f"RSI is {rsi:.0f}, which is "
        + ("high" if rsi > 70 else "low" if rsi < 30 else "in the normal range")
    )
    return Insight(
        what_is_happening=f"{ticker} closed at ${indicators['close']:.2f}. {heat}.",
        why_signal_changed=signal["supporting_reason"],
        bull_case=(
            f"A rise needs trend, momentum and sentiment to point up. "
            f"Bullish now: {_listed('bullish', trend, momentum, sentiment)}."
        ),
        bear_case=(
            f"A fall needs them to point down. "
            f"Bearish now: {_listed('bearish', trend, momentum, sentiment)}."
        ),
        summary=(
            f"The signal is {signal['signal']} with {signal['confidence_score']:.0%} confidence, "
            f"and volatility is {signal['volatility_signal']}."
        ),
    )


def _listed(side: str, trend: str, momentum: str, sentiment: str) -> str:
    votes = {"trend": trend, "momentum": momentum, "sentiment": sentiment}
    return ", ".join(name for name, vote in votes.items() if vote == side) or "none of them"
