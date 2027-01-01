import pytest

from signaldeck import config, steps, storage
from signaldeck.__main__ import main
from signaldeck.storage.tables import TABLES


def test_a_run_on_sample_data_fills_every_table(sample_data):
    for table in TABLES:
        assert {row["ticker"] for row in storage.read(table, limit=5000)} == {
            "AAPL",
            "MSFT",
            "GOOGL",
        }


def test_a_second_run_on_the_same_day_adds_no_rows(sample_data):
    before = {table: len(storage.read(table, limit=5000)) for table in TABLES}
    assert main(["--tickers", "AAPL", "MSFT", "GOOGL"]) == 0
    assert {table: len(storage.read(table, limit=5000)) for table in TABLES} == before


def test_one_failure_does_not_stop_the_others(monkeypatch, capsys):
    def only_msft(ticker):
        if ticker == "AAPL":
            raise RuntimeError("no answer")
        return 1

    monkeypatch.setitem(steps.STEPS, "prices", only_msft)
    assert main(["--steps", "prices", "news", "--tickers", "aapl", "msft"]) == 1
    assert "prices did not work for AAPL" in capsys.readouterr().err
    assert storage.read("news_articles", "AAPL")


def test_ingest_runs_only_the_four_sources(monkeypatch):
    ran = []
    for name in steps.STEPS:
        monkeypatch.setitem(steps.STEPS, name, lambda ticker, name=name: ran.append(name) or 1)
    main(["--steps", "ingest", "--tickers", "AAPL"])
    assert ran == ["prices", "news", "social", "fundamentals"]


def test_an_unknown_step_is_refused(capsys):
    with pytest.raises(SystemExit):
        main(["--steps", "magic"])
    assert "invalid choice" in capsys.readouterr().err


def test_sample_data_is_on_only_without_a_key(monkeypatch):
    assert config.uses_sample_data()
    monkeypatch.setattr(config, "ALPHA_VANTAGE_API_KEY", "a-key")
    assert not config.uses_sample_data()
