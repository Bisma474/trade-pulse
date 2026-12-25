"""Column types shared by the models (docs/schema-design.md section 2)."""
from datetime import datetime
from decimal import Decimal
from typing import Annotated

from sqlalchemy import BigInteger, DateTime, ForeignKey, Identity, Numeric, func
from sqlalchemy.orm import mapped_column

BigPk = Annotated[int, mapped_column(BigInteger, Identity(always=True), primary_key=True)]
BigInt = Annotated[int, mapped_column(BigInteger)]
Price = Annotated[Decimal, mapped_column(Numeric(18, 6))]
Quantity = Annotated[Decimal, mapped_column(Numeric(18, 4))]
Money = Annotated[Decimal, mapped_column(Numeric(20, 4))]
Moment = Annotated[datetime, mapped_column(DateTime(timezone=True))]
Timestamp = Annotated[
    datetime, mapped_column(DateTime(timezone=True), server_default=func.now())
]


def restrict_fk(target: str, name: str) -> ForeignKey:
    return ForeignKey(target, name=name, ondelete="RESTRICT", onupdate="RESTRICT")
