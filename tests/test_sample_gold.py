from pathlib import Path

import pyarrow as pa
import pyarrow.dataset as ds
import pyarrow.parquet as pq
import pytest
from sqlalchemy import text

from sample_gold import PARTITIONS, SCHEMAS, build_tables, table_folder, write_tables
from seeding.dataset import build_dataset
from seeding.load import load, truncate

SOURCE_TOTALS = """
    SELECT count(*) AS trade_count,
           SUM(t.executed_quantity) AS total_traded_quantity,
           SUM(t.execution_price * t.executed_quantity) AS total_traded_value,
           SUM(t.commission) AS total_commission,
           SUM(t.realized_pnl) AS net_profit_loss,
           SUM(t.executed_quantity) FILTER (WHERE o.side = 'BUY') AS buy_volume,
           SUM(t.executed_quantity) FILTER (WHERE o.side = 'SELL') AS sell_volume
      FROM trades t
      JOIN orders o USING (order_id)
"""
HOURLY_MEASURES = ("trade_count", "total_traded_quantity", "total_traded_value")


@pytest.fixture(scope="module")
def seeded(engine):
    load(engine, build_dataset(seed=42, n_trades=2000), reset=True)
    yield engine
    with engine.begin() as connection:
        truncate(connection)


@pytest.fixture(scope="module")
def lake(seeded, tmp_path_factory) -> Path:
    root = tmp_path_factory.mktemp("lake")
    write_tables(build_tables(seeded), root)
    return root


@pytest.fixture(scope="module")
def source_totals(seeded) -> dict:
    with seeded.connect() as connection:
        return dict(connection.execute(text(SOURCE_TOTALS)).mappings().one())


def read(lake_root: Path, name: str) -> pa.Table:
    """Read a table the way the dashboard will, with partition columns as int32."""
    keys = [(column, pa.int32()) for column in PARTITIONS.get(name, [])]
    partitioning = ds.partitioning(pa.schema(keys), flavor="hive")
    return pq.read_table(table_folder(lake_root, name), partitioning=partitioning)


def total(table: pa.Table, column: str):
    return sum(table[column].to_pylist())


@pytest.mark.parametrize("name", SCHEMAS)
def test_columns_types_and_no_nulls(lake, name):
    table = read(lake, name)
    expected = {field.name: field.type for field in SCHEMAS[name]}
    assert {field.name: field.type for field in table.schema} == expected
    assert all(column.null_count == 0 for column in table.columns)


def test_fact_totals_equal_the_source(lake, source_totals):
    fact = read(lake, "fact_daily_trades")
    assert {name: total(fact, name) for name in source_totals} == source_totals


def test_hourly_totals_equal_the_source(lake, source_totals):
    hourly = read(lake, "agg_hourly_activity")
    for name in HOURLY_MEASURES:
        assert total(hourly, name) == source_totals[name]


@pytest.mark.parametrize("fact_name, key, dimension", [
    ("fact_daily_trades", "date_key", "dim_date"),
    ("fact_daily_trades", "stock_key", "dim_stock"),
    ("fact_daily_trades", "trader_key", "dim_trader"),
    ("agg_hourly_activity", "date_key", "dim_date"),
])
def test_every_key_is_in_its_dimension(lake, fact_name, key, dimension):
    used = set(read(lake, fact_name)[key].to_pylist())
    assert used <= set(read(lake, dimension)[key].to_pylist())


def test_dim_date_has_every_day_of_three_years(lake):
    assert read(lake, "dim_date").num_rows == 1095


def test_writing_again_does_not_duplicate_rows(seeded, lake):
    before = {name: read(lake, name).num_rows for name in SCHEMAS}
    write_tables(build_tables(seeded), lake)
    assert {name: read(lake, name).num_rows for name in SCHEMAS} == before


def test_an_empty_database_is_refused(monkeypatch):
    monkeypatch.setattr("sample_gold.read_source", lambda engine: {"fact_daily_trades": []})
    with pytest.raises(SystemExit):
        build_tables(None)
