"""Fill the database with reproducible sample data."""
import argparse

from app.db.session import make_engine
from seeding.dataset import build_dataset
from seeding.load import load


def positive_int(value: str) -> int:
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return number


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trades", type=positive_int, default=10_000)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--reset", action="store_true", help="replace existing data")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    dataset = build_dataset(args.seed, args.trades)
    load(make_engine(), dataset, args.reset)
    for model, rows in dataset:
        print(f"{model.__tablename__}: {len(rows)}")


if __name__ == "__main__":
    main()
