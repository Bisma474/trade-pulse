"""Assemble the whole dataset in memory, in load order."""
from random import Random

from app.models import Order, Portfolio, Position, PriceHistory, Stock, Trade, Trader
from seeding.accounts import open_accounts, portfolio_owners, portfolio_rows, trader_rows
from seeding.market import load_market
from seeding.simulate import position_rows, simulate


def build_dataset(seed: int, n_trades: int, n_traders: int = 100, n_portfolios: int = 200):
    """Return [(model, rows)]. Row ids are their 1-based position in each list."""
    rng = Random(seed)
    market = load_market()
    traders = trader_rows(rng, seed, n_traders)
    owners = portfolio_owners(rng, n_traders, n_portfolios)
    accounts = open_accounts(rng, n_portfolios)
    orders, trades = simulate(rng, accounts, market.bars_by_day, n_trades)
    return [
        (Stock, market.stocks),
        (PriceHistory, market.price_history),
        (Trader, traders),
        (Portfolio, portfolio_rows(owners, accounts, traders)),
        (Order, orders),
        (Trade, trades),
        (Position, position_rows(accounts)),
    ]
