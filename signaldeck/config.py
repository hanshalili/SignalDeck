"""Settings, read from environment variables or from a .env file in the project folder."""

import os
from pathlib import Path

from dotenv import load_dotenv

PROJECT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT / ".env")


def _setting(name: str, default: str = "") -> str:
    """An empty variable counts as not set, because Docker Compose passes empty ones along."""
    return os.getenv(name) or default


TICKERS = _setting("TICKERS", "AAPL,MSFT,GOOGL,AMZN,META").upper().replace(",", " ").split()
LOG_LEVEL = _setting("LOG_LEVEL", "INFO").upper()

# Without an Alpha Vantage key, everything runs on sample data and nothing uses the network.
ALPHA_VANTAGE_API_KEY = _setting("ALPHA_VANTAGE_API_KEY")
NEWS_API_KEY = _setting("NEWS_API_KEY")
REDDIT_CLIENT_ID = _setting("REDDIT_CLIENT_ID")
REDDIT_CLIENT_SECRET = _setting("REDDIT_CLIENT_SECRET")
REDDIT_USER_AGENT = _setting("REDDIT_USER_AGENT", "SignalDeck/1.0")

# Without a key for a language model, the written analysis comes from the signal's own rules.
OPENAI_API_KEY = _setting("OPENAI_API_KEY")
OPENAI_MODEL = _setting("OPENAI_MODEL", "gpt-6-luna")
ANTHROPIC_API_KEY = _setting("ANTHROPIC_API_KEY")
ANTHROPIC_MODEL = _setting("ANTHROPIC_MODEL", "claude-haiku-5-5")

# "sqlite" keeps the tables in one local file. "bigquery" keeps them in Google Cloud.
STORAGE_BACKEND = _setting("STORAGE_BACKEND", "sqlite").lower()
SQLITE_DB_PATH = _setting("SQLITE_DB_PATH", str(PROJECT / "data" / "signaldeck.db"))
GCP_PROJECT_ID = _setting("GCP_PROJECT_ID")
GCP_DATASET_ID = _setting("GCP_DATASET_ID", "signaldeck")
GCS_BUCKET = _setting("GCS_BUCKET")


def uses_sample_data() -> bool:
    return not ALPHA_VANTAGE_API_KEY
