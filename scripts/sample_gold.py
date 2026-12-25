"""Write practice Gold files from the seeded database, for building the dashboard.

Temporary: delete this once the PySpark Gold job is tested against these totals.
"""
import shutil
from datetime import date, timedelta
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
from sqlalchemy import Connection, Engine, text

from app.core.config import REPO_ROOT
from app.core.market_calendar import COVERED_YEARS, is_trading_day
from app.db.session import make_engine

LAKE_ROOT = REPO_ROOT / "data" / "sample_gold"
BATCH_ID = "sample"
PARTITIONS = {"fact_daily_trades": ["date_key"]}

QUANTITY = pa.decimal128(28, 4)
VALUE = pa.decimal128(38, 10)


def required(**columns: pa.DataType) -> pa.Schema:
    """A schema in which no column may be null."""
    return pa.schema(
        [pa.field(name, kind, nullable=False) for name, kind in columns.items()]
    )


SCHEMAS = {
    "dim_date": required(
        date_key=pa.int32(), full_date=pa.date32(), day_name=pa.string(),
        day_of_week=pa.int32(), month=pa.int32(), quarter=pa.int32(), year=pa.int32(),
        is_trading_day=pa.bool_(),
    ),
    "dim_stock": required(
        stock_key=pa.int64(), stock_id=pa.int64(), ticker=pa.string(),
        company_name=pa.string(), sector=pa.string(), market_cap_category=pa.string(),
        exchange=pa.string(),
    ),
    "dim_trader": required(
        trader_key=pa.int64(), trader_code=pa.string(), risk_tier=pa.string(),
        country=pa.string(), account_created_date=pa.date32(),
    ),
    "fact_daily_trades": required(
        date_key=pa.int32(), stock_key=pa.int64(), trader_key=pa.int64(),
        trade_count=pa.int64(), buy_volume=QUANTITY, sell_volume=QUANTITY,
        total_traded_quantity=QUANTITY, total_traded_value=VALUE,
        avg_execution_price=pa.decimal128(18, 6), total_commission=pa.decimal128(22, 4),
        net_profit_loss=pa.decimal128(30, 4),
    ),
    "agg_hourly_activity": required(
        date_key=pa.int32(), hour_of_day=pa.int32(), trade_count=pa.int64(),
        total_traded_quantity=QUANTITY, total_traded_value=VALUE,
    ),
}

# Surrogate keys count from 1 in source-ID order.
STOCKS_SQL = """
    SELECT row_number() OVER (ORDER BY stock_id) AS stock_key, stock_id, ticker,
           company_name, sector, market_cap_category, exchange
      FROM stocks
     ORDER BY stock_id
"""

# trader_id is only for the fact join; the dim_trader schema leaves it out.
TRADERS_SQL = """
    SELECT row_number() OVER (ORDER BY trader_id) AS trader_key, trader_id,
           'T' || lpad(trader_id::text, 6, '0') AS trader_code, risk_tier, country,
           (created_at AT TIME ZONE 'UTC')::date AS account_created_date
      FROM traders
     ORDER BY trader_id
"""

# The dimension queries are reused as CTEs, so each key is defined in one place.
FACT_SQL = f"""
    WITH stock_keys AS ({STOCKS_SQL}), trader_keys AS ({TRADERS_SQL})
    SELECT to_char(t.executed_at AT TIME ZONE 'UTC', 'YYYYMMDD')::int AS date_key,
           s.stock_key,
           d.trader_key,
           count(*) AS trade_count,
           COALESCE(SUM(t.executed_quantity) FILTER (WHERE o.side = 'BUY'), 0)
               AS buy_volume,
           COALESCE(SUM(t.executed_quantity) FILTER (WHERE o.side = 'SELL'), 0)
               AS sell_volume,
           SUM(t.executed_quantity) AS total_traded_quantity,
           SUM(t.execution_price * t.executed_quantity) AS total_traded_value,
           ROUND(SUM(t.execution_price * t.executed_quantity)
                 / SUM(t.executed_quantity), 6) AS avg_execution_price,
           SUM(t.commission) AS total_commission,
           COALESCE(SUM(t.realized_pnl), 0) AS net_profit_loss
      FROM trades t
      JOIN orders o USING (order_id)
      JOIN portfolios p USING (portfolio_id)
      JOIN stock_keys s USING (stock_id)
      JOIN trader_keys d USING (trader_id)
     GROUP BY 1, 2, 3
     ORDER BY 1, 2, 3
"""

# Both columns of the heatmap come from New York time, not UTC.
HOURLY_SQL = """
    SELECT to_char(executed_at AT TIME ZONE 'America/New_York', 'YYYYMMDD')::int
               AS date_key,
           EXTRACT(hour FROM executed_at AT TIME ZONE 'America/New_York')::int
               AS hour_of_day,
           count(*) AS trade_count,
           SUM(executed_quantity) AS total_traded_quantity,
           SUM(execution_price * executed_quantity) AS total_traded_value
      FROM trades
     GROUP BY 1, 2
     ORDER BY 1, 2
"""

QUERIES = {
    "dim_stock": STOCKS_SQL,
    "dim_trader": TRADERS_SQL,
    "fact_daily_trades": FACT_SQL,
    "agg_hourly_activity": HOURLY_SQL,
}


def date_row(day: date) -> dict:
    return {
        "date_key": int(day.strftime("%Y%m%d")),
        "full_date": day,
        "day_name": day.strftime("%A"),
        "day_of_week": day.isoweekday(),
        "month": day.month,
        "quarter": (day.month - 1) // 3 + 1,
        "year": day.year,
        "is_trading_day": is_trading_day(day),
    }


def date_rows() -> list[dict]:
    """Every calendar day of the covered years, trading or not."""
    first = date(min(COVERED_YEARS), 1, 1)
    last = date(max(COVERED_YEARS), 12, 31)
    return [date_row(first + timedelta(days=n)) for n in range((last - first).days + 1)]


def fetch(connection: Connection, query: str) -> list[dict]:
    return [dict(row) for row in connection.execute(text(query)).mappings()]


def read_source(engine: Engine) -> dict[str, list[dict]]:
    """Run every query against one snapshot, so the tables agree with each other."""
    with engine.connect().execution_options(isolation_level="REPEATABLE READ") as conn:
        return {name: fetch(conn, query) for name, query in QUERIES.items()}


def build_tables(engine: Engine) -> dict[str, pa.Table]:
    rows = read_source(engine)
    if not rows["fact_daily_trades"]:
        raise SystemExit("There are no trades. Run scripts/seed.py first.")
    rows["dim_date"] = date_rows()
    return {
        name: pa.Table.from_pylist(rows[name], schema=schema)
        for name, schema in SCHEMAS.items()
    }


def table_folder(lake_root: Path, name: str) -> Path:
    return lake_root / "gold" / name / f"batch_id={BATCH_ID}"


def write_tables(tables: dict[str, pa.Table], lake_root: Path) -> None:
    for name, table in tables.items():
        folder = table_folder(lake_root, name)
        if folder.exists():
            shutil.rmtree(folder)  # otherwise a second run would add duplicate rows
        pq.write_to_dataset(table, folder, partition_cols=PARTITIONS.get(name))


def main() -> None:
    tables = build_tables(make_engine())
    write_tables(tables, LAKE_ROOT)
    for name, table in tables.items():
        print(f"{name}: {table.num_rows}")
    print(f"written to {LAKE_ROOT}")


if __name__ == "__main__":
    main()
