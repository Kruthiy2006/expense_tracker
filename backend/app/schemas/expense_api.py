from calendar import monthrange
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated, Self

from pydantic import BaseModel, Field, StringConstraints, model_validator

from app.models.enums import TransactionType
from app.schemas.common import Label, Money, WriteSchema
from app.schemas.expense import ReceiptItemCreate, ReceiptItemRead, TransactionCreate, TransactionRead
from app.utils.dates import today_in_bengaluru

CENT = Decimal("0.01")
Month = Annotated[str, StringConstraints(pattern=r"^[0-9]{4}-(0[1-9]|1[0-2])$")]


class DateFilters(WriteSchema):
    month: Month | None = None
    start_date: date | None = None
    end_date: date | None = None

    @model_validator(mode="after")
    def validate_dates(self) -> Self:
        if self.month and (self.start_date is not None or self.end_date is not None):
            raise ValueError("Use month or a date range")
        if self.month and self.month.startswith("0000-"):
            raise ValueError("The month must have a valid year")
        if (self.start_date is None) != (self.end_date is None):
            raise ValueError("Provide both start_date and end_date")
        if self.start_date and self.start_date > self.end_date:
            raise ValueError("start_date must be on or before end_date")
        return self

    def bounds(self) -> tuple[date, date] | None:
        if self.month:
            first = date.fromisoformat(f"{self.month}-01")
            return first, first.replace(day=monthrange(first.year, first.month)[1])
        if self.start_date is not None:
            return self.start_date, self.end_date
        return None


class TransactionFilters(DateFilters):
    category: Label | None = None
    platform: Label | None = None
    search: Annotated[str, StringConstraints(strip_whitespace=True, max_length=160)] = ""
    transaction_type: TransactionType | None = None
    page: int = Field(1, ge=1, le=1_000_000)
    page_size: int = Field(15, ge=1, le=100)


class ReceiptEntry(ReceiptItemCreate):
    category: Label | None = None
    total_price: Money | None = None

    def line_total(self) -> Decimal:
        return (self.quantity * self.unit_price).quantize(CENT, rounding=ROUND_HALF_UP)

    @model_validator(mode="after")
    def validate_total(self) -> Self:
        if self.total_price is not None and self.total_price != self.line_total():
            raise ValueError("Receipt line total must equal quantity × unit price, rounded to paise")
        return self


class TransactionWithReceiptCreate(TransactionCreate):
    notes: Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)] | None = None
    transaction_type: TransactionType = TransactionType.CONSUMPTION_EXPENSE
    receipt_items: list[ReceiptEntry] = Field(default_factory=list, max_length=50)

    @model_validator(mode="after")
    def validate_receipt(self) -> Self:
        if self.date > today_in_bengaluru():
            raise ValueError("Transaction date cannot be in the future")
        if self.receipt_items:
            if self.transaction_type != TransactionType.CONSUMPTION_EXPENSE:
                raise ValueError("Receipt entries are supported for consumption expenses")
            if sum((item.line_total() for item in self.receipt_items), Decimal(0)) != self.amount:
                raise ValueError("Transaction amount must equal the sum of receipt lines, including any delivery fee")
        return self


class TransactionSummary(TransactionRead):
    has_receipt: bool


class TransactionDetail(TransactionRead):
    receipt_items: list[ReceiptItemRead]


class ReceiptSKUOption(BaseModel):
    sku_code: str
    item_name: str


class TransactionPage(BaseModel):
    items: list[TransactionSummary]
    total: int
    page: int
    page_size: int
    categories: list[str]
    platforms: list[str]
    receipt_skus: list[ReceiptSKUOption]


class SpendingGroup(BaseModel):
    name: str
    amount: Decimal


class TrendBucket(BaseModel):
    start_date: date
    end_date: date
    amount: Decimal


class CategoryAllocation(BaseModel):
    category: str
    allocated_amount: Decimal
    used_amount: Decimal
    remaining_amount: Decimal


class DashboardResponse(BaseModel):
    start_date: date
    end_date: date
    currency: str
    income: Decimal
    consumption_expenses: Decimal
    investment_contributions: Decimal
    unallocated_cash: Decimal
    savings_rate: Decimal | None
    category_spending: list[SpendingGroup]
    weekly_trend: list[TrendBucket]
    monthly_trend: list[TrendBucket]
    top_merchants: list[SpendingGroup]
    remaining_allocations: list[CategoryAllocation]
    recent_transactions: list[TransactionSummary]
