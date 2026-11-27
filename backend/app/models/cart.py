from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    JSON, Boolean, CheckConstraint, DateTime, Enum, ForeignKey, ForeignKeyConstraint, Index, String, and_, true,
)
from sqlalchemy.orm import Mapped, foreign, mapped_column, relationship

from app.models.base import Base, CreatedAt, Money, Quantity, money_check, quantity_check
from app.models.enums import SmartCartStatus
from app.models.product import ProductSKU

if TYPE_CHECKING:
    from app.models.user import User


class SmartCartOrder(Base):
    __tablename__ = "smart_cart_orders"
    __table_args__ = (
        Index(None, "user_id", "status", "created_at"),
        money_check("total_amount"),
        money_check("total_savings"),
        CheckConstraint(
            "(status = 'DRAFT' AND approved_at IS NULL) OR "
            "(status = 'APPROVED' AND approved_at IS NOT NULL)",
            name="approval_consistency",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    status: Mapped[SmartCartStatus] = mapped_column(
        Enum(SmartCartStatus, native_enum=False, create_constraint=True, validate_strings=True),
        server_default=SmartCartStatus.DRAFT.value,
    )
    selected_platform: Mapped[str | None] = mapped_column(String(80))
    total_amount: Mapped[Money] = mapped_column(server_default="0")
    total_savings: Mapped[Money] = mapped_column(server_default="0")
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[CreatedAt]

    user: Mapped[User] = relationship(back_populates="smart_cart_orders")
    items: Mapped[list[SmartCartItem]] = relationship(
        back_populates="cart", passive_deletes="all", order_by="SmartCartItem.id",
    )


class SmartCartApproval(Base):
    __tablename__ = "smart_cart_approvals"

    cart_id: Mapped[int] = mapped_column(ForeignKey("smart_cart_orders.id", ondelete="RESTRICT"), primary_key=True)
    transaction_id: Mapped[int] = mapped_column(ForeignKey("transactions.id", ondelete="RESTRICT"), unique=True)
    invoice: Mapped[dict] = mapped_column(JSON)


class SmartCartItem(Base):
    __tablename__ = "smart_cart_items"
    __table_args__ = (
        ForeignKeyConstraint(
            ["sku_code", "product_id"], ["product_skus.sku_code", "product_skus.product_id"], ondelete="RESTRICT"
        ),
        ForeignKeyConstraint(
            ["alternative_sku_code", "product_id"],
            ["product_skus.sku_code", "product_skus.product_id"],
            ondelete="RESTRICT",
        ),
        quantity_check("quantity"),
        money_check("selected_price"),
        money_check("alternative_price"),
        CheckConstraint("alternative_sku_code <> sku_code", name="different_alternative_sku"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    cart_id: Mapped[int] = mapped_column(ForeignKey("smart_cart_orders.id", ondelete="RESTRICT"), index=True)
    sku_code: Mapped[str] = mapped_column(String(80), index=True)
    product_id: Mapped[int] = mapped_column()
    item_name: Mapped[str] = mapped_column(String(160))
    quantity: Mapped[Quantity]
    selected_price: Mapped[Money]
    alternative_sku_code: Mapped[str | None] = mapped_column(String(80), index=True)
    alternative_brand: Mapped[str | None] = mapped_column(String(120))
    alternative_price: Mapped[Money | None]
    is_included: Mapped[bool] = mapped_column(Boolean(create_constraint=True, name="is_included_bool"), server_default=true())
    use_best_equivalent: Mapped[bool] = mapped_column(Boolean, server_default=true())

    cart: Mapped[SmartCartOrder] = relationship(back_populates="items")
    sku: Mapped[ProductSKU] = relationship(foreign_keys=[sku_code, product_id], back_populates="cart_items")
    alternative_sku: Mapped[ProductSKU | None] = relationship(
        primaryjoin=lambda: and_(
            ProductSKU.sku_code == foreign(SmartCartItem.alternative_sku_code),
            ProductSKU.product_id == SmartCartItem.product_id,
        ),
        back_populates="alternative_cart_items",
    )
