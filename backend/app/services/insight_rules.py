import hashlib
import json
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_DOWN, Decimal

from app.config.settings import settings
from app.models import Transaction
from app.models.enums import BudgetCategory, TransactionType
from app.schemas.budget import BudgetOverview
from app.schemas.expense_api import CENT
from app.schemas.insight import Severity, WeeklyCapAction
from app.utils.platforms import FOOD_PLATFORMS, delivery_platform

FOOD_DELIVERY_SURGE = "food_delivery_surge"
WEEKLY_ORDERING = "weekly_ordering_frequency"
CATEGORY_UTILISATION = "category_budget_utilisation"
GROCERY_BUNDLING = "grocery_bundling"
ALTERNATIVE_SKU = "alternative_sku_savings"
ZERO = Decimal("0.00")


@dataclass(frozen=True)
class InsightCandidate:
    insight_type: str
    period: str
    severity: Severity
    title: str
    description: str
    calculation: str
    subjects: tuple[str, ...] = ()
    potential_savings: Decimal | None = None
    action: WeeklyCapAction | None = None

    @property
    def condition_key(self) -> str:
        identity = json.dumps([self.insight_type, self.period, self.subjects], separators=(",", ":"))
        return hashlib.sha256(identity.encode()).hexdigest()


@dataclass(frozen=True)
class RuleContext:
    today: date
    budget: BudgetOverview
    transactions: list[Transaction]

    @property
    def month(self) -> str:
        return self.today.isoformat()[:7]

    def money(self, amount: Decimal) -> str:
        return f"{self.budget.currency} {amount:.2f}"

    def food_delivery(self, start: date, end: date) -> list[Transaction]:
        return [
            row for row in self.transactions
            if start <= row.date <= end and row.transaction_type == TransactionType.CONSUMPTION_EXPENSE
            and delivery_platform(row.platform) in FOOD_PLATFORMS
        ]


def food_delivery_surge(context: RuleContext) -> InsightCandidate | None:
    first = context.today.replace(day=1)
    previous_end = first - timedelta(days=1)
    previous_first = previous_end.replace(day=1)
    days = min(context.today.day, previous_end.day)
    current_cutoff = first.replace(day=days)
    previous_cutoff = previous_first.replace(day=days)
    current = sum((row.amount for row in context.food_delivery(first, current_cutoff)), ZERO)
    previous = sum((row.amount for row in context.food_delivery(previous_first, previous_cutoff)), ZERO)
    if current <= previous:
        return None
    calculation = (
        f"{context.money(current)} from {first.isoformat()} through {current_cutoff.isoformat()} compared with "
        f"{context.money(previous)} from {previous_first.isoformat()} through {previous_cutoff.isoformat()}. "
        "Both periods contain the same number of days and use recorded Swiggy and Zomato consumption expenses."
    )
    if previous == 0:
        return InsightCandidate(
            FOOD_DELIVERY_SURGE, context.month, "info", "Food delivery spending started",
            "Food delivery spending is positive for this period. The matching period last month had zero spending.",
            calculation + " A percentage change is unavailable with a zero baseline.",
        )
    increase = (current - previous) * 100 / previous
    if increase < 20:
        return None
    return InsightCandidate(
        FOOD_DELIVERY_SURGE, context.month, "high" if increase >= 50 else "warning",
        "Food delivery spending increased", f"Food delivery spending is {increase:.1f}% higher than in the matching period last month.",
        calculation + " Percentage increase equals the difference divided by the previous amount.",
    )


def weekly_ordering(context: RuleContext) -> InsightCandidate | None:
    plan = context.budget
    week = plan.weekly_food_delivery
    if week.cap_amount is not None or plan.is_overallocated or plan.monthly_income <= 0 or plan.currency != "INR":
        return None
    food = next(row for row in plan.categories if row.category == BudgetCategory.FOOD)
    count = len(context.food_delivery(week.start_date, context.today))
    if count < 3 or food.allocated_amount <= 0:
        return None
    target = settings.weekly_food_delivery_cap_suggestion.quantize(CENT, rounding=ROUND_DOWN)
    weekly_share = (food.allocated_amount * 12 / 52).quantize(CENT, rounding=ROUND_DOWN)
    cap = min(target, weekly_share)
    if cap <= 0:
        return None
    return InsightCandidate(
        WEEKLY_ORDERING, week.start_date.isoformat(), "warning" if count >= 5 else "info", "Set a weekly food delivery cap",
        f"You recorded {count} food delivery orders this week. A {context.money(cap)} cap can help you track future orders.",
        f"{count} Swiggy and Zomato consumption transactions from Monday {week.start_date.isoformat()} through "
        f"{context.today.isoformat()}. The suggested cap is the smaller of {context.money(target)} and the weekly share of your "
        f"{context.money(food.allocated_amount)} monthly Food & Groceries allocation (allocation × 12 ÷ 52).",
        action=WeeklyCapAction(type="set_weekly_food_delivery_cap", amount=cap),
    )


def category_utilisation(context: RuleContext) -> list[InsightCandidate]:
    candidates = []
    for row in context.budget.categories:
        percent = row.utilisation_percent
        if not row.is_overspent and (percent is None or percent < 80):
            continue
        if row.is_overspent:
            heading = f"{row.category} is over budget"
        elif row.allocated_amount > 0 and row.used_amount == row.allocated_amount:
            heading = f"{row.category} has reached its allocation"
        else:
            heading = f"{row.category} is nearing its allocation"
        candidates.append(InsightCandidate(
            CATEGORY_UTILISATION, context.month, "high" if row.is_overspent else "warning", heading,
            f"Recorded spending is {context.money(row.used_amount)} against {context.money(row.allocated_amount)} allocated.",
            f"Calendar-month consumption and investment spending in {row.category}, excluding income. "
            + (f"Spent ÷ allocated × 100 = {percent:.2f}%." if percent is not None else "The allocation is zero, so a utilisation percentage is unavailable."),
            subjects=(row.category,),
        ))
    return candidates
