import sys
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import make_url, select, text

from app.core.config import settings
from app.models import RunLog, TaskConfig
from pipeline.bronze import build_query, checked_name, jdbc_options
from pipeline.run import HANDLERS, run
from pipeline.spark import get_spark
from seeding.dataset import build_dataset
from seeding.load import load, truncate

TABLES = (
    "traders", "stocks", "portfolios", "positions", "orders", "trades", "price_history",
)
# In the future, so that the rows seeded a moment ago are older than the cut-off.
FIRST_CUTOFF = datetime.now(timezone.utc) + timedelta(days=1)
SECOND_CUTOFF = FIRST_CUTOFF + timedelta(days=1)

needs_spark = pytest.mark.skipif(
    sys.platform == "win32", reason="Spark tests run in Linux"
)


@pytest.fixture
def lake(engine, tmp_path, monkeypatch):
    """A small seeded database and an empty lake."""
    monkeypatch.setattr(settings, "lake_root", str(tmp_path))
    load(engine, build_dataset(seed=42, n_trades=500), reset=True)
    yield tmp_path
    with engine.begin() as connection:
        truncate(connection)


def run_bronze(engine, cutoff) -> None:
    assert run(engine, HANDLERS, cutoff=cutoff, layer="BRONZE") == 0


def rows_written(engine) -> dict[str, int]:
    """Rows written by the newest run of each task."""
    query = select(RunLog.task_name, RunLog.rows_written).order_by(RunLog.run_id)
    with engine.connect() as connection:
        return {row.task_name: row.rows_written for row in connection.execute(query)}


def table_count(engine, table: str) -> int:
    with engine.connect() as connection:
        return connection.scalar(text(f"SELECT count(*) FROM {table}"))


def add_trade(engine, created_at: datetime) -> None:
    """Add a second fill to the first order."""
    statement = text("""
        INSERT INTO trades (order_id, fill_seq, execution_price, executed_quantity,
                            executed_at, created_at)
        SELECT order_id, 100, execution_price, executed_quantity, executed_at, :created_at
          FROM trades
         WHERE trade_id = 1
    """)
    with engine.begin() as connection:
        connection.execute(statement, {"created_at": created_at})


def incremental_task(**overrides) -> TaskConfig:
    values = {
        "source_table": "public.trades", "load_type": "INCREMENTAL",
        "watermark_column": "created_at", "overlap": timedelta(hours=1),
    }
    return TaskConfig(**{**values, **overrides})


def test_the_query_follows_the_load_type():
    cutoff = datetime(2027, 1, 2, tzinfo=timezone.utc)
    previous = datetime(2027, 1, 1, tzinfo=timezone.utc)
    full = incremental_task(load_type="FULL", watermark_column=None)
    first_run = (
        "SELECT * FROM public.trades"
        " WHERE created_at < TIMESTAMPTZ '2027-01-02T00:00:00+00:00'"
    )

    assert build_query(full, previous, cutoff) == "SELECT * FROM public.trades"
    assert build_query(incremental_task(), None, cutoff) == first_run
    assert build_query(incremental_task(), previous, cutoff) == (
        first_run + " AND created_at >= TIMESTAMPTZ '2026-12-31T23:00:00+00:00'"
    )


@pytest.mark.parametrize("name", ["trades; DROP TABLE trades", "Trades", "a.b.c", ""])
def test_unsafe_names_are_rejected(name):
    with pytest.raises(ValueError):
        checked_name(name)


def test_jdbc_options_come_from_the_database_url():
    url = make_url("postgresql+psycopg2://me:p%40ss@db:5432/lake?sslmode=require")
    options = jdbc_options(url)
    assert options["url"] == "jdbc:postgresql://db:5432/lake?sslmode=require"
    assert (options["user"], options["password"]) == ("me", "p@ss")


@needs_spark
def test_every_table_is_copied_in_full_the_first_time(engine, lake):
    run_bronze(engine, FIRST_CUTOFF)

    expected = {f"bronze.{table}": table_count(engine, table) for table in TABLES}
    assert rows_written(engine) == expected
    for table in TABLES:
        files = get_spark().read.parquet(str(lake / "bronze" / table))
        assert files.count() == expected[f"bronze.{table}"]


@needs_spark
def test_the_citext_email_is_read_as_text(engine, lake):
    run_bronze(engine, FIRST_CUTOFF)

    traders = get_spark().read.parquet(str(lake / "bronze" / "traders"))
    assert dict(traders.dtypes)["email"] == "string"
    assert "@" in traders.first().email


@needs_spark
def test_a_second_run_copies_only_new_trades(engine, lake):
    run_bronze(engine, FIRST_CUTOFF)
    add_trade(engine, created_at=FIRST_CUTOFF + timedelta(hours=1))
    run_bronze(engine, SECOND_CUTOFF)

    written = rows_written(engine)
    assert written["bronze.trades"] == 1
    assert written["bronze.orders"] == 0
    assert written["bronze.stocks"] == table_count(engine, "stocks")  # a FULL load
