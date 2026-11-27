import hashlib
import json
from calendar import monthrange
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal
from statistics import median

from sqlalchemy import extract, func
from sqlalchemy.orm import Session

from app.models import BudgetAllocation, Transaction, User
from app.models.enums import BudgetCategory, TransactionType
from app.schemas.budget import (
    ApplyBudgetRecommendation, BudgetCategoryState, BudgetOverview, BudgetRecommendation, BudgetRecommendationRow,
    ManualBudgetWrite, WeeklyFoodDeliveryCap,
)
from app.schemas.expense_api import CENT, CategoryAllocation
from app.services.demo_user import DemoUserScope
from app.services.transactions import in_period
from app.utils.platforms import FOOD_PLATFORMS, delivery_platform

ZERO = Decimal("0.00")
GOALS = (BudgetCategory.SAVINGS, BudgetCategory.EMERGENCY)
FIXED_ESSENTIALS = (BudgetCategory.RENT, BudgetCategory.BILLS)


class BudgetError(ValueError):
    def __init__(self, message: str, status: int = 422):
        super().__init__(message)
        self.status = status


@dataclass
class BudgetPlan:
    user_id: int
    income: Decimal
    currency: str
    rows: dict[BudgetCategory, BudgetAllocation]

    @property
    def amounts(self) -> dict[BudgetCategory, Decimal]:
        return {
            category: self.rows[category].allocated_amount if category in self.rows else ZERO
            for category in BudgetCategory
        }

    @property
    def cap(self) -> Decimal | None:
        row = self.rows.get(BudgetCategory.FOOD)
        return row.weekly_cap_amount if row else None


def _digest(data) -> str:
    return hashlib.sha256(json.dumps(data, sort_keys=True, default=str).encode()).hexdigest()


def _revision(plan: BudgetPlan) -> str:
    return _digest([plan.user_id, plan.currency, plan.income, plan.amounts, plan.cap])


def _plan(session: Session, scope: DemoUserScope) -> BudgetPlan:
    income, currency = session.execute(scope.select(User).with_only_columns(User.monthly_income, User.currency)).one()
    rows = session.scalars(scope.select(BudgetAllocation).where(BudgetAllocation.category.in_(list(BudgetCategory))))
    return BudgetPlan(scope.user_id, income, currency, {BudgetCategory(row.category): row for row in rows})


def _month_end(month: date) -> date:
    return month.replace(day=monthrange(month.year, month.month)[1])


def _eligible_spending(scope: DemoUserScope):
    return scope.select(Transaction).where(Transaction.transaction_type != TransactionType.INCOME)


def allocation_balance(category: str, allocated: Decimal, spent: Decimal) -> CategoryAllocation:
    return CategoryAllocation(
        category=category, allocated_amount=allocated, used_amount=spent, remaining_amount=allocated - spent,
    )


def monthly_category_balance(
    session: Session, scope: DemoUserScope, category: BudgetCategory, today: date,
) -> CategoryAllocation | None:
    allocation = session.scalar(scope.select(BudgetAllocation).where(BudgetAllocation.category == category))
    if allocation is None:
        return None
    query = in_period(_eligible_spending(scope), (today.replace(day=1), _month_end(today))).where(
        Transaction.category == category,
    ).with_only_columns(Transaction.amount)
    return allocation_balance(category, allocation.allocated_amount, sum(session.scalars(query), ZERO))


def _percent(spent: Decimal, allocated: Decimal) -> Decimal | None:
    return (spent * 100 / allocated).quantize(CENT, rounding=ROUND_HALF_UP) if allocated else None


def _week(session: Session, scope: DemoUserScope, today: date, cap: Decimal | None) -> WeeklyFoodDeliveryCap:
    start = today - timedelta(days=today.weekday())
    end = start + timedelta(days=6)
    query = in_period(scope.select(Transaction), (start, today)).where(
        Transaction.transaction_type == TransactionType.CONSUMPTION_EXPENSE, Transaction.platform.is_not(None),
    ).with_only_columns(Transaction.platform, Transaction.amount)
    spent = sum((amount for platform, amount in session.execute(query) if delivery_platform(platform) in FOOD_PLATFORMS), ZERO)
    return WeeklyFoodDeliveryCap(
        start_date=start, end_date=end, cap_amount=cap, spent_amount=spent,
        remaining_amount=cap - spent if cap is not None else None,
        utilisation_percent=_percent(spent, cap) if cap is not None else None,
        is_exceeded=cap is not None and spent > cap,
    )


def _overview(
    session: Session, scope: DemoUserScope, plan: BudgetPlan, month: date, today: date,
    amounts: dict[BudgetCategory, Decimal], cap: Decimal | None,
) -> BudgetOverview:
    query = in_period(_eligible_spending(scope), (month, _month_end(month))).where(
        Transaction.category.in_(list(BudgetCategory)),
    ).with_only_columns(Transaction.category, Transaction.amount)
    spent = defaultdict(lambda: ZERO)
    for category, amount in session.execute(query):
        spent[category] += amount
    categories = [
        BudgetCategoryState(
            **allocation_balance(category, amount, spent[category]).model_dump(),
            utilisation_percent=_percent(spent[category], amount), is_overspent=spent[category] > amount,
            auto_calibrated_amount=plan.rows[category].auto_calibrated_amount if category in plan.rows else None,
        )
        for category, amount in amounts.items()
    ]
    allocated = sum(amounts.values(), ZERO)
    return BudgetOverview(
        month=month.isoformat()[:7], currency=plan.currency, monthly_income=plan.income,
        total_allocated=allocated, unallocated_amount=plan.income - allocated, is_overallocated=allocated > plan.income,
        categories=categories, weekly_food_delivery=_week(session, scope, today, cap), revision=_revision(plan),
    )


def read_budget(session: Session, scope: DemoUserScope, month: date, today: date) -> BudgetOverview:
    plan = _plan(session, scope)
    return _overview(session, scope, plan, month, today, plan.amounts, plan.cap)


def _completed_months(session: Session, scope: DemoUserScope, today: date) -> list[date]:
    completed = scope.select(Transaction).where(Transaction.date < today.replace(day=1))
    first = session.scalar(completed.with_only_columns(func.min(Transaction.date)))
    if first is None:
        return []
    coverage_start = first if first.day == 1 else _month_end(first) + timedelta(days=1)
    year_column = extract("year", Transaction.date)
    month_column = extract("month", Transaction.date)
    observed = completed.where(Transaction.date >= coverage_start).with_only_columns(year_column, month_column).distinct()
    return sorted(date(int(year), int(month), 1) for year, month in session.execute(
        observed.order_by(year_column.desc(), month_column.desc()).limit(3),
    ))


def _historical_totals(session: Session, scope: DemoUserScope, months: list[date]):
    totals = {month: dict.fromkeys(BudgetCategory, ZERO) for month in months}
    essentials = {month: dict.fromkeys(BudgetCategory, ZERO) for month in months}
    outside_essentials = dict.fromkeys(months, ZERO)
    if months:
        query = in_period(_eligible_spending(scope), (months[0], _month_end(months[-1]))).with_only_columns(
            Transaction.date, Transaction.category, Transaction.amount, Transaction.is_essential, Transaction.transaction_type,
        )
        for day, category, amount, essential, kind in session.execute(query):
            month = day.replace(day=1)
            if month not in totals:
                continue
            is_obligation = kind == TransactionType.CONSUMPTION_EXPENSE and (essential or category in FIXED_ESSENTIALS)
            if category in totals[month]:
                totals[month][category] += amount
                if is_obligation:
                    essentials[month][category] += amount
            elif is_obligation:
                outside_essentials[month] += amount
    return totals, essentials, outside_essentials


def _rounded_median(values) -> Decimal:
    return median(list(values)).quantize(CENT, rounding=ROUND_HALF_UP)


def _fit(targets: dict[BudgetCategory, Decimal], available: Decimal) -> dict[BudgetCategory, Decimal]:
    total = sum(targets.values(), ZERO)
    if total <= available:
        return targets
    exact = {category: amount * available / total for category, amount in targets.items()}
    rounded = {category: value.quantize(CENT, rounding=ROUND_DOWN) for category, value in exact.items()}
    extra = int((available - sum(rounded.values(), ZERO)) / CENT)
    order = sorted(rounded, key=lambda category: exact[category] - rounded[category], reverse=True)
    for category in order[:extra]:
        rounded[category] += CENT
    return rounded


def _recommend(session: Session, scope: DemoUserScope, plan: BudgetPlan, today: date) -> BudgetRecommendation:
    months = _completed_months(session, scope, today)
    totals, essentials, outside_essentials = _historical_totals(session, scope, months)
    current = plan.amounts
    historical = {
        category: _rounded_median(row[category] for row in totals.values()) if months else None
        for category in BudgetCategory
    }
    floors = {
        category: _rounded_median(row[category] for row in essentials.values()) if months else ZERO
        for category in BudgetCategory
    }
    # A newer observed rent replaces an older typical rent, including when the amount falls.
    floors[BudgetCategory.RENT] = next(
        (essentials[month][BudgetCategory.RENT] for month in reversed(months) if essentials[month][BudgetCategory.RENT] > 0),
        ZERO,
    )
    outside_reserve = _rounded_median(outside_essentials.values()) if months else ZERO
    obligations = sum(floors.values(), outside_reserve)
    warnings = []
    proposed = None
    if obligations > plan.income:
        status = "infeasible"
        warnings.append("Estimated essential obligations exceed monthly income. Review those obligations before applying a budget.")
    elif len(months) < 2:
        status = "insufficient_history"
        warnings.append("At least two completed months with ledger activity are needed for a recommendation.")
    else:
        status = "ready"
        if outside_reserve:
            warnings.append("The recommendation leaves income unallocated to cover essentials outside the seven budget categories.")
        flexible = plan.income - obligations
        goals = {category: max(ZERO, current[category] - floors[category]) for category in GOALS}
        protected = _fit(goals, flexible)
        if protected != goals:
            warnings.append("Essential obligations leave less room for savings and emergency goals. Both goals are reduced proportionally.")
        flexible -= sum(protected.values(), ZERO)
        discretionary = {
            category: max(ZERO, historical[category] - floors[category])
            for category in BudgetCategory if category not in (*GOALS, BudgetCategory.RENT)
        }
        discretionary = _fit(discretionary, flexible)
        proposed = {
            category: floors[category] + protected.get(category, ZERO) + discretionary.get(category, ZERO)
            for category in BudgetCategory
        }

    month_labels = [month.isoformat()[:7] for month in months]
    total = sum(proposed.values(), ZERO) if proposed is not None else None
    return BudgetRecommendation(
        status=status, months_used=month_labels, history_count=len(months), monthly_income=plan.income,
        essential_obligations=obligations, current_total=sum(current.values(), ZERO), recommended_total=total,
        unallocated_amount=plan.income - total if total is not None else None, warnings=warnings,
        allocations=[
            BudgetRecommendationRow(
                category=category, current_amount=amount, median_spending=historical[category],
                recommended_amount=proposed[category] if proposed is not None else None,
            )
            for category, amount in current.items()
        ],
        preview_token=(
            _digest([_revision(plan), month_labels, historical, proposed, obligations, warnings])
            if proposed is not None else None
        ),
    )


def recommend_budget(session: Session, scope: DemoUserScope, today: date) -> BudgetRecommendation:
    return _recommend(session, scope, _plan(session, scope), today)


def _save_row(session: Session, scope: DemoUserScope, plan: BudgetPlan, category: BudgetCategory) -> BudgetAllocation:
    if category not in plan.rows:
        plan.rows[category] = row = BudgetAllocation(user_id=scope.user_id, category=category, allocated_amount=ZERO)
        session.add(row)
    return plan.rows[category]


def change_budget(
    session: Session, scope: DemoUserScope, month: date, today: date,
    request: ManualBudgetWrite | ApplyBudgetRecommendation,
) -> BudgetOverview:
    validate_only = isinstance(request, ManualBudgetWrite) and request.mode == "validate"
    if not validate_only:
        scope.lock_for_write(session)
    plan = _plan(session, scope)
    if isinstance(request, ApplyBudgetRecommendation):
        preview = _recommend(session, scope, plan, today)
        if preview.preview_token != request.preview_token:
            raise BudgetError("The suggested budget changed. Generate a new preview before applying it.", 409)
        for item in preview.allocations:
            row = _save_row(session, scope, plan, item.category)
            row.allocated_amount = item.recommended_amount
            row.auto_calibrated_amount = item.recommended_amount
    else:
        if request.revision and request.revision != _revision(plan):
            raise BudgetError("The budget changed. Reload it before saving new edits.", 409)
        amounts = plan.amounts
        amounts.update({item.category: item.allocated_amount.quantize(CENT) for item in request.allocations})
        cap = plan.cap
        if "weekly_food_delivery_cap" in request.model_fields_set:
            cap = request.weekly_food_delivery_cap
        if validate_only:
            return _overview(session, scope, plan, month, today, amounts, cap)
        if sum(amounts.values(), ZERO) > plan.income:
            raise BudgetError("Total allocations exceed monthly income. Reduce allocations before saving.")
        for item in request.allocations:
            row = _save_row(session, scope, plan, item.category)
            if row.allocated_amount != amounts[item.category]:
                row.allocated_amount = amounts[item.category]
                row.auto_calibrated_amount = None
        if "weekly_food_delivery_cap" in request.model_fields_set:
            _save_row(session, scope, plan, BudgetCategory.FOOD).weekly_cap_amount = cap

    session.flush()
    # Reload persisted values so decimal scale and the revision match the next GET.
    session.expire_all()
    return read_budget(session, scope, month, today)
