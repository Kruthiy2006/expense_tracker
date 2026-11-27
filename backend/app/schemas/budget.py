from datetime import date
from decimal import Decimal
from typing import Annotated, Literal, Self

from pydantic import BaseModel, Field, StrictBool, model_validator

from app.models.enums import BudgetCategory
from app.schemas.common import Money, WriteSchema
from app.schemas.expense_api import CategoryAllocation, Month

Revision = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


class BudgetQuery(WriteSchema):
    month: Month | None = None

    @model_validator(mode="after")
    def valid_year(self) -> Self:
        if self.month and self.month.startswith("0000-"):
            raise ValueError("The month must have a valid year")
        return self


class AllocationInput(WriteSchema):
    category: BudgetCategory
    allocated_amount: Money


class ManualBudgetWrite(WriteSchema):
    mode: Literal["manual", "validate"] = "manual"
    allocations: list[AllocationInput] = Field(default_factory=list, max_length=len(BudgetCategory))
    weekly_food_delivery_cap: Money | None = None
    revision: Revision | None = None

    @model_validator(mode="after")
    def distinct_categories(self) -> Self:
        if len({item.category for item in self.allocations}) != len(self.allocations):
            raise ValueError("Each budget category must appear once")
        if not self.allocations and "weekly_food_delivery_cap" not in self.model_fields_set:
            raise ValueError("Provide an allocation or weekly cap to update")
        return self


class ApplyBudgetRecommendation(WriteSchema):
    mode: Literal["apply_recommendation"]
    preview_token: Revision
    confirm: StrictBool

    @model_validator(mode="after")
    def confirmed(self) -> Self:
        if not self.confirm:
            raise ValueError("Confirm the recommended allocations before applying them")
        return self


class BudgetCategoryState(CategoryAllocation):
    utilisation_percent: Decimal | None
    is_overspent: bool
    auto_calibrated_amount: Decimal | None


class WeeklyFoodDeliveryCap(BaseModel):
    start_date: date
    end_date: date
    cap_amount: Decimal | None
    spent_amount: Decimal
    remaining_amount: Decimal | None
    utilisation_percent: Decimal | None
    is_exceeded: bool


class BudgetOverview(BaseModel):
    month: str
    currency: str
    monthly_income: Decimal
    total_allocated: Decimal
    unallocated_amount: Decimal
    is_overallocated: bool
    categories: list[BudgetCategoryState]
    weekly_food_delivery: WeeklyFoodDeliveryCap
    revision: Revision


class BudgetRecommendationRow(BaseModel):
    category: BudgetCategory
    current_amount: Decimal
    median_spending: Decimal | None
    recommended_amount: Decimal | None


class BudgetRecommendation(BaseModel):
    status: Literal["ready", "insufficient_history", "infeasible"]
    months_used: list[str]
    history_count: int
    monthly_income: Decimal
    essential_obligations: Decimal
    current_total: Decimal
    recommended_total: Decimal | None
    unallocated_amount: Decimal | None
    allocations: list[BudgetRecommendationRow]
    warnings: list[str]
    preview_token: Revision | None
