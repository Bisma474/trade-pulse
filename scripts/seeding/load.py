"""Write a dataset to the database in one transaction."""
from sqlalchemy import Connection, Engine, insert, select, text

from app.models import Order, Portfolio, Position, PriceHistory, Stock, Trade, Trader

TABLES = (Trade, Order, Position, PriceHistory, Portfolio, Trader, Stock)


def has_rows(connection: Connection) -> bool:
    return any(connection.execute(select(model).limit(1)).first() for model in TABLES)


def truncate(connection: Connection) -> None:
    """Empty the OLTP tables and the run log (docs/schema-design.md section 9)."""
    names = ", ".join(model.__tablename__ for model in TABLES)
    connection.execute(text(f"TRUNCATE {names}, etl.run_log RESTART IDENTITY"))


def load(engine: Engine, dataset: list, reset: bool = False) -> None:
    with engine.begin() as connection:
        if not reset and has_rows(connection):
            raise SystemExit("The database is not empty. Use --reset to replace the data.")
        truncate(connection)
        for model, rows in dataset:
            connection.execute(insert(model), rows)
        connection.execute(text("ANALYZE"))
