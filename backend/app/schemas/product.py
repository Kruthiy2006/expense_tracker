from datetime import date
from decimal import Decimal
from typing import Self

from pydantic import PositiveInt, StrictBool, model_validator

from app.models.enums import ProductUnit
from app.schemas.common import (
    Confidence, Currency, Days, Label, LongName, Money, Name, Quantity, ReadSchema,
    ShortLabel, UpdateSchema, WriteSchema,
)


class ProductCreate(WriteSchema):
    comparison_key: Name
    name: LongName
    base_unit: ProductUnit


class ProductUpdate(UpdateSchema):
    name: LongName | None = None


class ProductRead(ProductCreate, ReadSchema):
    id: PositiveInt


class ProductSKUCreate(WriteSchema):
    sku_code: Label
    product_id: PositiveInt
    item_name: LongName
    brand: Name
    package_quantity: Quantity


class ProductSKUUpdate(UpdateSchema):
    item_name: LongName | None = None
    brand: Name | None = None


class ProductSKURead(ProductSKUCreate, ReadSchema):
    pass


class SKUCatalogPriceCreate(WriteSchema):
    sku_code: Label
    item_name: LongName
    platform: Label
    brand: Name
    unit: ShortLabel
    currency: Currency
    price: Money
    delivery_fee: Money = Decimal("0")
    in_stock: StrictBool = False


class SKUCatalogPriceUpdate(UpdateSchema):
    item_name: LongName | None = None
    brand: Name | None = None
    unit: ShortLabel | None = None
    price: Money | None = None
    delivery_fee: Money | None = None
    in_stock: StrictBool | None = None


class SKUCatalogPriceRead(SKUCatalogPriceCreate, ReadSchema):
    id: PositiveInt


class SKUCadenceProfileCreate(WriteSchema):
    sku_code: Label
    item_name: LongName
    median_interval_days: Days
    std_dev_days: Days
    last_purchased_date: date
    next_predicted_due_date: date
    confidence_score: Confidence

    @model_validator(mode="after")
    def validate_dates(self) -> Self:
        if self.next_predicted_due_date < self.last_purchased_date:
            raise ValueError("The next due date must be on or after the last purchase")
        return self


class SKUCadenceProfileUpdate(UpdateSchema):
    item_name: LongName | None = None
    median_interval_days: Days | None = None
    std_dev_days: Days | None = None
    last_purchased_date: date | None = None
    next_predicted_due_date: date | None = None
    confidence_score: Confidence | None = None

    @model_validator(mode="after")
    def validate_dates(self) -> Self:
        if self.last_purchased_date is not None and self.next_predicted_due_date is not None:
            if self.next_predicted_due_date < self.last_purchased_date:
                raise ValueError("The next due date must be on or after the last purchase")
        return self


class SKUCadenceProfileRead(SKUCadenceProfileCreate, ReadSchema):
    id: PositiveInt
    user_id: PositiveInt
