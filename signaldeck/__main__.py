"""Run the pipeline from the command line: python -m signaldeck --help"""

import argparse
import sys

from rich.console import Console
from rich.table import Table

from signaldeck import config, storage
from signaldeck.steps import INGEST, STEPS, StepFailed, run_step

COLORS = {"BUY": "green", "SELL": "red", "HOLD": "yellow"}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="signaldeck", description="Collect market data and turn it into signals."
    )
    parser.add_argument(
        "--steps",
        nargs="+",
        choices=["all", "ingest", *STEPS],
        default=["all"],
        help="which steps to run, in order (ingest runs the first four)",
        metavar="STEP",
    )
    parser.add_argument(
        "--tickers",
        nargs="+",
        default=config.TICKERS,
        help="stock symbols, such as AAPL MSFT (default: TICKERS from .env)",
        metavar="TICKER",
    )
    arguments = parser.parse_args(argv)
    tickers = [ticker.upper() for ticker in arguments.tickers]
    wanted = {"all": list(STEPS), "ingest": INGEST}
    steps = [step for name in arguments.steps for step in wanted.get(name, [name])]

    storage.create_tables()
    problems = []
    for step in steps:
        try:
            run_step(step, tickers)
        except StepFailed as problem:
            problems.append(str(problem))
    print_summary(tickers)
    for problem in problems:
        print(problem, file=sys.stderr)
    return 1 if problems else 0


def print_summary(tickers: list[str]) -> None:
    data = "sample data" if config.uses_sample_data() else "real data"
    table = Table("Company", "Close", "Signal", "Analysis", "Agent", title=f"SignalDeck, {data}")
    for ticker in tickers:
        indicators = storage.latest("processed_features", ticker) or {}
        opinions = [
            (storage.latest("signal_history", ticker) or {}).get("signal"),
            (storage.latest("llm_analysis", ticker) or {}).get("recommendation"),
            (storage.latest("agent_recommendations", ticker) or {}).get("action"),
        ]
        words = [(opinion or "-").upper() for opinion in opinions]
        close = f"${indicators['close']:.2f}" if indicators else "-"
        table.add_row(ticker, close, *(f"[{COLORS.get(w, 'dim')}]{w}[/]" for w in words))
    Console().print(table)


if __name__ == "__main__":
    sys.exit(main())
