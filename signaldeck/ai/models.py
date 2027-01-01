"""Asking a language model, and what it is told about a company."""

from functools import cache

from langchain_core.language_models import BaseChatModel
from pydantic import BaseModel

from signaldeck import config, storage

INDICATORS = """close daily_return momentum_5d momentum_20d sma_5 sma_20 sma_50 rsi_14
    volatility_20d avg_sentiment_score social_bullish_pct"""
SIGNAL = "date signal confidence_score supporting_reason"
FIGURES = """sector pe_ratio forward_pe eps profit_margin beta analyst_target week52_high
    week52_low"""


@cache
def chat_model() -> BaseChatModel | None:
    """OpenAI or Claude, whichever has a key. None when neither has one."""
    if config.OPENAI_API_KEY:
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(model=config.OPENAI_MODEL, api_key=config.OPENAI_API_KEY)
    if config.ANTHROPIC_API_KEY:
        from langchain_anthropic import ChatAnthropic

        return ChatAnthropic(
            model=config.ANTHROPIC_MODEL, api_key=config.ANTHROPIC_API_KEY, max_tokens=8000
        )
    return None


def model_name() -> str:
    return config.OPENAI_MODEL if config.OPENAI_API_KEY else config.ANTHROPIC_MODEL


def ask[Answer: BaseModel](instructions: str, facts: str, answer: type[Answer]) -> Answer:
    """The model's answer, already checked against the fields and values that `answer` allows."""
    model = chat_model()
    if model is None:
        raise RuntimeError("no language model has a key")
    strict = model.with_structured_output(answer, method="json_schema")
    return strict.invoke([("system", instructions), ("human", facts)])


def facts(ticker: str) -> str:
    """Everything stored about a company that a written analysis may use."""
    indicators = storage.latest("processed_features", ticker)
    signals = storage.read("signal_history", ticker, limit=2)
    if not indicators or not signals:
        raise LookupError(f"there is no signal for {ticker} yet, so run the signals step first")
    signal, *earlier = signals
    company = storage.latest("fundamentals", ticker) or {}
    headlines = storage.read("news_articles", ticker, limit=5)
    parts = {
        f"{ticker} at the close of {indicators['date']}": _known(indicators, INDICATORS),
        "Signal from fixed rules": _known(signal, SIGNAL),
        "Signal before that": _known(earlier[0], SIGNAL) if earlier else [],
        "Company figures": _known(company, FIGURES),
        "Newest headlines": [article["title"] for article in headlines],
    }
    return "\n\n".join(
        "\n".join([title, *(f"- {line}" for line in lines or ["nothing known"])])
        for title, lines in parts.items()
    )


def _known(row: dict, columns: str) -> list[str]:
    return [f"{name}: {row[name]}" for name in columns.split() if row.get(name) is not None]
