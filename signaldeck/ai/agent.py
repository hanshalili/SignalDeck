"""An agent that looks things up before it recommends a trade.

The other two AI steps are handed the facts. This one is given tools and decides for itself which
prices and headlines to read and what to work out.
"""

import ast
import json
import operator
from typing import Literal

from langchain.agents import create_agent
from langchain.agents.middleware import ModelCallLimitMiddleware
from langchain.agents.structured_output import ProviderStrategy
from langchain_core.language_models import BaseChatModel
from langchain_core.tools import tool
from pydantic import BaseModel, Field

from signaldeck import storage
from signaldeck.ai import models
from signaldeck.log import log

INSTRUCTIONS = """You research one company and recommend a trade.
Read its prices and its news with your tools before you decide. Use the calculator for arithmetic.
Recommend BUY or SELL only when the evidence points one way, and HOLD otherwise.
Use only what the tools return. For HOLD, leave the entry price, stop loss and take profit empty."""

MOST_MODEL_CALLS = 8


class Recommendation(BaseModel):
    action: Literal["BUY", "HOLD", "SELL"]
    rationale: str = Field(description="One short paragraph that names the evidence")
    confidence_score: float = Field(description="From 0 to 1")
    entry_price: float | None
    stop_loss: float | None
    take_profit: float | None
    time_horizon: Literal["short", "medium", "long"]


@tool
def read_prices(ticker: str, days: int = 20) -> str:
    """Daily prices, newest first, and the latest indicators such as RSI and moving averages."""
    prices = storage.read("stock_prices", ticker, limit=min(days, 100))
    columns = ("date", "open", "high", "low", "close", "volume")
    return json.dumps(
        {
            "prices": [{column: day[column] for column in columns} for day in prices],
            "indicators": storage.latest("processed_features", ticker),
        }
    )


@tool
def read_news(ticker: str, limit: int = 10) -> str:
    """The newest headlines, each with a sentiment score from -1 to 1."""
    scores = storage.read("sentiment_scores", ticker, limit=1000)
    by_article = {row["article_id"]: row["compound"] for row in scores}
    articles = storage.read("news_articles", ticker, limit=min(limit, 50))
    return json.dumps(
        [
            {
                "published_at": article["published_at"],
                "title": article["title"],
                "score": by_article.get(article["article_id"]),
            }
            for article in articles
        ]
    )


@tool
def calculate(expression: str) -> str:
    """The result of simple arithmetic, for example 185 * 1.08."""
    try:
        return str(round(evaluate(expression), 4))
    except (ValueError, SyntaxError, ArithmeticError) as error:
        return f"That could not be worked out: {error}"


OPERATIONS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.USub: operator.neg,
}


def evaluate(expression: str) -> float:
    """Numbers with + - * / and brackets, and nothing else, so a model can never run code here."""

    def value(node: ast.expr) -> float:
        match node:
            case ast.Constant(value=int() | float() as number) if not isinstance(number, bool):
                return number
            case ast.BinOp(left=left, op=op, right=right) if type(op) in OPERATIONS:
                return OPERATIONS[type(op)](value(left), value(right))
            case ast.UnaryOp(op=ast.USub(), operand=operand):
                return -value(operand)
        raise ValueError("only numbers, + - * / and brackets are allowed")

    return value(ast.parse(expression.strip(), mode="eval").body)


def recommend(ticker: str) -> dict:
    """Ask the agent, and save what it recommends for the newest signal."""
    signal = storage.latest("signal_history", ticker)
    if not signal:
        raise LookupError(f"there is no signal for {ticker} yet, so run the signals step first")
    recommendation, steps = None, []
    if model := models.chat_model():
        try:
            recommendation, steps = research(ticker, model)
        except Exception as error:
            log.warning("{}: the agent gave no recommendation ({})", ticker, error)
    recommendation = recommendation or from_rules(signal)
    row = {
        "rec_id": storage.stable_id("recommendation", ticker, signal["date"]),
        "ticker": ticker,
        "date": signal["date"],
        "agent_trace": json.dumps(steps),
        **recommendation.model_dump(),
    }
    storage.save("agent_recommendations", [row])
    return row


def research(ticker: str, model: BaseChatModel) -> tuple[Recommendation, list[dict]]:
    """The agent's recommendation, and the lookups it made on the way."""
    agent = create_agent(
        model,
        tools=[read_prices, read_news, calculate],
        system_prompt=INSTRUCTIONS,
        response_format=ProviderStrategy(Recommendation),
        middleware=[ModelCallLimitMiddleware(run_limit=MOST_MODEL_CALLS, exit_behavior="error")],
    )
    result = agent.invoke({"messages": [("human", f"Should I buy, hold or sell {ticker}?")]})
    steps = [
        {"tool": call["name"], "input": call["args"]}
        for message in result["messages"]
        for call in getattr(message, "tool_calls", [])
    ]
    return result["structured_response"], steps


def from_rules(signal: dict) -> Recommendation:
    """Without a language model: trade the signal, risking 5% to gain 10%."""
    side = {"buy": 1, "hold": 0, "sell": -1}[signal["signal"]]
    close = storage.latest("stock_prices", signal["ticker"])["close"]
    return Recommendation(
        action=signal["signal"].upper(),
        rationale=signal["supporting_reason"],
        confidence_score=signal["confidence_score"],
        entry_price=close if side else None,
        stop_loss=round(close * (1 - 0.05 * side), 2) if side else None,
        take_profit=round(close * (1 + 0.10 * side), 2) if side else None,
        time_horizon="medium",
    )
