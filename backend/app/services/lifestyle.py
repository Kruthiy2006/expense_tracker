from calendar import monthrange
from collections.abc import Iterable
from decimal import ROUND_HALF_UP, Decimal

import pandas as pd
from sqlalchemy.orm import Session

from app.models import Transaction, User
from app.models.enums import TransactionType
from app.schemas.expense_api import CENT, DateFilters
from app.schemas.lifestyle import DeliveryUsage, ExpenseShare, LifestyleResponse, UsageGroup, UsageTotals, WeekdayUsage
from app.services.cadence import current_predictions
from app.services.demo_user import DemoUserScope
from app.services.transactions import in_period
from app.utils.dates import today_in_bengaluru
from app.utils.platforms import FOOD_PLATFORMS, GROCERY_PLATFORMS, delivery_platform

WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
MEAL_SLOTS = ("Breakfast", "Lunch", "Snack", "Dinner")
FOOD, GROCERY, OTHER = "food_delivery", "grocery_delivery", "other_expenses"


def _summary(count: int, spending: Decimal) -> UsageTotals:
    return UsageTotals(
        count=count, spending=spending,
        average_order_value=(spending / count).quantize(CENT, rounding=ROUND_HALF_UP) if count else None,
    )


EMPTY = _summary(0, Decimal("0.00"))


def _group_totals(frame: pd.DataFrame, keys: str | list[str]) -> dict:
    groups = frame.groupby(keys, sort=False)["amount"].agg(count="size", spending="sum")
    return {index: _summary(row.count, row.spending) for index, row in zip(groups.index, groups.itertuples(index=False))}


def _named_totals(groups: dict, names: Iterable[str]) -> list[UsageGroup]:
    return [UsageGroup(label=name, **groups.get(name, EMPTY).model_dump()) for name in names]


def _delivery_usage(frame: pd.DataFrame) -> DeliveryUsage:
    usage = _group_totals(frame, "platform")
    by_kind = _group_totals(frame, "segment")
    food, grocery = by_kind.get(FOOD, EMPTY), by_kind.get(GROCERY, EMPTY)
    return DeliveryUsage(
        total=_summary(food.count + grocery.count, food.spending + grocery.spending),
        food_delivery=food,
        grocery_delivery=grocery,
        food_platforms=_named_totals(usage, FOOD_PLATFORMS),
        grocery_platforms=_named_totals(usage, GROCERY_PLATFORMS),
    )


def _weekday_usage(frame: pd.DataFrame) -> list[WeekdayUsage]:
    weekday = _group_totals(frame, "weekday")
    segments = _group_totals(frame, ["weekday", "segment"])
    return [
        WeekdayUsage(
            weekday=name, total=weekday.get(index, EMPTY),
            food_delivery=segments.get((index, FOOD), EMPTY),
            grocery_delivery=segments.get((index, GROCERY), EMPTY),
            other_expenses=segments.get((index, OTHER), EMPTY),
        )
        for index, name in enumerate(WEEKDAYS)
    ]


def _expense_split(frame: pd.DataFrame) -> list[ExpenseShare]:
    groups = _group_totals(frame, "is_essential")
    essential, discretionary = groups.get(True, EMPTY), groups.get(False, EMPTY)
    total = essential.spending + discretionary.spending
    essential_percent = (essential.spending * 100 / total).quantize(CENT, rounding=ROUND_HALF_UP) if total else None
    discretionary_percent = Decimal(100) - essential_percent if essential_percent is not None else None
    return [
        ExpenseShare(label=label, spending_percent=percent, **group.model_dump())
        for label, percent, group in (
            ("Essential", essential_percent, essential), ("Discretionary", discretionary_percent, discretionary),
        )
    ]


def get_lifestyle(session: Session, scope: DemoUserScope, filters: DateFilters) -> LifestyleResponse:
    today = today_in_bengaluru()
    start, end = filters.bounds() or (
        today.replace(day=1), today.replace(day=monthrange(today.year, today.month)[1]),
    )
    predictions = current_predictions(session, scope, as_of=today)
    currency = session.scalar(scope.select(User).with_only_columns(User.currency))
    query = in_period(scope.select(Transaction), (start, end)).where(
        Transaction.transaction_type == TransactionType.CONSUMPTION_EXPENSE,
    ).with_only_columns(
        Transaction.date, Transaction.platform, Transaction.order_meal_slot, Transaction.is_essential, Transaction.amount,
    )
    frame = pd.DataFrame.from_records(
        session.execute(query).all(), columns=["date", "platform", "meal_slot", "is_essential", "amount"],
    )
    frame["weekday"] = frame["date"].map(lambda value: value.weekday())
    frame["platform"] = frame["platform"].map(delivery_platform)
    frame["segment"] = frame["platform"].map({
        **dict.fromkeys(FOOD_PLATFORMS, FOOD), **dict.fromkeys(GROCERY_PLATFORMS, GROCERY),
    }).fillna(OTHER)
    frame["meal_slot"] = frame["meal_slot"].map(lambda value: (value or "").strip().title() or None)
    meals = frame.loc[frame["meal_slot"].notna() | (frame["segment"] == FOOD)].copy()
    meals["meal_slot"] = meals["meal_slot"].fillna("Unspecified")
    slots = _group_totals(meals, "meal_slot")
    slot_names = [*MEAL_SLOTS, *sorted(slots.keys() - set(MEAL_SLOTS) - {"Unspecified"}), "Unspecified"]
    return LifestyleResponse(
        start_date=start, end_date=end, as_of=today, currency=currency, delivery=_delivery_usage(frame),
        meal_slots=_named_totals(slots, slot_names), weekdays=_weekday_usage(frame),
        expense_split=_expense_split(frame), cadence_profiles=predictions,
    )
