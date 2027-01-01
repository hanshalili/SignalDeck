import runpy
from pathlib import Path

import pytest

from signaldeck import config
from signaldeck.steps import STEPS

SCHEDULE = Path(__file__).parent.parent / "dags" / "signaldeck_daily.py"


@pytest.mark.parametrize(
    ("backend", "last"),
    [("sqlite", []), ("bigquery", ["build_models"])],
    ids=["sqlite", "bigquery"],
)
def test_the_schedule_runs_every_step_in_order(monkeypatch, tmp_path, backend, last):
    monkeypatch.setenv("AIRFLOW_HOME", str(tmp_path))
    pytest.importorskip("airflow.sdk", reason="needs: uv sync --all-extras")
    monkeypatch.setattr(config, "STORAGE_BACKEND", backend)
    dag = runpy.run_path(str(SCHEDULE))["signaldeck_daily"]()
    order = [task.task_id for task in dag.topological_sort()]
    assert order == ["create_tables", *STEPS, *last, "report_failure"]
    assert dag.get_task("report_failure").upstream_task_ids == set(order[:-1])
