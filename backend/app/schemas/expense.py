from datetime import date as CalendarDate
from datetime import datetime

from pydantic import PositiveInt, StrictBool

from app.models.enums import TransactionType
from app.schemas.common import (
    Label, LongName, Money, Name, Quantity, ReadSchema, ShortLabel, UpdateSchema, WriteSchema,
)


class BudgetAllocationCreate(WriteSchema):
    category: Label
    allocated_amount: Money
    auto_calibrated_amount: Money | None = None
    weekly_cap_amount: Money | None = None


class BudgetAllocationUpdate(UpdateSchema):
    nullable_fields = frozenset({"auto_calibrated_amount", "weekly_cap_amount"})

    category: Label | None = None
    allocated_amount: Money | None = None
    auto_calibrated_amount: Money | None = None
    weekly_cap_amount: Money | None = None


class BudgetAllocationRead(BudgetAllocationCreate, ReadSchema):
    id: PositiveInt
    user_id: PositiveInt
    updated_at: datetime


class TransactionCreate(WriteSchema):
    date: CalendarDate
    merchant: LongName
    platform: Label | None = None
    category: Label
    amount: Money
    transaction_type: TransactionType
    is_essential: StrictBool = False
    order_meal_slot: ShortLabel | None = None
    notes: str | None = None


class TransactionUpdate(UpdateSchema):
    nullable_fields = frozenset({"platform", "order_meal_slot", "notes"})

    date: CalendarDate | None = None
    merchant: LongName | None = None
    platform: Label | None = None
    category: Label | None = None
    amount: Money | None = None
    transaction_type: TransactionType | None = None
    is_essential: StrictBool | None = None
    order_meal_slot: ShortLabel | None = None
    notes: str | None = None


class TransactionRead(TransactionCreate, ReadSchema):
    id: PositiveInt
    user_id: PositiveInt


class ReceiptItemCreate(WriteSchema):
    sku_code: Label | None = None
    item_name: LongName
    brand: Name | None = None
    category: Label
    quantity: Quantity
    unit: ShortLabel
    unit_price: Money
    total_price: Money


class ReceiptItemUpdate(UpdateSchema):
    nullable_fields = frozenset({"sku_code", "brand"})

    sku_code: Label | None = None
    item_name: LongName | None = None
    brand: Name | None = None
    category: Label | None = None
    quantity: Quantity | None = None
    unit: ShortLabel | None = None
    unit_price: Money | None = None
    total_price: Money | None = None


class ReceiptItemRead(ReceiptItemCreate, ReadSchema):
    id: PositiveInt
    transaction_id: PositiveInt
