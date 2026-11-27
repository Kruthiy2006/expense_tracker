from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel

from app.schemas.common import ReadSchema


class UsageTotals(BaseModel):
    count: int
    spending: Decimal
    average_order_value: Decimal | None


class UsageGroup(UsageTotals):
    label: str


class DeliveryUsage(BaseModel):
    total: UsageTotals
    food_delivery: UsageTotals
    grocery_delivery: UsageTotals
    food_platforms: list[UsageGroup]
    grocery_platforms: list[UsageGroup]


class WeekdayUsage(BaseModel):
    weekday: str
    total: UsageTotals
    food_delivery: UsageTotals
    grocery_delivery: UsageTotals
    other_expenses: UsageTotals


class ExpenseShare(UsageGroup):
    spending_percent: Decimal | None


class CadencePrediction(ReadSchema):
    sku_code: str
    item_name: str
    median_interval_days: Decimal
    std_dev_days: Decimal
    last_purchased_date: date
    next_predicted_due_date: date
    confidence_score: Decimal
    status: Literal["due", "upcoming", "overdue"]
    days_until_due: int
    progress_percent: int


class LifestyleResponse(BaseModel):
    start_date: date
    end_date: date
    as_of: date
    currency: str
    delivery: DeliveryUsage
    meal_slots: list[UsageGroup]
    weekdays: list[WeekdayUsage]
    expense_split: list[ExpenseShare]
    cadence_profiles: list[CadencePrediction]
