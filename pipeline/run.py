"""Run the pipeline: python -m pipeline.run [--layer bronze]"""
import argparse
import logging
import sys
from contextlib import contextmanager
from dataclasses import asdict
from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import Engine, func, text

from app.db.session import make_engine
from pipeline import control
from pipeline.bronze import extract

logger = logging.getLogger("pipeline")

LOCK_KEY = "hashtext('tradepulse.pipeline')"
HANDLERS: dict[str, control.Handler] = {"extract": extract}


@contextmanager
def pipeline_lock(engine: Engine):
    """Yield True if this run now holds the lock, False if another run holds it.

    AUTOCOMMIT matters: the database ends a session that is idle in a transaction for
    1 minute, and the lock would go with it.
    """
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
        locked = connection.scalar(text(f"SELECT pg_try_advisory_lock({LOCK_KEY})"))
        try:
            yield locked
        finally:
            # The connection goes back to the pool, still open, so unlock by hand.
            if locked:
                connection.execute(text(f"SELECT pg_advisory_unlock({LOCK_KEY})"))


def database_cutoff(engine: Engine) -> datetime:
    """One upper time limit for every task, taken from the database clock."""
    with engine.connect() as connection:
        return connection.scalar(text("SELECT now() - INTERVAL '1 minute'"))


def watermarks(context: control.TaskContext) -> dict:
    """Only incremental tasks have a watermark."""
    if context.task.load_type != "INCREMENTAL":
        return {}
    return {
        "watermark_from": context.previous_watermark,
        "watermark_to": context.cutoff,
    }


def find_handler(handlers: dict, name: str) -> control.Handler:
    if name not in handlers:
        raise LookupError(f"no handler named {name!r}")
    return handlers[name]


def run_task(context: control.TaskContext, handlers: dict) -> str:
    """Run one task, record the outcome and return its status."""
    name = context.task.task_name
    run_id = control.add_log(context.engine, context.batch_id, name, "RUNNING")
    try:
        result = find_handler(handlers, context.task.handler)(context)
    except Exception as error:  # one failed task must not stop the others
        logger.exception("%s failed", name)
        control.finish_log(context.engine, run_id, "FAILED", error_message=str(error))
        return "FAILED"
    control.finish_log(
        context.engine, run_id, "SUCCESS", **asdict(result), **watermarks(context)
    )
    return "SUCCESS"


def skip_task(engine: Engine, batch_id: UUID, name: str) -> str:
    control.add_log(engine, batch_id, name, "SKIPPED", finished_at=func.now())
    return "SKIPPED"


def run_batch(engine: Engine, handlers: dict, cutoff: datetime,
              layer: str | None) -> dict[str, str]:
    """Run the selected tasks in dependency order. Return the status of each."""
    tasks, waits_for = control.select_tasks(*control.read_config(engine), layer)
    batch_id = uuid4()
    statuses = {}
    for name in control.run_order(waits_for):
        if any(statuses.get(needed) != "SUCCESS" for needed in waits_for[name]):
            statuses[name] = skip_task(engine, batch_id, name)
        else:
            watermark = control.last_watermark(engine, name)
            context = control.TaskContext(engine, tasks[name], batch_id, watermark, cutoff)
            statuses[name] = run_task(context, handlers)
        logger.info("%s %s", name, statuses[name])
    return statuses


def run(engine: Engine, handlers: dict, cutoff: datetime | None = None,
        layer: str | None = None) -> int:
    """Run the pipeline once. Return the exit code."""
    with pipeline_lock(engine) as locked:
        if not locked:
            logger.error("another run holds the lock")
            return 1
        cutoff = cutoff or database_cutoff(engine)
        statuses = run_batch(engine, handlers, cutoff, layer)
    return 0 if all(status == "SUCCESS" for status in statuses.values()) else 1


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--layer", type=str.upper, choices=["BRONZE", "SILVER", "GOLD"])
    return parser.parse_args(argv)


def main() -> None:
    logging.basicConfig(format="%(asctime)s %(levelname)s %(message)s")
    logger.setLevel(logging.INFO)  # libraries stay at WARNING
    args = parse_args()
    sys.exit(run(make_engine(), HANDLERS, layer=args.layer))


if __name__ == "__main__":
    main()
