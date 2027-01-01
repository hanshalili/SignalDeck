"""The AI steps, against a small stand-in for OpenAI and Claude that runs on this computer.

It answers in each provider's own format, so these tests cover everything except the real model.
"""

import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread

import pytest

from signaldeck import config, storage
from signaldeck.ai import agent, analysis, insights, models

PROVIDERS = ["openai", "anthropic"]

INSIGHT = {
    "what_is_happening": "The price is steady.",
    "why_signal_changed": "Nothing changed.",
    "bull_case": "A strong quarter.",
    "bear_case": "A weak quarter.",
    "summary": "Quiet for now.",
}
ANALYSIS = {
    "recommendation": "BUY",
    "sentiment": "bullish",
    "trend": "uptrend",
    "risk_level": "low",
    "confidence": "high",
    "price_target": 160.5,
    "key_observations": ["Prices rise", "Headlines are good"],
}
TRADE = {
    "action": "BUY",
    "rationale": "Prices and headlines agree.",
    "confidence_score": 0.7,
    "entry_price": 150.0,
    "stop_loss": 140.0,
    "take_profit": 170.0,
    "time_horizon": "short",
}


class StandIn:
    """Gives the prepared answers in order and keeps every request it got."""

    def __init__(self):
        self.answers, self.requests = [], []
        stand_in = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = self.rfile.read(int(self.headers["content-length"]))
                stand_in.requests.append(json.loads(body))
                answer, number = stand_in.answers.pop(0), len(stand_in.requests)
                refused = isinstance(answer, int)
                self.send_response(answer if refused else 200)
                self.send_header("content-type", "application/json")
                self.end_headers()
                reply = {} if refused else wrap(self.path, answer, number)
                self.wfile.write(json.dumps(reply).encode())

            def log_message(self, *args):
                pass

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        self.address = f"http://127.0.0.1:{self.server.server_port}"
        Thread(target=self.server.serve_forever, args=(0.01,), daemon=True).start()


def wrap(path: str, answer: dict, number: int) -> dict:
    """The answer in the format of the address that was asked. {"tool": ...} is a tool call."""
    tool, text = answer.get("tool"), json.dumps(answer)
    arguments = answer.get("input", {})
    if path.endswith("/messages"):
        block = (
            {"type": "tool_use", "id": f"call_{number}", "name": tool, "input": arguments}
            if tool
            else {"type": "text", "text": text}
        )
        return {
            "id": f"answer_{number}",
            "type": "message",
            "role": "assistant",
            "model": "stand-in",
            "content": [block],
            "stop_reason": "tool_use" if tool else "end_turn",
            "usage": {"input_tokens": 1, "output_tokens": 1},
        }
    if path.endswith("/responses"):
        item = (
            {
                "type": "function_call",
                "call_id": f"call_{number}",
                "name": tool,
                "arguments": json.dumps(arguments),
            }
            if tool
            else {
                "type": "message",
                "role": "assistant",
                "status": "completed",
                "content": [{"type": "output_text", "text": text, "annotations": []}],
            }
        )
        return {
            "id": f"answer_{number}",
            "object": "response",
            "created_at": 0,
            "model": "stand-in",
            "status": "completed",
            "output": [{"id": f"item_{number}", **item}],
            "parallel_tool_calls": False,
            "tool_choice": "auto",
            "tools": [],
        }
    message = {"role": "assistant", "content": text}
    return {
        "id": f"answer_{number}",
        "object": "chat.completion",
        "created": 0,
        "model": "stand-in",
        "choices": [{"index": 0, "message": message, "finish_reason": "stop"}],
    }


@pytest.fixture(params=PROVIDERS)
def model(request, monkeypatch, sample_data):
    stand_in = StandIn()
    monkeypatch.setattr(config, f"{request.param.upper()}_API_KEY", "a-key")
    for name in ("OPENAI_BASE_URL", "OPENAI_API_BASE"):
        monkeypatch.setenv(name, f"{stand_in.address}/v1")
    for name in ("ANTHROPIC_BASE_URL", "ANTHROPIC_API_URL"):
        monkeypatch.setenv(name, stand_in.address)
    for name in ("NO_PROXY", "no_proxy"):
        monkeypatch.setenv(name, "127.0.0.1")
    yield stand_in
    stand_in.server.shutdown()


def test_insight_is_saved_in_the_models_words(model):
    model.answers = [INSIGHT]
    insights.write("AAPL")
    saved = storage.latest("llm_insights", "AAPL")
    assert {name: saved[name] for name in INSIGHT} == INSIGHT
    assert saved["model_used"] == models.model_name()


def test_analysis_is_saved_with_its_target(model):
    model.answers = [ANALYSIS]
    analysis.write("AAPL")
    saved = storage.latest("llm_analysis", "AAPL")
    assert (saved["recommendation"], saved["price_target"]) == ("BUY", 160.5)
    assert json.loads(saved["key_observations"]) == ANALYSIS["key_observations"]


def test_the_model_gets_the_facts_and_the_shape_of_the_answer(model):
    model.answers = [ANALYSIS]
    analysis.write("AAPL")
    request = json.dumps(model.requests[0])
    close = storage.latest("processed_features", "AAPL")["close"]
    assert f"close: {close}" in request
    assert '"enum": ["BUY", "HOLD", "SELL"]' in request


def test_agent_looks_things_up_before_it_answers(model):
    model.answers = [
        {"tool": "read_prices", "input": {"ticker": "AAPL", "days": 5}},
        {"tool": "calculate", "input": {"expression": "150 * 1.1"}},
        TRADE,
    ]
    agent.recommend("AAPL")
    saved = storage.latest("agent_recommendations", "AAPL")
    assert (saved["action"], saved["take_profit"]) == ("BUY", 170.0)
    assert [step["tool"] for step in json.loads(saved["agent_trace"])] == [
        "read_prices",
        "calculate",
    ]
    newest = storage.latest("stock_prices", "AAPL")
    assert str(newest["close"]) in json.dumps(model.requests[1])
    assert "165.0" in json.dumps(model.requests[2])


def test_agent_stops_when_it_never_reaches_an_answer(model):
    model.answers = [{"tool": "read_news", "input": {"ticker": "AAPL"}}] * 50
    agent.recommend("AAPL")
    assert len(model.requests) == agent.MOST_MODEL_CALLS
    assert json.loads(storage.latest("agent_recommendations", "AAPL")["agent_trace"]) == []


@pytest.mark.parametrize("answer", [400, {"recommendation": "MAYBE"}])
def test_a_bad_answer_falls_back_to_the_rules(model, answer):
    model.answers = [answer] * 3
    insights.write("AAPL")
    analysis.write("AAPL")
    agent.recommend("AAPL")
    signal = storage.latest("signal_history", "AAPL")["signal"].upper()
    assert storage.latest("llm_insights", "AAPL")["model_used"] == "rules"
    assert storage.latest("llm_analysis", "AAPL")["recommendation"] == signal
    assert storage.latest("agent_recommendations", "AAPL")["action"] == signal


def test_without_a_key_all_three_follow_the_signal(sample_data):
    for ticker in ("AAPL", "MSFT", "GOOGL"):
        signal = storage.latest("signal_history", ticker)["signal"].upper()
        assert storage.latest("llm_analysis", ticker)["recommendation"] == signal
        assert storage.latest("agent_recommendations", ticker)["action"] == signal


@pytest.mark.parametrize(
    ("expression", "result"),
    [("185 * 1.08", 199.8), ("(200 - 185) / 185", 0.0811), ("-3 + 5", 2)],
)
def test_calculator(expression, result):
    assert agent.evaluate(expression) == pytest.approx(result, abs=0.0001)


@pytest.mark.parametrize(
    "expression", ["__import__('os').getcwd()", "9 ** 9", "x + 1", "'a' * 3", ""]
)
def test_calculator_refuses_anything_but_arithmetic(expression):
    assert "could not be worked out" in agent.calculate.invoke({"expression": expression})
