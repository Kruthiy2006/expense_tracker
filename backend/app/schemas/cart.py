from datetime import datetime
from decimal import Decimal
from typing import Self

from pydantic import PositiveInt, StrictBool, model_validator

from app.models.enums import SmartCartStatus
from app.schemas.common import Label, LongName, Money, Name, Quantity, ReadSchema, UpdateSchema, WriteSchema


class SmartCartOrderCreate(WriteSchema):
    selected_platform: Label | None = None
    total_amount: Money = Decimal("0")
    total_savings: Money = Decimal("0")


class SmartCartOrderUpdate(UpdateSchema):
    nullable_fields = frozenset({"selected_platform"})

    selected_platform: Label | None = None
    total_amount: Money | None = None
    total_savings: Money | None = None


class SmartCartOrderRead(SmartCartOrderCreate, ReadSchema):
    id: PositiveInt
    user_id: PositiveInt
    status: SmartCartStatus
    approved_at: datetime | None
    created_at: datetime


class SmartCartItemCreate(WriteSchema):
    sku_code: Label
    item_name: LongName
    quantity: Quantity
    selected_price: Money
    alternative_sku_code: Label | None = None
    alternative_brand: Name | None = None
    alternative_price: Money | None = None
    is_included: StrictBool = True

    @model_validator(mode="after")
    def validate_alternative(self) -> Self:
        if self.alternative_sku_code == self.sku_code:
            raise ValueError("The alternative SKU must differ from the selected SKU")
        return self


class SmartCartItemUpdate(UpdateSchema):
    nullable_fields = frozenset({"alternative_sku_code", "alternative_brand", "alternative_price"})

    item_name: LongName | None = None
    quantity: Quantity | None = None
    selected_price: Money | None = None
    alternative_sku_code: Label | None = None
    alternative_brand: Name | None = None
    alternative_price: Money | None = None
    is_included: StrictBool | None = None


class SmartCartItemRead(SmartCartItemCreate, ReadSchema):
    id: PositiveInt
    cart_id: PositiveInt
    product_id: PositiveInt
