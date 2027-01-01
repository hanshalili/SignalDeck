"""The pipeline as an Airflow schedule: every weekday at 20:00 in New York, after the market closes.

Runs and steps follow one another, because a free Alpha Vantage key allows one request a second. A
step that fails does not stop the ones after it, which then work with what is already stored.
"""

from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from airflow.sdk import TriggerRule, chain, dag, task

from signaldeck import config, storage
from signaldeck.steps import STEPS, run_step

DBT_PROJECT = Path(__file__).parent.parent / "dbt"


@task
def create_tables() -> None:
    storage.create_tables()


@task(trigger_rule=TriggerRule.ALL_DONE)
def run(step: str) -> None:
    run_step(step, config.TICKERS)


@task.bash(trigger_rule=TriggerRule.ALL_DONE)
def build_models() -> str:
    return f"dbt build --project-dir {DBT_PROJECT} --profiles-dir {DBT_PROJECT}"


@task(trigger_rule=TriggerRule.ONE_FAILED, retries=0)
def report_failure() -> None:
    """Without this, a day on which only an early step failed would be marked a success."""
    raise RuntimeError("at least one step failed")


@dag(
    schedule="0 20 * * 1-5",
    start_date=datetime(2026, 1, 1, tzinfo=ZoneInfo("America/New_York")),
    catchup=False,
    max_active_runs=1,
    default_args={"retries": 1, "retry_delay": timedelta(minutes=10)},
)
def signaldeck_daily() -> None:
    tasks = [create_tables(), *(run.override(task_id=step)(step) for step in STEPS)]
    if config.STORAGE_BACKEND == "bigquery":
        tasks.append(build_models())
    chain(*tasks)
    tasks >> report_failure()


signaldeck_daily()
