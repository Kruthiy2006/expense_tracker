from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Literal, Self

from pydantic import BaseModel, Field, StrictBool, model_validator

from app.models.enums import ProductUnit
from app.schemas.common import Label, WriteSchema
from app.schemas.expense_api import CategoryAllocation

MAX_CART_LINES = 49
MAX_CART_PACKS = 9999


class ShoppingPlatform(StrEnum):
    BLINKIT = "Blinkit"
    ZEPTO = "Zepto"
    INSTAMART = "Swiggy Instamart"


class CartItemEdit(WriteSchema):
    sku_code: Label
    quantity: Annotated[int, Field(strict=True, ge=1, le=MAX_CART_PACKS)]
    is_included: StrictBool
    preferred_sku_code: Label | None = None


class CartEdit(WriteSchema):
    selected_platform: ShoppingPlatform
    items: list[CartItemEdit] = Field(max_length=MAX_CART_LINES, min_length=1)

    @model_validator(mode="after")
    def distinct_items(self) -> Self:
        if len({item.sku_code for item in self.items}) != len(self.items):
            raise ValueError("Each suggested SKU must appear once")
        return self


class CartApprovalRequest(WriteSchema):
    cart_id: Annotated[int, Field(strict=True, ge=1, le=2_147_483_647)]
    quote_token: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
    confirm: StrictBool

    @model_validator(mode="after")
    def explicit_confirmation(self) -> Self:
        if not self.confirm:
            raise ValueError("Confirm the simulated order before approval")
        return self


class ProductChoice(BaseModel):
    sku_code: str
    item_name: str
    brand: str
    package_quantity: Decimal
    available_platforms: list[ShoppingPlatform]


class ShoppingLine(BaseModel):
    sku_code: str
    item_name: str
    base_unit: ProductUnit
    package_quantity: Decimal
    next_predicted_due_date: date | None
    confidence_score: Decimal | None
    quantity: int
    is_included: bool
    preferred_sku_code: str | None
    choices: list[ProductChoice]


class QuotedLine(BaseModel):
    anchor_sku_code: str
    sku_code: str
    item_name: str
    brand: str
    base_unit: ProductUnit
    package_quantity: Decimal
    package_count: int
    package_price: Decimal
    price_per_base_unit: Decimal
    subtotal: Decimal


class PlatformQuote(BaseModel):
    platform: ShoppingPlatform
    items: list[QuotedLine]
    unavailable_skus: list[str]
    merchandise_total: Decimal
    delivery_fee: Decimal
    total: Decimal | None


class CartView(BaseModel):
    id: int | None
    selected_platform: ShoppingPlatform | None
    items: list[ShoppingLine]
    platforms: list[PlatformQuote]
    baseline_total: Decimal | None
    potential_savings: Decimal | None
    quote_token: str | None


class ApprovalInvoice(BaseModel):
    cart_id: int
    transaction_id: int
    transaction_date: date
    approved_at: datetime
    quote: PlatformQuote
    baseline_total: Decimal
    potential_savings: Decimal


class ShoppingResponse(BaseModel):
    as_of: date
    currency: str
    simulated: Literal[True] = True
    cart: CartView
    latest_approval: ApprovalInvoice | None
    grocery_budget: CategoryAllocation | None


class CartApprovalResponse(BaseModel):
    simulated: Literal[True] = True
    approval: ApprovalInvoice
    grocery_budget: CategoryAllocation | None
