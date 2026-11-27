from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, CheckConstraint, Enum, ForeignKey, Index, Numeric, String, UniqueConstraint, false
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, Money, Quantity, money_check, quantity_check
from app.models.enums import ProductUnit

if TYPE_CHECKING:
    from app.models.cart import SmartCartItem
    from app.models.expense import ReceiptItem
    from app.models.user import User


class Product(Base):
    __tablename__ = "products"

    id: Mapped[int] = mapped_column(primary_key=True)
    comparison_key: Mapped[str] = mapped_column(String(120), unique=True)
    name: Mapped[str] = mapped_column(String(160))
    base_unit: Mapped[ProductUnit] = mapped_column(
        Enum(ProductUnit, native_enum=False, create_constraint=True, validate_strings=True)
    )

    skus: Mapped[list[ProductSKU]] = relationship(back_populates="product", passive_deletes="all")


class ProductSKU(Base):
    __tablename__ = "product_skus"
    __table_args__ = (
        UniqueConstraint("sku_code", "product_id"),
        Index(None, "product_id", "brand", "package_quantity"),
        quantity_check("package_quantity"),
    )

    sku_code: Mapped[str] = mapped_column(String(80), primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="RESTRICT"))
    item_name: Mapped[str] = mapped_column(String(160))
    brand: Mapped[str] = mapped_column(String(120))
    package_quantity: Mapped[Quantity]

    product: Mapped[Product] = relationship(back_populates="skus")
    catalog_prices: Mapped[list[SKUCatalogPrice]] = relationship(back_populates="sku", passive_deletes="all")
    cadence_profiles: Mapped[list[SKUCadenceProfile]] = relationship(back_populates="sku", passive_deletes="all")
    receipt_items: Mapped[list[ReceiptItem]] = relationship(back_populates="sku", passive_deletes="all")
    cart_items: Mapped[list[SmartCartItem]] = relationship(
        foreign_keys="[SmartCartItem.sku_code, SmartCartItem.product_id]",
        back_populates="sku",
        passive_deletes="all",
    )
    alternative_cart_items: Mapped[list[SmartCartItem]] = relationship(
        primaryjoin="and_(ProductSKU.sku_code == foreign(SmartCartItem.alternative_sku_code), "
        "ProductSKU.product_id == SmartCartItem.product_id)",
        back_populates="alternative_sku",
        passive_deletes="all",
    )


class SKUCatalogPrice(Base):
    __tablename__ = "sku_catalog_prices"
    __table_args__ = (
        UniqueConstraint("sku_code", "platform", "currency"),
        CheckConstraint("length(currency) = 3 AND currency = upper(currency)", name="currency_format"),
        money_check("price"),
        money_check("delivery_fee"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    sku_code: Mapped[str] = mapped_column(ForeignKey("product_skus.sku_code", ondelete="RESTRICT"))
    item_name: Mapped[str] = mapped_column(String(160))
    platform: Mapped[str] = mapped_column(String(80))
    brand: Mapped[str] = mapped_column(String(120))
    unit: Mapped[str] = mapped_column(String(40))
    currency: Mapped[str] = mapped_column(String(3))
    price: Mapped[Money]
    delivery_fee: Mapped[Money] = mapped_column(server_default="0")
    in_stock: Mapped[bool] = mapped_column(Boolean(create_constraint=True, name="in_stock_bool"), server_default=false())

    sku: Mapped[ProductSKU] = relationship(back_populates="catalog_prices")


class SKUCadenceProfile(Base):
    __tablename__ = "sku_cadence_profiles"
    __table_args__ = (
        UniqueConstraint("user_id", "sku_code"),
        Index(None, "user_id", "next_predicted_due_date"),
        CheckConstraint("median_interval_days BETWEEN 0 AND 99999999.99", name="median_interval_valid"),
        CheckConstraint("std_dev_days BETWEEN 0 AND 99999999.99", name="std_dev_valid"),
        CheckConstraint("confidence_score BETWEEN 0 AND 1", name="confidence_valid"),
        CheckConstraint("next_predicted_due_date >= last_purchased_date", name="dates_ordered"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    sku_code: Mapped[str] = mapped_column(ForeignKey("product_skus.sku_code", ondelete="RESTRICT"), index=True)
    item_name: Mapped[str] = mapped_column(String(160))
    median_interval_days: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    std_dev_days: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    last_purchased_date: Mapped[date]
    next_predicted_due_date: Mapped[date]
    confidence_score: Mapped[Decimal] = mapped_column(Numeric(5, 4))

    user: Mapped[User] = relationship(back_populates="sku_cadence_profiles")
    sku: Mapped[ProductSKU] = relationship(back_populates="cadence_profiles")
