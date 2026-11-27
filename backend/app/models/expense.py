from __future__ import annotations

from datetime import date, datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, Index, String, Text, UniqueConstraint, false, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, Money, Quantity, money_check, quantity_check
from app.models.enums import TransactionType

if TYPE_CHECKING:
    from app.models.product import ProductSKU
    from app.models.user import User


class BudgetAllocation(Base):
    __tablename__ = "budget_allocations"
    __table_args__ = (
        UniqueConstraint("user_id", "category"),
        money_check("allocated_amount"),
        money_check("auto_calibrated_amount"),
        money_check("weekly_cap_amount"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    category: Mapped[str] = mapped_column(String(80))
    allocated_amount: Mapped[Money]
    auto_calibrated_amount: Mapped[Money | None]
    weekly_cap_amount: Mapped[Money | None]
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    user: Mapped[User] = relationship(back_populates="budget_allocations")


class Transaction(Base):
    __tablename__ = "transactions"
    __table_args__ = (Index(None, "user_id", "date"), money_check("amount"))

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    date: Mapped[date]
    merchant: Mapped[str] = mapped_column(String(160))
    platform: Mapped[str | None] = mapped_column(String(80))
    category: Mapped[str] = mapped_column(String(80))
    amount: Mapped[Money]
    transaction_type: Mapped[TransactionType] = mapped_column(
        Enum(TransactionType, native_enum=False, create_constraint=True, validate_strings=True)
    )
    is_essential: Mapped[bool] = mapped_column(Boolean(create_constraint=True, name="is_essential_bool"), server_default=false())
    order_meal_slot: Mapped[str | None] = mapped_column(String(40))
    notes: Mapped[str | None] = mapped_column(Text)

    user: Mapped[User] = relationship(back_populates="transactions")
    receipt_items: Mapped[list[ReceiptItem]] = relationship(
        back_populates="transaction", passive_deletes="all", order_by="ReceiptItem.id",
    )


class ReceiptItem(Base):
    __tablename__ = "receipt_items"
    __table_args__ = (quantity_check("quantity"), money_check("unit_price"), money_check("total_price"))

    id: Mapped[int] = mapped_column(primary_key=True)
    transaction_id: Mapped[int] = mapped_column(ForeignKey("transactions.id", ondelete="RESTRICT"), index=True)
    sku_code: Mapped[str | None] = mapped_column(ForeignKey("product_skus.sku_code", ondelete="RESTRICT"), index=True)
    item_name: Mapped[str] = mapped_column(String(160))
    brand: Mapped[str | None] = mapped_column(String(120))
    category: Mapped[str] = mapped_column(String(80))
    quantity: Mapped[Quantity]
    unit: Mapped[str] = mapped_column(String(40))
    unit_price: Mapped[Money]
    total_price: Mapped[Money]

    transaction: Mapped[Transaction] = relationship(back_populates="receipt_items")
    sku: Mapped[ProductSKU | None] = relationship(back_populates="receipt_items")
