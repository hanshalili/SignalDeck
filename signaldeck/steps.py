"""The steps of the pipeline, in order. The command line and the Airflow schedule both use these."""

from collections.abc import Callable

from signaldeck.ai import agent, analysis, insights
from signaldeck.analysis import indicators, sentiment, signals
from signaldeck.ingest import fundamentals, news, prices, social
from signaldeck.log import log

INGEST = ["prices", "news", "social", "fundamentals"]

# Each step does its work for one company and returns what it saved, or how many rows it saved.
STEPS: dict[str, Callable[[str], dict | int]] = {
    "prices": prices.ingest,
    "news": news.ingest,
    "social": social.ingest,
    "fundamentals": fundamentals.ingest,
    "sentiment": sentiment.score_news,
    "indicators": indicators.compute,
    "signals": signals.decide,
    "insights": insights.write,
    "analysis": analysis.write,
    "agent": agent.recommend,
}


class StepFailed(Exception):
    """A step did not work for at least one company."""


def run_step(name: str, tickers: list[str]) -> None:
    """Run one step for every company. One that fails does not stop the others."""
    problems = []
    for ticker in tickers:
        try:
            result = STEPS[name](ticker)
        except Exception as error:
            log.error("{} {}: {}", name, ticker, error)
            problems.append(ticker)
        else:
            log.info("{} {}: {}", name, ticker, _in_short(result))
    if problems:
        raise StepFailed(f"{name} did not work for {', '.join(problems)}")


def _in_short(result: dict | int) -> str:
    if isinstance(result, int):
        return f"{result} rows"
    for column in ("summary", "recommendation", "action", "signal"):
        if column in result:
            return str(result[column])
    return f"close {result['close']}, RSI {result['rsi_14']}"
