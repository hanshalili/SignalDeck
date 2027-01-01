"""The tables in Google BigQuery. Needs the `warehouse` extra and Google Cloud credentials."""

import json
import uuid
from datetime import UTC, date, datetime

from google.cloud import bigquery, storage

from signaldeck import config
from signaldeck.storage.tables import DATE, INTEGER, REAL, TABLES, TEXT, TIMESTAMP

_TYPES = {
    TEXT: "STRING",
    REAL: "FLOAT64",
    INTEGER: "INT64",
    DATE: "DATE",
    TIMESTAMP: "TIMESTAMP",
}


def _client() -> bigquery.Client:
    return bigquery.Client(project=config.GCP_PROJECT_ID)


def _full_name(table: str) -> str:
    return f"{config.GCP_PROJECT_ID}.{config.GCP_DATASET_ID}.{table}"


def _schema(table: str) -> list[bigquery.SchemaField]:
    return [bigquery.SchemaField(c, _TYPES[kind]) for c, kind in TABLES[table].columns.items()]


def create_tables() -> None:
    client = _client()
    client.create_dataset(f"{config.GCP_PROJECT_ID}.{config.GCP_DATASET_ID}", exists_ok=True)
    for name, spec in TABLES.items():
        table = bigquery.Table(_full_name(name), schema=_schema(name))
        table.time_partitioning = bigquery.TimePartitioning(field=spec.newest[0])
        table.clustering_fields = list(spec.cluster)
        client.create_table(table, exists_ok=True)


def save(table: str, rows: list[dict]) -> None:
    """Load the rows into a temporary table and merge it, so a second run replaces rows."""
    client = _client()
    came_from_a_source = "ingested_at" in TABLES[table].columns
    if config.GCS_BUCKET and came_from_a_source:
        _keep_raw_copy(table, rows)
    staging = f"{_full_name(table)}_staging_{uuid.uuid4().hex[:8]}"
    job = bigquery.LoadJobConfig(schema=_schema(table))
    try:
        client.load_table_from_json(rows, staging, job_config=job).result()
        client.query(merge_statement(table, staging)).result()
    finally:
        client.delete_table(staging, not_found_ok=True)


def merge_statement(table: str, staging: str) -> str:
    spec = TABLES[table]
    same_key = " AND ".join(f"kept.{column} = new.{column}" for column in spec.key)
    changes = ", ".join(f"{c} = new.{c}" for c in spec.columns if c not in spec.key)
    return (
        f"MERGE INTO `{_full_name(table)}` AS kept USING `{staging}` AS new ON {same_key} "
        f"WHEN MATCHED THEN UPDATE SET {changes} "
        f"WHEN NOT MATCHED THEN INSERT ({', '.join(spec.columns)}) "
        f"VALUES ({', '.join('new.' + column for column in spec.columns)})"
    )


def read(table: str, ticker: str | None, limit: int, since: str | None) -> list[dict]:
    spec = TABLES[table]
    conditions = []
    values = [bigquery.ScalarQueryParameter("limit", "INT64", limit)]
    if ticker:
        conditions.append("ticker = @ticker")
        values.append(bigquery.ScalarQueryParameter("ticker", "STRING", ticker))
    if since:
        kind = _TYPES[spec.columns[spec.newest[0]]]
        conditions.append(f"{spec.newest[0]} >= @since")
        values.append(bigquery.ScalarQueryParameter("since", kind, since))
    where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
    order = ", ".join(f"{column} DESC" for column in spec.newest)
    rows = _client().query(
        f"SELECT * FROM `{_full_name(table)}` {where} ORDER BY {order} LIMIT @limit",
        job_config=bigquery.QueryJobConfig(query_parameters=values),
    )
    return [
        {c: v.isoformat() if isinstance(v, date) else v for c, v in row.items()}
        for row in rows.result()
    ]


def _keep_raw_copy(table: str, rows: list[dict]) -> None:
    """Put the rows in Cloud Storage as well, one JSON object a line, before they are merged."""
    name = f"raw/{table}/{datetime.now(UTC):%Y-%m-%d}/{uuid.uuid4().hex}.ndjson"
    lines = "\n".join(json.dumps(row) for row in rows)
    bucket = storage.Client(project=config.GCP_PROJECT_ID).bucket(config.GCS_BUCKET)
    bucket.blob(name).upload_from_string(lines, content_type="application/x-ndjson")
