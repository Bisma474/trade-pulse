from datetime import date, datetime, timezone

import pytest
from sqlalchemy import delete, insert, select, text, update
from sqlalchemy.exc import IntegrityError

from app.models import Order, Portfolio, Position, PriceHistory, Stock, Trade, Trader

OLTP_CHECKS = set("""
traders_name_not_blank traders_email_shape traders_risk_tier_valid traders_country_shape
stocks_ticker_shape stocks_market_cap_valid stocks_exchange_valid
stocks_current_price_positive stocks_sector_not_blank
portfolios_cash_non_negative portfolios_name_not_blank
orders_side_valid orders_type_valid orders_status_valid orders_quantity_positive
orders_limit_price_positive orders_limit_price_present orders_market_has_no_limit
orders_filled_within_quantity orders_status_matches_fills
trades_fill_seq_positive trades_price_positive trades_quantity_positive
trades_commission_non_negative
price_history_prices_positive price_history_ohlc_ordered
price_history_volume_non_negative
positions_quantity_non_negative positions_avg_cost_non_negative positions_flat_zero_cost
""".split())

ETL_CHECKS = set("""
task_layer_valid task_load_type_valid task_watermark_match task_bronze_source
task_path_relative dependency_not_self run_status_valid
""".split())

OLTP_INDEXES = set("""
traders_pkey traders_email_key stocks_pkey stocks_ticker_key
portfolios_pkey idx_portfolios_trader_id
orders_pkey idx_orders_portfolio_created idx_orders_stock_id idx_orders_open
trades_pkey trades_order_fill_key idx_trades_executed_at idx_trades_created_at_id
price_history_pkey price_history_stock_date_key idx_price_history_trade_date
positions_pk idx_positions_stock_id
""".split())

TRIGGERS = {
    f"{table}_set_updated_at"
    for table in ("traders", "stocks", "portfolios", "orders", "positions")
}

BAR = {"trade_date": date(2025, 1, 2), "open": 10, "high": 12, "low": 9, "close": 11,
       "volume": 100}


def names(connection, query: str) -> set[str]:
    return set(connection.scalars(text(query)))


def check_names(connection, schema: str) -> set[str]:
    return names(
        connection,
        "SELECT conname FROM pg_constraint WHERE contype = 'c' "
        f"AND connamespace = CAST('{schema}' AS regnamespace)",
    )


def insert_returning(connection, model, key, **values):
    return connection.scalar(insert(model).values(**values).returning(key))


@pytest.fixture
def ids(connection) -> dict:
    trader = insert_returning(
        connection, Trader, Trader.trader_id, name="Ayesha", email="ayesha@example.com"
    )
    stock = insert_returning(
        connection, Stock, Stock.stock_id, ticker="ZZZZ", company_name="Test Co",
        sector="Technology", market_cap_category="SMALL", current_price=10,
    )
    portfolio = insert_returning(
        connection, Portfolio, Portfolio.portfolio_id, trader_id=trader
    )
    return {"trader": trader, "stock": stock, "portfolio": portfolio}


def order_values(ids: dict, **overrides) -> dict:
    values = {"portfolio_id": ids["portfolio"], "stock_id": ids["stock"],
              "side": "BUY", "quantity": 10}
    return {**values, **overrides}


def assert_rejected(connection, statement, constraint: str) -> None:
    with pytest.raises(IntegrityError, match=constraint):
        with connection.begin_nested():
            connection.execute(statement)


def test_constraint_and_trigger_names(connection):
    assert check_names(connection, "public") == OLTP_CHECKS
    assert check_names(connection, "etl") == ETL_CHECKS
    assert names(
        connection, "SELECT tgname FROM pg_trigger WHERE NOT tgisinternal"
    ) == TRIGGERS


def test_indexes_and_predicates(connection):
    query = ("SELECT schemaname, indexname, indexdef FROM pg_indexes "
             "WHERE schemaname IN ('public', 'etl') AND tablename <> 'alembic_version'")
    rows = connection.execute(text(query)).all()
    indexes = {row.indexname: row.indexdef for row in rows}
    assert {row.indexname for row in rows if row.schemaname == "public"} == OLTP_INDEXES
    assert "PARTIALLY_FILLED" in indexes["idx_orders_open"]
    assert "SUCCESS" in indexes["idx_run_log_last_success"]
    assert "created_at DESC" in indexes["idx_orders_portfolio_created"]


def test_control_rows_and_role_timeout(connection):
    count = "SELECT count(*) FROM etl.{}"
    assert connection.scalar(text(count.format("task_config"))) == 12
    assert connection.scalar(text(count.format("task_dependency"))) == 11
    timeout = text("SHOW idle_in_transaction_session_timeout")
    assert connection.scalar(timeout) == "1min"


@pytest.mark.parametrize(("overrides", "constraint"), [
    ({"order_type": "LIMIT"}, "orders_limit_price_present"),
    ({"limit_price": 190}, "orders_market_has_no_limit"),
    ({"status": "FILLED", "filled_quantity": 11}, "orders_filled_within_quantity"),
    ({"status": "PENDING", "filled_quantity": 3}, "orders_status_matches_fills"),
    ({"status": "PARTIALLY_FILLED"}, "orders_status_matches_fills"),
    ({"status": "PARTIALLY_FILLED", "filled_quantity": 10}, "orders_status_matches_fills"),
    ({"status": "REJECTED", "filled_quantity": 1}, "orders_status_matches_fills"),
    ({"status": "FILLED", "filled_quantity": 9}, "orders_status_matches_fills"),
    ({"status": "FILLED"}, "orders_status_matches_fills"),
    ({"status": "DONE"}, "orders_status_"),
])
def test_rejected_orders(connection, ids, overrides, constraint):
    statement = insert(Order).values(**order_values(ids, **overrides))
    assert_rejected(connection, statement, constraint)


@pytest.mark.parametrize("overrides", [
    {"status": "CANCELLED"},
    {"status": "CANCELLED", "filled_quantity": 4},
    {"status": "FILLED", "filled_quantity": 10},
    {"order_type": "MARKET", "limit_price": None},
    {"order_type": "LIMIT", "limit_price": 190},
])
def test_accepted_orders(connection, ids, overrides):
    connection.execute(insert(Order).values(**order_values(ids, **overrides)))


@pytest.mark.parametrize(("model", "values", "constraint"), [
    (Trader, {"name": "B", "email": "AYESHA@Example.COM"}, "traders_email_key"),
    (Trader, {"name": "B", "email": "b@example.com", "risk_tier": "WILD"},
     "traders_risk_tier_valid"),
    (Stock, {"ticker": "abc", "company_name": "C", "sector": "Energy",
             "market_cap_category": "MID", "current_price": 1}, "stocks_ticker_shape"),
])
def test_rejected_reference_rows(connection, ids, model, values, constraint):
    assert_rejected(connection, insert(model).values(**values), constraint)


def test_rejected_bars_cash_and_positions(connection, ids):
    bar = {"stock_id": ids["stock"], **BAR}
    connection.execute(insert(PriceHistory).values(**bar))
    assert_rejected(connection, insert(PriceHistory).values(**bar),
                    "price_history_stock_date_key")
    inverted = {**bar, "trade_date": date(2025, 1, 3), "high": 8}
    assert_rejected(connection, insert(PriceHistory).values(**inverted),
                    "price_history_ohlc_ordered")
    assert_rejected(connection, update(Portfolio).values(cash_balance=-1),
                    "portfolios_cash_non_negative")
    owner = {"portfolio_id": ids["portfolio"], "stock_id": ids["stock"]}
    assert_rejected(connection, insert(Position).values(**owner, avg_cost=5),
                    "positions_flat_zero_cost")
    assert_rejected(connection, insert(Position).values(**owner, quantity=-1),
                    "positions_(quantity_non_negative|flat_zero_cost)")
    assert_rejected(connection, delete(Stock), "price_history_stock_fk")


def test_rejected_trades(connection, ids):
    order = insert_returning(connection, Order, Order.order_id, **order_values(ids))
    trade = {"order_id": order, "fill_seq": 1, "execution_price": 10,
             "executed_quantity": 1, "executed_at": datetime.now(timezone.utc)}
    connection.execute(insert(Trade).values(**trade))
    assert_rejected(connection, insert(Trade).values(**trade), "trades_order_fill_key")
    empty = {**trade, "fill_seq": 2, "executed_quantity": 0}
    assert_rejected(connection, insert(Trade).values(**empty), "trades_quantity_positive")


def test_update_trigger_keeps_created_at(connection):
    old = datetime(2020, 1, 1, tzinfo=timezone.utc)
    key = insert_returning(
        connection, Trader, Trader.trader_id, name="C", email="c@example.com",
        created_at=old, updated_at=old,
    )
    connection.execute(update(Trader).where(Trader.trader_id == key).values(name="D"))
    row = connection.execute(select(Trader).where(Trader.trader_id == key)).one()
    assert row.created_at == old
    assert row.updated_at > old
