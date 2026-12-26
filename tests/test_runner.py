from datetime import datetime, timedelta, timezone
from graphlib import CycleError

import pytest
from sqlalchemy import select, text

from app.models import RunLog, TaskConfig, TaskDependency
from pipeline import control
from pipeline.run import parse_args, pipeline_lock, run

CUTOFF = datetime(2030, 1, 1, tzinfo=timezone.utc)
HANDLER_NAMES = (
    "extract", "silver_trades", "dim_stock", "dim_trader", "dim_date", "fact_daily_trades",
)


@pytest.fixture(autouse=True)
def clean_run_log(engine):
    """The runner commits for real, so each test removes what it logged."""
    yield
    with engine.begin() as connection:
        connection.execute(text("TRUNCATE etl.run_log"))


def fake_handlers(failing=(), calls=None) -> dict:
    """A handler for every task. The tasks named in `failing` raise."""
    def handle(context):
        name = context.task.task_name
        if calls is not None:
            calls.append(name)
        if name in failing:
            raise RuntimeError("boom")
        return control.TaskResult(rows_read=1, rows_written=1)

    return dict.fromkeys(HANDLER_NAMES, handle)


def statuses(engine) -> dict[str, str]:
    query = select(RunLog.task_name, RunLog.status).order_by(RunLog.run_id)
    with engine.connect() as connection:
        return {row.task_name: row.status for row in connection.execute(query)}


def test_dependencies_run_first(engine):
    calls = []
    assert run(engine, fake_handlers(calls=calls), cutoff=CUTOFF) == 0

    tasks, links = control.read_config(engine)
    assert sorted(calls) == [task.task_name for task in tasks]
    for link in links:
        assert calls.index(link.depends_on) < calls.index(link.task_name)


def test_a_cycle_is_an_error():
    with pytest.raises(CycleError):
        control.run_order({"a": {"b"}, "b": {"a"}})


def test_a_task_waits_for_an_inactive_dependency():
    tasks = [
        TaskConfig(task_name="off", layer="BRONZE", is_active=False),
        TaskConfig(task_name="next", layer="SILVER", is_active=True),
    ]
    links = [TaskDependency(task_name="next", depends_on="off")]
    selected, waits_for = control.select_tasks(tasks, links)
    assert list(selected) == ["next"]
    assert waits_for == {"next": {"off"}}
    assert control.run_order(waits_for) == ["next"]


def test_a_failure_skips_only_what_depends_on_it(engine):
    handlers = fake_handlers(failing={"bronze.stocks"})
    assert run(engine, handlers, cutoff=CUTOFF) == 1

    result = statuses(engine)
    assert result.pop("bronze.stocks") == "FAILED"
    skipped = {name for name, status in result.items() if status == "SKIPPED"}
    assert skipped == {"silver.trades", "gold.dim_stock", "gold.fact_daily_trades"}
    assert set(result.values()) == {"SUCCESS", "SKIPPED"}


def test_only_a_success_moves_the_watermark(engine):
    later = CUTOFF + timedelta(days=1)
    run(engine, fake_handlers(), cutoff=CUTOFF, layer="BRONZE")
    failing = fake_handlers(failing={"bronze.trades"})
    run(engine, failing, cutoff=later, layer="BRONZE")

    assert control.last_watermark(engine, "bronze.trades") == CUTOFF
    assert control.last_watermark(engine, "bronze.orders") == later
    assert control.last_watermark(engine, "bronze.stocks") is None  # a FULL load


def test_missing_handlers_are_logged_not_raised(engine):
    assert run(engine, {}, cutoff=CUTOFF) == 1
    assert set(statuses(engine).values()) == {"FAILED", "SKIPPED"}


def test_a_layer_runs_on_its_own(engine):
    layer = parse_args(["--layer", "silver"]).layer
    assert run(engine, fake_handlers(), cutoff=CUTOFF, layer=layer) == 0
    assert statuses(engine) == {"silver.trades": "SUCCESS"}


def test_a_second_run_exits_while_the_lock_is_held(engine):
    with pipeline_lock(engine) as locked:
        assert locked
        assert run(engine, fake_handlers(), cutoff=CUTOFF) == 1
    assert statuses(engine) == {}
    assert run(engine, fake_handlers(), cutoff=CUTOFF) == 0  # the lock was released
