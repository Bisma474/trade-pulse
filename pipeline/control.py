"""The control tables: what to run, and a record of what happened."""
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from graphlib import TopologicalSorter
from uuid import UUID

from sqlalchemy import Engine, func, insert, select, update
from sqlalchemy.orm import Session

from app.models import RunLog, TaskConfig, TaskDependency


@dataclass(frozen=True)
class TaskContext:
    """Everything a handler needs to run one task."""

    engine: Engine
    task: TaskConfig
    batch_id: UUID
    previous_watermark: datetime | None
    cutoff: datetime


@dataclass(frozen=True)
class TaskResult:
    """Row counts from a handler. The names match the run_log columns."""

    rows_read: int
    rows_written: int
    rows_rejected: int = 0


Handler = Callable[[TaskContext], TaskResult]


def read_config(engine: Engine) -> tuple[list[TaskConfig], list[TaskDependency]]:
    with Session(engine) as session:
        tasks = session.scalars(select(TaskConfig).order_by(TaskConfig.task_name))
        links = session.scalars(select(TaskDependency))
        return list(tasks), list(links)


def select_tasks(tasks: list[TaskConfig], links: list[TaskDependency],
                 layer: str | None = None):
    """Return the active tasks of a layer by name, and the names each one waits for.

    Without a layer, every task is selected. Dependencies on other layers are ignored,
    so that one layer can be run on its own.
    """
    in_layer = {task.task_name for task in tasks if layer in (None, task.layer)}
    selected = {
        task.task_name: task
        for task in tasks
        if task.is_active and task.task_name in in_layer
    }
    waits_for = {name: set() for name in selected}
    for link in links:
        if link.task_name in selected and link.depends_on in in_layer:
            waits_for[link.task_name].add(link.depends_on)
    return selected, waits_for


def run_order(waits_for: dict[str, set[str]]) -> list[str]:
    """Task names, dependencies first. Raises graphlib.CycleError on a cycle."""
    graph = {name: sorted(needed) for name, needed in waits_for.items()}
    ordered = TopologicalSorter(graph).static_order()
    # A dependency on an inactive task is in the graph, but is not run.
    return [name for name in ordered if name in waits_for]


def last_watermark(engine: Engine, task_name: str) -> datetime | None:
    """How far the newest successful run of a task got."""
    query = (
        select(RunLog.watermark_to)
        .where(RunLog.task_name == task_name, RunLog.status == "SUCCESS")
        .order_by(RunLog.run_id.desc())
        .limit(1)
    )
    with engine.connect() as connection:
        return connection.scalar(query)


def add_log(engine: Engine, batch_id: UUID, task_name: str, status: str, **values) -> int:
    """Insert a run_log row in its own transaction, so it is visible at once."""
    statement = (
        insert(RunLog)
        .values(batch_id=batch_id, task_name=task_name, status=status, **values)
        .returning(RunLog.run_id)
    )
    with engine.begin() as connection:
        return connection.scalar(statement)


def finish_log(engine: Engine, run_id: int, status: str, **values) -> None:
    statement = (
        update(RunLog)
        .where(RunLog.run_id == run_id)
        .values(status=status, finished_at=func.now(), **values)
    )
    with engine.begin() as connection:
        connection.execute(statement)
