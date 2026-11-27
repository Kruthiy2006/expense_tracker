from datetime import date, datetime
from typing import Literal, Self

from pydantic import BaseModel, JsonValue, PositiveInt, StrictBool, model_validator

from app.schemas.common import Label, LongName, Money, NonEmptyText, ReadSchema, ShortLabel, UpdateSchema, WriteSchema


class AIInsightCreate(WriteSchema):
    insight_type: Label
    severity: ShortLabel
    title: LongName
    description: NonEmptyText
    potential_savings: Money | None = None
    action_payload_json: dict[str, JsonValue] | None = None


class AIInsightUpdate(UpdateSchema):
    is_dismissed: StrictBool | None = None


class AIInsightRead(AIInsightCreate, ReadSchema):
    id: PositiveInt
    user_id: PositiveInt
    is_dismissed: StrictBool
    created_at: datetime


Severity = Literal["info", "warning", "high"]
InsightStatus = Literal["active", "resolved", "dismissed", "applied"]


class WeeklyCapAction(WriteSchema):
    type: Literal["set_weekly_food_delivery_cap"]
    amount: Money

    @model_validator(mode="after")
    def positive_amount(self) -> Self:
        if self.amount <= 0:
            raise ValueError("The suggested cap must be positive")
        return self


class ApplyInsight(WriteSchema):
    confirm: StrictBool
    amount: Money

    @model_validator(mode="after")
    def confirmed(self) -> Self:
        if not self.confirm:
            raise ValueError("Confirm the weekly cap before applying it")
        return self


class InsightView(BaseModel):
    id: PositiveInt
    insight_type: str
    severity: Severity
    title: str
    description: str
    calculation: str
    status: InsightStatus
    potential_savings: Money | None
    action: WeeklyCapAction | None
    created_at: datetime
    resolved_at: datetime | None


class InsightCounts(BaseModel):
    active: int
    resolved: int
    info: int
    warning: int
    high: int


class InsightFeed(BaseModel):
    as_of: date
    currency: str
    active: list[InsightView]
    resolved: list[InsightView]
    counts: InsightCounts
