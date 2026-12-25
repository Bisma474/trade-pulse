"""The seven OLTP tables (docs/schema-design.md section 4)."""
from datetime import date
from decimal import Decimal

from sqlalchemy import (
    CHAR, BigInteger, Index, Numeric, PrimaryKeyConstraint, SmallInteger, String,
    UniqueConstraint, text,
)
from sqlalchemy.dialects.postgresql import CITEXT
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.types import (
    BigInt, BigPk, Moment, Money, Price, Quantity, Timestamp, restrict_fk,
)


class Trader(Base):
    __tablename__ = "traders"
    __table_args__ = (UniqueConstraint("email", name="traders_email_key"),)

    trader_id: Mapped[BigPk]
    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(CITEXT)
    risk_tier: Mapped[str] = mapped_column(String(16), server_default="MODERATE")
    country: Mapped[str] = mapped_column(CHAR(2), server_default="PK")
    created_at: Mapped[Timestamp]
    updated_at: Mapped[Timestamp]


class Stock(Base):
    __tablename__ = "stocks"
    __table_args__ = (UniqueConstraint("ticker", name="stocks_ticker_key"),)

    stock_id: Mapped[BigPk]
    ticker: Mapped[str] = mapped_column(String(10))
    company_name: Mapped[str] = mapped_column(String(160))
    sector: Mapped[str] = mapped_column(String(40))
    market_cap_category: Mapped[str] = mapped_column(String(16))
    exchange: Mapped[str] = mapped_column(String(16), server_default="NASDAQ")
    current_price: Mapped[Price]
    created_at: Mapped[Timestamp]
    updated_at: Mapped[Timestamp]


class Portfolio(Base):
    __tablename__ = "portfolios"
    __table_args__ = (Index("idx_portfolios_trader_id", "trader_id"),)

    portfolio_id: Mapped[BigPk]
    trader_id: Mapped[int] = mapped_column(
        BigInteger, restrict_fk("traders.trader_id", "portfolios_trader_fk")
    )
    name: Mapped[str] = mapped_column(String(80), server_default="Main")
    cash_balance: Mapped[Money] = mapped_column(server_default="0")
    created_at: Mapped[Timestamp]
    updated_at: Mapped[Timestamp]


class Order(Base):
    __tablename__ = "orders"
    __table_args__ = (
        Index("idx_orders_portfolio_created", "portfolio_id", text("created_at DESC")),
        Index("idx_orders_stock_id", "stock_id"),
        Index(
            "idx_orders_open", "portfolio_id",
            postgresql_where=text("status IN ('PENDING','PARTIALLY_FILLED')"),
        ),
    )

    order_id: Mapped[BigPk]
    portfolio_id: Mapped[int] = mapped_column(
        BigInteger, restrict_fk("portfolios.portfolio_id", "orders_portfolio_fk")
    )
    stock_id: Mapped[int] = mapped_column(
        BigInteger, restrict_fk("stocks.stock_id", "orders_stock_fk")
    )
    side: Mapped[str] = mapped_column(String(4))
    order_type: Mapped[str] = mapped_column(String(8), server_default="MARKET")
    quantity: Mapped[Quantity]
    limit_price: Mapped[Price | None]
    status: Mapped[str] = mapped_column(String(20), server_default="PENDING")
    filled_quantity: Mapped[Quantity] = mapped_column(server_default="0")
    created_at: Mapped[Timestamp]
    updated_at: Mapped[Timestamp]


class Trade(Base):
    __tablename__ = "trades"
    __table_args__ = (
        UniqueConstraint("order_id", "fill_seq", name="trades_order_fill_key"),
        Index("idx_trades_executed_at", "executed_at"),
        Index("idx_trades_created_at_id", "created_at", "trade_id"),
    )

    trade_id: Mapped[BigPk]
    order_id: Mapped[int] = mapped_column(
        BigInteger, restrict_fk("orders.order_id", "trades_order_fk")
    )
    fill_seq: Mapped[int] = mapped_column(SmallInteger)
    execution_price: Mapped[Price]
    executed_quantity: Mapped[Quantity]
    commission: Mapped[Decimal] = mapped_column(Numeric(12, 4), server_default="0")
    realized_pnl: Mapped[Money | None]
    executed_at: Mapped[Moment]
    created_at: Mapped[Timestamp]


class PriceHistory(Base):
    __tablename__ = "price_history"
    __table_args__ = (
        UniqueConstraint("stock_id", "trade_date", name="price_history_stock_date_key"),
        Index("idx_price_history_trade_date", text("trade_date DESC")),
    )

    price_id: Mapped[BigPk]
    stock_id: Mapped[int] = mapped_column(
        BigInteger, restrict_fk("stocks.stock_id", "price_history_stock_fk")
    )
    trade_date: Mapped[date]
    open: Mapped[Price]
    high: Mapped[Price]
    low: Mapped[Price]
    close: Mapped[Price]
    volume: Mapped[BigInt]
    created_at: Mapped[Timestamp]


class Position(Base):
    __tablename__ = "positions"
    __table_args__ = (
        PrimaryKeyConstraint("portfolio_id", "stock_id", name="positions_pk"),
        Index("idx_positions_stock_id", "stock_id"),
    )

    portfolio_id: Mapped[int] = mapped_column(
        BigInteger, restrict_fk("portfolios.portfolio_id", "positions_portfolio_fk")
    )
    stock_id: Mapped[int] = mapped_column(
        BigInteger, restrict_fk("stocks.stock_id", "positions_stock_fk")
    )
    quantity: Mapped[Quantity] = mapped_column(server_default="0")
    avg_cost: Mapped[Price] = mapped_column(server_default="0")
    updated_at: Mapped[Timestamp]
