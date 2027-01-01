"""Every test gets its own empty database, no keys and no network."""

import shutil
import socket

import pytest

from signaldeck import config, storage
from signaldeck.__main__ import main
from signaldeck.ai import models

KEYS = """ALPHA_VANTAGE_API_KEY NEWS_API_KEY REDDIT_CLIENT_ID REDDIT_CLIENT_SECRET
    OPENAI_API_KEY ANTHROPIC_API_KEY GCP_PROJECT_ID GCS_BUCKET"""


@pytest.fixture(autouse=True)
def clean_settings(tmp_path, monkeypatch):
    for key in KEYS.split():
        monkeypatch.setattr(config, key, "")
    monkeypatch.setattr(config, "STORAGE_BACKEND", "sqlite")
    monkeypatch.setattr(config, "SQLITE_DB_PATH", str(tmp_path / "test.db"))
    models.chat_model.cache_clear()
    storage.create_tables()


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    connect = socket.socket.connect

    def only_this_computer(self, address):
        if self.family in (socket.AF_INET, socket.AF_INET6) and address[0] != "127.0.0.1":
            raise AssertionError(f"a test tried to reach {address[0]}")
        return connect(self, address)

    monkeypatch.setattr(socket.socket, "connect", only_this_computer)


@pytest.fixture(scope="session")
def finished_run(tmp_path_factory):
    """The database after one run on sample data, made once because it takes a few seconds."""
    path = tmp_path_factory.mktemp("run") / "sample.db"
    with pytest.MonkeyPatch.context() as patch:
        for key in KEYS.split():
            patch.setattr(config, key, "")
        patch.setattr(config, "STORAGE_BACKEND", "sqlite")
        patch.setattr(config, "SQLITE_DB_PATH", str(path))
        patch.setattr(config, "TICKERS", ["AAPL", "MSFT", "GOOGL"])
        assert main([]) == 0
    return path


@pytest.fixture
def sample_data(finished_run):
    """A copy of that database for this test."""
    shutil.copy(finished_run, config.SQLITE_DB_PATH)
