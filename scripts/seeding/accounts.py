"""Generate traders and their portfolios."""
from collections import Counter
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from random import Random

from faker import Faker

from seeding.simulate import Account

COUNTRIES, COUNTRY_WEIGHTS = ("PK", "US", "GB", "AE", "CA"), (50, 20, 12, 10, 8)
RISK_TIERS, RISK_WEIGHTS = ("CONSERVATIVE", "MODERATE", "AGGRESSIVE"), (30, 50, 20)
SIGNUP_START = datetime(2024, 1, 1, tzinfo=timezone.utc)
SIGNUP_SECONDS = 365 * 24 * 60 * 60
OPENING_CASH = (10_000, 250_000)


def trader_row(fake: Faker, rng: Random) -> dict:
    joined = SIGNUP_START + timedelta(seconds=rng.randrange(SIGNUP_SECONDS))
    return {
        "name": fake.name(),
        "email": fake.unique.safe_email(),
        "risk_tier": rng.choices(RISK_TIERS, RISK_WEIGHTS)[0],
        "country": rng.choices(COUNTRIES, COUNTRY_WEIGHTS)[0],
        "created_at": joined,
        "updated_at": joined,
    }


def trader_rows(rng: Random, seed: int, count: int) -> list[dict]:
    fake = Faker()
    fake.seed_instance(seed)
    return [trader_row(fake, rng) for _ in range(count)]


def portfolio_owners(rng: Random, n_traders: int, n_portfolios: int) -> list[int]:
    """One trader id per portfolio; every trader gets at least one."""
    everyone = range(1, n_traders + 1)
    return sorted([*everyone, *rng.choices(everyone, k=n_portfolios - n_traders)])


def open_accounts(rng: Random, count: int) -> list[Account]:
    return [Account(i, Decimal(rng.randint(*OPENING_CASH))) for i in range(1, count + 1)]


def portfolio_rows(owners: list[int], accounts: list[Account], traders: list[dict]):
    """Build after the simulation, so cash_balance is the closing balance."""
    seen: Counter = Counter()
    rows = []
    for trader_id, account in zip(owners, accounts):
        seen[trader_id] += 1
        joined = traders[trader_id - 1]["created_at"]
        name = "Main" if seen[trader_id] == 1 else f"Portfolio {seen[trader_id]}"
        rows.append({
            "trader_id": trader_id, "name": name, "cash_balance": account.cash,
            "created_at": joined, "updated_at": joined,
        })
    return rows
