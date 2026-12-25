"""Read the committed market data."""
import csv
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from operator import itemgetter
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parents[1] / "market_data"
PRICE_FIELDS = ("open", "high", "low", "close")


@dataclass(frozen=True)
class Market:
    stocks: list[dict]
    price_history: list[dict]
    bars_by_day: dict[date, dict[int, dict]]


def read_csv(name: str) -> list[dict]:
    with open(DATA_DIR / name, newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def history_row(stock_id: int, record: dict) -> dict:
    return {
        "stock_id": stock_id,
        "trade_date": date.fromisoformat(record["trade_date"]),
        **{name: Decimal(record[name]) for name in PRICE_FIELDS},
        "volume": int(record["volume"]),
    }


def index_by_day(history: list[dict]) -> dict[date, dict[int, dict]]:
    days = defaultdict(dict)
    for row in history:
        days[row["trade_date"]][row["stock_id"]] = row
    return dict(days)


def with_current_price(stocks: list[dict], history: list[dict]) -> list[dict]:
    """current_price is by definition the latest close."""
    ordered = sorted(history, key=itemgetter("trade_date"))
    latest = {row["stock_id"]: row["close"] for row in ordered}
    return [{**stock, "current_price": latest[i]} for i, stock in enumerate(stocks, 1)]


def load_market() -> Market:
    stocks = read_csv("stocks.csv")
    ids = {stock["ticker"]: i for i, stock in enumerate(stocks, 1)}
    history = [
        history_row(ids[record["ticker"]], record)
        for record in read_csv("price_history.csv")
    ]
    return Market(with_current_price(stocks, history), history, index_by_day(history))
