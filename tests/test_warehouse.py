"""The BigQuery backend and the dbt models, on DuckDB instead of Google Cloud.

The pipeline writes its tables through the real backend, and dbt builds the real models on top of
them. Only Google's own service is missing.
"""

import re
from pathlib import Path

import duckdb
import pytest

from signaldeck import config, storage
from signaldeck.__main__ import main
from signaldeck.analysis import events

bigquery = pytest.importorskip("google.cloud.bigquery", reason="needs: uv sync --all-extras")
dbt = pytest.importorskip("dbt.cli.main")

DBT_PROJECT = Path(__file__).parent.parent / "dbt"
COMPANIES = ["AAPL", "MSFT"]
TYPES = {"STRING": "text", "FLOAT64": "double", "INT64": "bigint", "DATE": "date"}


class DuckClient:
    """The parts of Google's client that the backend uses, on a DuckDB file."""

    def __init__(self, path: Path):
        self.database = duckdb.connect(str(path))

    def create_dataset(self, name, exists_ok):
        pass

    def create_table(self, table, exists_ok):
        columns = [f"{f.name} {TYPES.get(f.field_type, 'timestamptz')}" for f in table.schema]
        self.query(f"create table if not exists `{table}` ({', '.join(columns)})")

    def load_table_from_json(self, rows, name, job_config):
        self.create_table(bigquery.Table(name, schema=job_config.schema), exists_ok=False)
        for row in rows:
            values = ", ".join(f"${column}" for column in row)
            self.database.execute(f"insert into {name.split('.')[-1]} values ({values})", row)
        return self

    def query(self, sql, job_config=None):
        sql = re.sub(r"`[^`]*\.(\w+)`", r"\1", sql).replace("@", "$")
        values = {p.name: p.value for p in job_config.query_parameters} if job_config else {}
        self.answer = self.database.execute(sql, values)
        return self

    def result(self):
        columns = [column[0] for column in self.answer.description or []]
        return [dict(zip(columns, row, strict=True)) for row in self.answer.fetchall()]

    def delete_table(self, name, not_found_ok):
        self.query(f"drop table if exists `{name}`")


@pytest.fixture
def warehouse(tmp_path, monkeypatch):
    from signaldeck.storage import bigquery as backend

    path = tmp_path / "warehouse.duckdb"
    client = DuckClient(path)
    monkeypatch.setattr(config, "STORAGE_BACKEND", "bigquery")
    monkeypatch.setattr(config, "GCP_PROJECT_ID", "a-project")
    monkeypatch.setattr(backend, "_client", lambda: client)
    monkeypatch.setenv("DUCKDB_PATH", str(path))
    return client


def count(client: DuckClient) -> dict[str, int]:
    tables = client.query("select table_name from duckdb_tables()").result()
    names = sorted(row["table_name"] for row in tables)
    return {n: client.query(f"select count(*) as rows from {n}").result()[0]["rows"] for n in names}


def test_rows_are_replaced_not_repeated(warehouse):
    storage.create_tables()
    row = {"ticker": "AAPL", "date": "2026-05-14", "close": 100.0}
    storage.save("stock_prices", [row, row | {"date": "2026-05-13"}])
    storage.save("stock_prices", [row | {"close": 101.0}])
    saved = storage.read("stock_prices", "AAPL")
    assert [(day["date"], day["close"]) for day in saved] == [
        ("2026-05-14", 101.0),
        ("2026-05-13", 100.0),
    ]
    assert len(storage.read("stock_prices", "AAPL", since="2026-05-14")) == 1
    assert storage.read("stock_prices", "MSFT") == []


def test_the_pipeline_and_the_models_fit_together(warehouse, tmp_path):
    assert main(["--tickers", *COMPANIES]) == 0
    tables = count(warehouse)
    assert main(["--tickers", *COMPANIES]) == 0
    assert count(warehouse) == tables  # no second copy of a row, and no staging table left behind

    indicators = {ticker: storage.latest("processed_features", ticker) for ticker in COMPANIES}
    found = [event for ticker in COMPANIES for event in events.find(ticker)]
    warehouse.database.close()
    folders = [f"--project-dir={DBT_PROJECT}", f"--profiles-dir={DBT_PROJECT}"]
    output = [f"--target-path={tmp_path}", f"--log-path={tmp_path}"]
    outcome = dbt.dbtRunner().invoke(["build", "--target=duckdb", "--quiet", *folders, *output])
    assert outcome.success, outcome.exception or outcome.result

    with duckdb.connect(str(tmp_path / "warehouse.duckdb")) as database:
        newest = database.sql(
            "select ticker, signal, round(volatility, 4) from main_marts.company_performance"
            " join main_marts.volatility_analysis using (ticker, price_date)"
            " where signal is not null order by ticker"
        ).fetchall()
        catalysts = database.sql("select count(*) from main_marts.catalyst_tracking").fetchall()
    assert [row[0] for row in newest] == COMPANIES
    assert [row[2] for row in newest] == [indicators[t]["volatility_20d"] for t in COMPANIES]
    assert catalysts == [(len(found),)]
