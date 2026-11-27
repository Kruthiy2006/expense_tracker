from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, Field, JsonValue, StringConstraints

from app.schemas.common import WriteSchema

AssistantIntent = Literal[
    "spending_summary",
    "category_spending",
    "income_and_cash",
    "overspending_analysis",
    "remaining_budget",
    "food_delivery_spending",
    "upcoming_groceries",
    "smart_cart_comparison",
    "affordability_check",
    "unsupported",
]

MetricKind = Literal["currency", "percent", "count", "text"]
MetricTone = Literal["neutral", "positive", "warning", "negative"]
AppRoutePath = Literal["/", "/transactions", "/lifestyle", "/shopping", "/budget", "/insights"]

MessageText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]


class AssistantHistoryTurn(WriteSchema):
    role: Literal["user", "assistant"]
    content: MessageText


class AssistantChatRequest(WriteSchema):
    message: MessageText
    history: list[AssistantHistoryTurn] = Field(default_factory=list, max_length=20)


class AssistantPeriod(BaseModel):
    label: str
    start_date: date | None = None
    end_date: date | None = None


class AssistantMetric(BaseModel):
    key: str
    label: str
    value: str
    amount: Decimal | None = None
    kind: MetricKind = "text"
    tone: MetricTone = "neutral"


class AssistantLink(BaseModel):
    label: str
    path: AppRoutePath
    query: dict[str, str] = Field(default_factory=dict)


class AssistantChatResponse(BaseModel):
    intent: AssistantIntent
    answer: str
    metrics: list[AssistantMetric] = Field(default_factory=list)
    figures: dict[str, JsonValue] = Field(default_factory=dict)
    period: AssistantPeriod
    links: list[AssistantLink] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    suggested_questions: list[str] = Field(default_factory=list)
    engine: Literal["rule_based"] = "rule_based"
    disclaimer: str
