import pytest

from signaldeck import config, storage


def price(day: str, close: float = 100.0, ticker: str = "AAPL") -> dict:
    return {"ticker": ticker, "date": day, "close": close, "source": "sample"}


def test_rows_come_back_newest_first_in_whatever_order_they_were_saved():
    storage.save("stock_prices", [price("2026-05-14"), price("2026-05-12"), price("2026-05-13")])
    days = [row["date"] for row in storage.read("stock_prices", "AAPL")]
    assert days == ["2026-05-14", "2026-05-13", "2026-05-12"]


def test_saving_again_replaces_the_row():
    storage.save("stock_prices", [price("2026-05-14", 100)])
    storage.save("stock_prices", [price("2026-05-14", 101)])
    assert [row["close"] for row in storage.read("stock_prices")] == [101]


def test_the_last_of_two_rows_with_one_key_wins():
    assert storage.save("stock_prices", [price("2026-05-14", 1), price("2026-05-14", 2)]) == 1
    assert storage.latest("stock_prices", "AAPL")["close"] == 2


def test_reading_by_company_by_date_and_by_number():
    days = ["2026-05-12", "2026-05-13", "2026-05-14"]
    storage.save("stock_prices", [price(day, ticker=t) for day in days for t in ("AAPL", "MSFT")])
    assert len(storage.read("stock_prices")) == 6
    assert len(storage.read("stock_prices", "MSFT")) == 3
    assert len(storage.read("stock_prices", "MSFT", since="2026-05-13")) == 2
    assert len(storage.read("stock_prices", "MSFT", limit=1)) == 1


def test_nothing_stored_yet():
    assert storage.read("stock_prices", "AAPL") == []
    assert storage.latest("stock_prices", "AAPL") is None
    assert storage.save("stock_prices", []) == 0


def test_a_backend_that_does_not_exist(monkeypatch):
    monkeypatch.setattr(config, "STORAGE_BACKEND", "postgres")
    with pytest.raises(ValueError, match="Use sqlite or bigquery"):
        storage.create_tables()
