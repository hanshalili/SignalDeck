"""Read and write the tables, in a local SQLite file or in BigQuery.

Both backends offer the same three functions, so the rest of the code never asks which is in use.
"""

import uuid
from datetime import UTC, datetime
from types import ModuleType

from signaldeck import config
from signaldeck.storage.tables import TABLES


def _backend() -> ModuleType:
    if config.STORAGE_BACKEND == "sqlite":
        from signaldeck.storage import sqlite

        return sqlite
    if config.STORAGE_BACKEND == "bigquery":
        from signaldeck.storage import bigquery

        return bigquery
    raise ValueError(f"STORAGE_BACKEND is {config.STORAGE_BACKEND!r}. Use sqlite or bigquery.")


def create_tables() -> None:
    """Make the tables that do not exist yet."""
    _backend().create_tables()


def save(table: str, rows: list[dict]) -> int:
    """Add the rows, replacing any with the same key. Returns how many were saved."""
    spec = TABLES[table]
    written_at = next(c for c in ("ingested_at", "created_at", "scored_at") if c in spec.columns)
    complete = [
        {column: row.get(column) for column in spec.columns} | {written_at: now()} for row in rows
    ]
    # The last one wins when two rows share a key, because BigQuery refuses to merge both.
    unique = {tuple(row[column] for column in spec.key): row for row in complete}
    if unique:
        _backend().save(table, list(unique.values()))
    return len(unique)


def read(
    table: str, ticker: str | None = None, limit: int = 100, since: str | None = None
) -> list[dict]:
    """Rows of a table, newest first. Dates come back as text, such as 2026-05-14."""
    return _backend().read(table, ticker, limit, since)


def latest(table: str, ticker: str) -> dict | None:
    """The newest row for one company, or None."""
    rows = read(table, ticker, limit=1)
    return rows[0] if rows else None


def now() -> str:
    return utc_text(datetime.now(UTC))


def utc_text(moment: datetime) -> str:
    """The same spelling for every time, so that sorting the text sorts the times."""
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def stable_id(*parts: object) -> str:
    """The same parts always give the same id, so a second run replaces a row, not repeats it."""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, "|".join(map(str, parts))))
