from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, CreatedAt, Money, money_check

if TYPE_CHECKING:
    from app.models.cart import SmartCartOrder
    from app.models.expense import BudgetAllocation, Transaction
    from app.models.insight import AIInsight
    from app.models.product import SKUCadenceProfile


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        money_check("monthly_income"),
        CheckConstraint("length(currency) = 3 AND currency = upper(currency)", name="currency_format"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    city: Mapped[str] = mapped_column(String(120))
    monthly_income: Mapped[Money]
    currency: Mapped[str] = mapped_column(String(3))
    created_at: Mapped[CreatedAt]

    budget_allocations: Mapped[list[BudgetAllocation]] = relationship(back_populates="user", passive_deletes="all")
    transactions: Mapped[list[Transaction]] = relationship(back_populates="user", passive_deletes="all")
    sku_cadence_profiles: Mapped[list[SKUCadenceProfile]] = relationship(back_populates="user", passive_deletes="all")
    smart_cart_orders: Mapped[list[SmartCartOrder]] = relationship(back_populates="user", passive_deletes="all")
    ai_insights: Mapped[list[AIInsight]] = relationship(back_populates="user", passive_deletes="all")
