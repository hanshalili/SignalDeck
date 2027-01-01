"""The tables in one local SQLite file."""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from signaldeck import config
from signaldeck.storage.tables import INTEGER, REAL, TABLES, TEXT


@contextmanager
def _connection() -> Iterator[sqlite3.Connection]:
    path = Path(config.SQLITE_DB_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def create_tables() -> None:
    with _connection() as connection:
        for name, table in TABLES.items():
            columns = [
                f"{column} {kind if kind in (REAL, INTEGER) else TEXT}"
                for column, kind in table.columns.items()
            ]
            columns.append(f"PRIMARY KEY ({', '.join(table.key)})")
            connection.execute(f"CREATE TABLE IF NOT EXISTS {name} ({', '.join(columns)})")


def save(table: str, rows: list[dict]) -> None:
    columns = list(TABLES[table].columns)
    with _connection() as connection:
        connection.executemany(
            f"INSERT OR REPLACE INTO {table} ({', '.join(columns)}) "
            f"VALUES ({', '.join(':' + column for column in columns)})",
            rows,
        )


def read(table: str, ticker: str | None, limit: int, since: str | None) -> list[dict]:
    newest = TABLES[table].newest
    conditions, values = [], []
    if ticker:
        conditions.append("ticker = ?")
        values.append(ticker)
    if since:
        conditions.append(f"{newest[0]} >= ?")
        values.append(since)
    where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
    order = ", ".join(f"{column} DESC" for column in newest)
    try:
        with _connection() as connection:
            rows = connection.execute(
                f"SELECT * FROM {table} {where} ORDER BY {order} LIMIT ?", [*values, limit]
            )
            return [dict(row) for row in rows]
    except sqlite3.OperationalError as error:
        if "no such table" in str(error):  # the pipeline has not run yet
            return []
        raise
