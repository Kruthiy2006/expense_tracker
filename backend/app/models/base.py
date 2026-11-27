from datetime import datetime
from decimal import Decimal
from typing import Annotated

from sqlalchemy import CheckConstraint, DateTime, MetaData, Numeric, func
from sqlalchemy.orm import DeclarativeBase, mapped_column


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention={
        "pk": "pk_%(table_name)s",
        "fk": "fk_%(table_name)s_%(column_0_N_name)s_%(referred_table_name)s",
        "uq": "uq_%(table_name)s_%(column_0_N_name)s",
        "ix": "ix_%(table_name)s_%(column_0_N_name)s",
        "ck": "ck_%(table_name)s_%(constraint_name)s",
    })


Money = Annotated[Decimal, mapped_column(Numeric(14, 2))]
Quantity = Annotated[Decimal, mapped_column(Numeric(12, 3))]
CreatedAt = Annotated[datetime, mapped_column(DateTime(timezone=True), server_default=func.now())]


def money_check(column: str) -> CheckConstraint:
    return CheckConstraint(
        f"{column} BETWEEN 0 AND 999999999999.99 AND {column} = round({column}, 2)",
        name=f"{column}_valid",
    )


def quantity_check(column: str) -> CheckConstraint:
    return CheckConstraint(
        f"{column} > 0 AND {column} <= 999999999.999 AND {column} = round({column}, 3)",
        name=f"{column}_valid",
    )
