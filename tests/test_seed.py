from collections import defaultdict
from decimal import Decimal

import pytest
from sqlalchemy import select, text

from app.core.accounting import Holding, apply_buy, apply_sell, buy_cost, sell_proceeds
from app.core.market_calendar import NEW_YORK, session_bounds
from app.models import Order, Portfolio, Position, Trade
from seeding.dataset import build_dataset
from seeding.load import load, truncate

TRADES = 2000


@pytest.fixture(scope="module")
def dataset():
    return build_dataset(seed=42, n_trades=TRADES)


@pytest.fixture(scope="module")
def seeded(engine, dataset):
    load(engine, dataset, reset=True)
    yield engine
    with engine.begin() as connection:
        truncate(connection)


@pytest.fixture
def db(seeded):
    with seeded.connect() as connection:
        yield connection


def fills_in_time_order(connection):
    query = (
        select(
            Order.portfolio_id, Order.stock_id, Order.side, Trade.execution_price,
            Trade.executed_quantity, Trade.commission, Trade.realized_pnl,
        )
        .join(Order, Order.order_id == Trade.order_id)
        .order_by(Trade.executed_at)
    )
    return connection.execute(query).all()


def replay(fills):
    """Rebuild holdings and cash movements from the trades alone."""
    holdings, cash = {}, defaultdict(Decimal)
    for fill in fills:
        key = (fill.portfolio_id, fill.stock_id)
        holding = holdings.get(key, Holding())
        args = (fill.execution_price, fill.executed_quantity, fill.commission)
        if fill.side == "BUY":
            holdings[key] = apply_buy(holding, *args)
            cash[fill.portfolio_id] -= buy_cost(*args)
        else:
            holdings[key], gain = apply_sell(holding, *args)
            assert gain == fill.realized_pnl
            cash[fill.portfolio_id] += sell_proceeds(*args)
    return holdings, cash


def count(connection, query: str) -> int:
    return connection.scalar(text(query))


def test_same_seed_gives_same_data(dataset):
    assert build_dataset(seed=42, n_trades=TRADES) == dataset


def test_positions_and_cash_match_a_replay(db):
    holdings, cash = replay(fills_in_time_order(db))
    stored = {
        (p.portfolio_id, p.stock_id): Holding(p.quantity, p.avg_cost)
        for p in db.execute(select(Position))
    }
    assert stored == holdings
    for row in db.execute(select(Portfolio)):
        opening = row.cash_balance - cash[row.portfolio_id]
        assert 10_000 <= opening <= 250_000


def test_filled_quantity_equals_fills(db):
    assert count(db, "SELECT count(*) FROM trades") == TRADES
    assert count(db, """
        SELECT count(*) FROM orders o
        LEFT JOIN (SELECT order_id, sum(executed_quantity) AS total
                     FROM trades GROUP BY order_id) t USING (order_id)
        WHERE o.filled_quantity <> COALESCE(t.total, 0)
    """) == 0


def test_trades_are_inside_a_session_and_the_day_range(db):
    for executed_at in db.scalars(select(Trade.executed_at)):
        opened, closed = session_bounds(executed_at.astimezone(NEW_YORK).date())
        assert opened <= executed_at < closed
    assert count(db, """
        SELECT count(*) FROM trades t
        JOIN orders o USING (order_id)
        LEFT JOIN price_history p ON p.stock_id = o.stock_id
         AND p.trade_date = (t.executed_at AT TIME ZONE 'America/New_York')::date
        WHERE p.price_id IS NULL OR t.execution_price NOT BETWEEN p.low AND p.high
    """) == 0


def test_current_price_is_latest_close(db):
    assert count(db, """
        SELECT count(*) FROM stocks s
        WHERE s.current_price <> (SELECT p.close FROM price_history p
                                   WHERE p.stock_id = s.stock_id
                                   ORDER BY p.trade_date DESC LIMIT 1)
    """) == 0


def test_refuses_a_non_empty_database(seeded, dataset):
    with pytest.raises(SystemExit):
        load(seeded, dataset)
