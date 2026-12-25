"""Weighted-average cost accounting (docs/schema-design.md section 7.1)."""
from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Decimal

COST_STEP = Decimal("0.000001")
MONEY_STEP = Decimal("0.0001")


@dataclass(frozen=True)
class Holding:
    quantity: Decimal = Decimal(0)
    avg_cost: Decimal = Decimal(0)


def round_money(value: Decimal) -> Decimal:
    return value.quantize(MONEY_STEP, ROUND_HALF_EVEN)


def buy_cost(price: Decimal, quantity: Decimal, commission: Decimal) -> Decimal:
    """Cash that leaves the portfolio."""
    return round_money(price * quantity + commission)


def sell_proceeds(price: Decimal, quantity: Decimal, commission: Decimal) -> Decimal:
    """Cash that enters the portfolio."""
    return round_money(price * quantity - commission)


def apply_buy(
    holding: Holding, price: Decimal, quantity: Decimal, commission: Decimal
) -> Holding:
    """Return the holding after a buy. The commission is part of the cost basis."""
    total = holding.quantity + quantity
    basis = holding.quantity * holding.avg_cost + price * quantity + commission
    return Holding(total, (basis / total).quantize(COST_STEP, ROUND_HALF_EVEN))


def apply_sell(
    holding: Holding, price: Decimal, quantity: Decimal, commission: Decimal
) -> tuple[Holding, Decimal]:
    """Return the holding after a sell, and the realized profit or loss."""
    if quantity > holding.quantity:
        raise ValueError("cannot sell more than is held")
    gain = price * quantity - holding.avg_cost * quantity - commission
    remaining = holding.quantity - quantity
    avg_cost = holding.avg_cost if remaining else Decimal(0)
    return Holding(remaining, avg_cost), round_money(gain)
