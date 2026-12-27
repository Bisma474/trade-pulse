"""The extract handler: a raw copy of one source table as Parquet."""
import re
from datetime import datetime

from sqlalchemy import URL

from app.core.config import REPO_ROOT, settings
from app.models import TaskConfig
from pipeline.control import TaskContext, TaskResult
from pipeline.spark import get_spark

SIMPLE_NAME = re.compile(r"[a-z_][a-z0-9_]*(\.[a-z_][a-z0-9_]*)?")
FETCH_SIZE = 10_000


def checked_name(name: str) -> str:
    """Names from task_config become part of the SQL, so allow only plain ones."""
    if not SIMPLE_NAME.fullmatch(name):
        raise ValueError(f"unsafe name in task_config: {name!r}")
    return name


def sql_time(moment: datetime) -> str:
    return f"TIMESTAMPTZ '{moment.isoformat()}'"


def build_query(task: TaskConfig, previous_watermark: datetime | None,
                cutoff: datetime) -> str:
    """All rows for a FULL load, or the rows since the last run for an INCREMENTAL one."""
    query = f"SELECT * FROM {checked_name(task.source_table)}"
    if task.load_type == "FULL":
        return query
    column = checked_name(task.watermark_column)
    query += f" WHERE {column} < {sql_time(cutoff)}"
    if previous_watermark:
        # The overlap catches rows that were committed late. Silver removes repeats.
        query += f" AND {column} >= {sql_time(previous_watermark - task.overlap)}"
    return query


def jdbc_options(url: URL) -> dict[str, str]:
    """Spark's connection settings for the database the runner is using."""
    address = URL.create(
        "jdbc:postgresql", host=url.host, port=url.port,
        database=url.database, query=url.query,
    )
    return {
        "url": address.render_as_string(),
        "user": url.username,
        "password": url.password,
        "driver": "org.postgresql.Driver",
    }


def read_query(url: URL, query: str):
    return (
        get_spark().read.format("jdbc")
        .options(**jdbc_options(url))
        .option("query", query)
        .option("fetchsize", FETCH_SIZE)
        .load()
    )


def output_path(context: TaskContext) -> str:
    """A relative LAKE_ROOT starts at the repo root."""
    folder = REPO_ROOT / settings.lake_root / context.task.target_path
    return str(folder / f"batch_id={context.batch_id}")


def extract(context: TaskContext) -> TaskResult:
    query = build_query(context.task, context.previous_watermark, context.cutoff)
    # persist: count and write then see the same rows.
    frame = read_query(context.engine.url, query).persist()
    try:
        rows = frame.count()
        frame.write.parquet(output_path(context))
    finally:
        frame.unpersist()
    return TaskResult(rows_read=rows, rows_written=rows)
