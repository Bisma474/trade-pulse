"""Simulate orders and fills in time order."""
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from decimal import ROUND_DOWN, Decimal
from random import Random

from app.core.accounting import (
    Holding, apply_buy, apply_sell, buy_cost, round_money, sell_proceeds,
)
from app.core.market_calendar import session_bounds

COMMISSION_RATE = Decimal("0.001")
SHARE_STEP = Decimal("0.0001")
PRICE_STEP = Decimal("0.000001")
MAX_FILLS = 4
UNFILLED_PERCENT = 3
SELL_SHARE = 0.45
FULL_EXIT_SHARE = 0.3
LIMIT_SHARE = 0.3
CANCEL_SHARE = 0.03


@dataclass
class Account:
    """Running state of one portfolio."""

    portfolio_id: int
    cash: Decimal
    holdings: dict[int, Holding] = field(default_factory=dict)
    traded_at: dict[int, datetime] = field(default_factory=dict)


@dataclass(frozen=True)
class Ticket:
    """What is being ordered, before quantities and prices are decided."""

    order_id: int
    account: Account
    stock_id: int
    side: str
    bar: dict


def random_decimal(rng: Random, low: float, high: float) -> Decimal:
    return Decimal(f"{rng.uniform(low, high):.6f}")


def round_shares(quantity: Decimal) -> Decimal:
    """Whole shares from 1 upwards; smaller amounts keep 4 decimals."""
    step = Decimal(1) if quantity >= 1 else SHARE_STEP
    return quantity.quantize(step, ROUND_DOWN)


def split(total: Decimal, parts: int) -> list[Decimal]:
    """Equal 4-decimal parts; the last one takes the remainder."""
    share = (total / parts).quantize(SHARE_STEP, ROUND_DOWN)
    return [share] * (parts - 1) + [total - share * (parts - 1)]


def draw_fill_counts(rng: Random, n_trades: int) -> list[int]:
    """Fills per order, summing to n_trades, plus a few orders with none."""
    counts, remaining = [], n_trades
    while remaining > 0:
        counts.append(min(rng.randint(1, MAX_FILLS), remaining))
        remaining -= counts[-1]
    for _ in range(len(counts) * UNFILLED_PERCENT // 100):
        counts.insert(rng.randrange(len(counts) + 1), 0)
    return counts


def order_windows(rng: Random, sessions: list, count: int):
    """Yield (day, start, width) for each order, in time order."""
    per_day = Counter(rng.choices(sessions, k=count))
    for day in sessions:
        opened, closed = session_bounds(day)
        for slot in range(per_day[day]):
            width = (closed - opened) / per_day[day]
            yield day, opened + width * slot, width


def fill_times(start: datetime, width, fills: int) -> list[datetime]:
    step = width / (fills + 1)
    return [start + step * n for n in range(1, fills + 1)]


def open_ticket(rng: Random, order_id: int, account: Account, bars: dict) -> Ticket:
    held = [stock for stock, holding in account.holdings.items() if holding.quantity]
    if held and rng.random() < SELL_SHARE:
        side, stock_id = "SELL", rng.choice(held)
    else:
        side, stock_id = "BUY", rng.choice(list(bars))
    return Ticket(order_id, account, stock_id, side, bars[stock_id])


def order_quantity(rng: Random, ticket: Ticket) -> Decimal:
    if ticket.side == "BUY":
        budget = ticket.account.cash * random_decimal(rng, 0.02, 0.10)
        unit_cost = ticket.bar["high"] * (1 + COMMISSION_RATE)
        return round_shares(budget / unit_cost)
    held = ticket.account.holdings[ticket.stock_id].quantity
    if held < 1 or rng.random() < FULL_EXIT_SHARE:
        return held
    return round_shares(held * random_decimal(rng, 0.2, 0.8))


def choose_status(rng: Random, has_fills: bool, is_last_day: bool) -> str:
    """Orders from the last session are still open."""
    if is_last_day:
        return "PARTIALLY_FILLED" if has_fills else "PENDING"
    if not has_fills:
        return rng.choice(["CANCELLED", "REJECTED"])
    return "CANCELLED" if rng.random() < CANCEL_SHARE else "FILLED"


def price_within(rng: Random, bar: dict) -> Decimal:
    offset = (bar["high"] - bar["low"]) * random_decimal(rng, 0, 1)
    return (bar["low"] + offset).quantize(PRICE_STEP, ROUND_DOWN)


def apply_fill(ticket: Ticket, price: Decimal, quantity: Decimal):
    """Update cash and holding. Return (commission, realized_pnl)."""
    account = ticket.account
    commission = round_money(price * quantity * COMMISSION_RATE)
    holding = account.holdings.get(ticket.stock_id, Holding())
    if ticket.side == "BUY":
        account.cash -= buy_cost(price, quantity, commission)
        holding, realized_pnl = apply_buy(holding, price, quantity, commission), None
    else:
        account.cash += sell_proceeds(price, quantity, commission)
        holding, realized_pnl = apply_sell(holding, price, quantity, commission)
    account.holdings[ticket.stock_id] = holding
    return commission, realized_pnl


def execute_fill(rng: Random, ticket: Ticket, seq: int, quantity: Decimal, at) -> dict:
    price = price_within(rng, ticket.bar)
    commission, realized_pnl = apply_fill(ticket, price, quantity)
    ticket.account.traded_at[ticket.stock_id] = at
    return {
        "order_id": ticket.order_id, "fill_seq": seq, "execution_price": price,
        "executed_quantity": quantity, "commission": commission,
        "realized_pnl": realized_pnl, "executed_at": at,
    }


def fill_ticket(rng: Random, ticket: Ticket, quantity: Decimal, times: list) -> list[dict]:
    parts = split(quantity, len(times)) if times else []
    return [
        execute_fill(rng, ticket, seq, part, at)
        for seq, (part, at) in enumerate(zip(parts, times), 1)
    ]


def order_row(rng, ticket: Ticket, quantity, status: str, placed_at, trades) -> dict:
    is_limit = rng.random() < LIMIT_SHARE
    # The day's high (buy) or low (sell) is a bound that every fill respects.
    bound = ticket.bar["high" if ticket.side == "BUY" else "low"]
    return {
        "portfolio_id": ticket.account.portfolio_id,
        "stock_id": ticket.stock_id,
        "side": ticket.side,
        "order_type": "LIMIT" if is_limit else "MARKET",
        "limit_price": bound if is_limit else None,
        "quantity": quantity,
        "status": status,
        "filled_quantity": sum((t["executed_quantity"] for t in trades), Decimal(0)),
        "created_at": placed_at,
        "updated_at": trades[-1]["executed_at"] if trades else placed_at,
    }


def run_order(rng: Random, ticket: Ticket, status: str, placed_at, times: list):
    quantity = order_quantity(rng, ticket)
    executed = quantity if status == "FILLED" else round_shares(quantity / 2)
    trades = fill_ticket(rng, ticket, executed, times)
    return order_row(rng, ticket, quantity, status, placed_at, trades), trades


def simulate(rng: Random, accounts: list[Account], bars_by_day: dict, n_trades: int):
    """Return (order rows, trade rows) and leave the accounts in their final state."""
    sessions = sorted(bars_by_day)
    fill_counts = draw_fill_counts(rng, n_trades)
    windows = order_windows(rng, sessions, len(fill_counts))
    orders, trades = [], []
    for order_id, (fills, window) in enumerate(zip(fill_counts, windows), 1):
        day, start, width = window
        ticket = open_ticket(rng, order_id, rng.choice(accounts), bars_by_day[day])
        status = choose_status(rng, fills > 0, day == sessions[-1])
        times = fill_times(start, width, fills)
        order, order_trades = run_order(rng, ticket, status, start, times)
        orders.append(order)
        trades.extend(order_trades)
    return orders, trades


def position_rows(accounts: list[Account]) -> list[dict]:
    return [
        {
            "portfolio_id": account.portfolio_id, "stock_id": stock_id,
            "quantity": holding.quantity, "avg_cost": holding.avg_cost,
            "updated_at": account.traded_at[stock_id],
        }
        for account in accounts
        for stock_id, holding in account.holdings.items()
    ]
