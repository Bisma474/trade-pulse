"""Download daily bars for market_data/stocks.csv into market_data/price_history.csv."""
import csv
from datetime import date, timedelta
from decimal import Decimal

import yfinance as yf

from app.core.market_calendar import trading_days
from seeding.market import DATA_DIR, PRICE_FIELDS, read_csv

START, END = date(2025, 1, 1), date(2026, 12, 23)
HEADER = ("ticker", "trade_date", *PRICE_FIELDS, "volume")


def download(tickers: list[str]):
    return yf.download(
        tickers, start=START, end=END + timedelta(days=1),  # end is exclusive
        auto_adjust=False, group_by="ticker", progress=False,
    )


def to_bar(ticker: str, day, row) -> dict:
    prices = {name: Decimal(f"{row[name.title()]:.6f}") for name in PRICE_FIELDS}
    return {"ticker": ticker, "trade_date": day.date(), **prices,
            "volume": int(row["Volume"])}


def check_bar(bar: dict) -> None:
    lower, upper = sorted((bar["open"], bar["close"]))
    if not 0 < bar["low"] <= lower <= upper <= bar["high"]:
        raise SystemExit(f"Bad OHLC bar: {bar}")


def check_sessions(ticker: str, bars: list[dict]) -> None:
    expected = set(trading_days(START, END))
    difference = expected ^ {bar["trade_date"] for bar in bars}
    if difference:
        raise SystemExit(f"{ticker}: dates differ from the calendar: {sorted(difference)[:5]}")


def ticker_bars(ticker: str, frame) -> list[dict]:
    bars = [to_bar(ticker, day, row) for day, row in frame.dropna().iterrows()]
    check_sessions(ticker, bars)
    for bar in bars:
        check_bar(bar)
    return bars


def write_bars(bars: list[dict]) -> None:
    with open(DATA_DIR / "price_history.csv", "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=HEADER)
        writer.writeheader()
        writer.writerows(bars)


def main() -> None:
    tickers = [stock["ticker"] for stock in read_csv("stocks.csv")]
    frame = download(tickers)
    bars = [bar for ticker in tickers for bar in ticker_bars(ticker, frame[ticker])]
    write_bars(bars)
    print(f"Wrote {len(bars)} bars for {len(tickers)} tickers.")


if __name__ == "__main__":
    main()
