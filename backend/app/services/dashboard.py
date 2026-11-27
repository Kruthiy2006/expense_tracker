from calendar import monthrange
from collections import defaultdict
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy.orm import Session

from app.models import BudgetAllocation, Transaction, User
from app.models.enums import TransactionType
from app.schemas.expense_api import CENT, DashboardResponse, DateFilters, SpendingGroup, TrendBucket
from app.services.budget import allocation_balance
from app.services.demo_user import DemoUserScope
from app.services.transactions import in_period, transaction_summaries
from app.utils.dates import today_in_bengaluru


def _bucket_dates(start: date, end: date, *, weekly: bool):
    while start <= end:
        days = 6 - start.weekday() if weekly else monthrange(start.year, start.month)[1] - start.day
        last = start + timedelta(days=min(days, (end - start).days))
        yield start, last
        if last == end:
            break
        start = last + timedelta(days=1)


def _groups(totals: dict[str, Decimal]) -> list[SpendingGroup]:
    return [
        SpendingGroup(name=name, amount=amount)
        for name, amount in sorted(totals.items(), key=lambda pair: (-pair[1], pair[0]))
        if amount > 0
    ]


def _trend(start, end, totals, *, weekly):
    by_bucket = defaultdict(Decimal)
    for day, amount in totals.items():
        first = day - timedelta(days=day.weekday()) if weekly else day.replace(day=1)
        by_bucket[max(start, first)] += amount
    return [
        TrendBucket(start_date=first, end_date=last, amount=by_bucket[first])
        for first, last in _bucket_dates(start, end, weekly=weekly)
    ]


def get_dashboard(session: Session, scope: DemoUserScope, filters: DateFilters) -> DashboardResponse:
    today = today_in_bengaluru()
    start, end = filters.bounds() or (
        today.replace(day=1), today.replace(day=monthrange(today.year, today.month)[1]),
    )
    transactions = in_period(scope.select(Transaction), (start, end))
    currency = session.scalar(scope.select(User).with_only_columns(User.currency))

    by_type = defaultdict(Decimal)
    by_category = defaultdict(Decimal)
    by_merchant = defaultdict(Decimal)
    by_day = defaultdict(Decimal)
    allocation_usage = defaultdict(Decimal)
    rows = transactions.with_only_columns(
        Transaction.date, Transaction.transaction_type, Transaction.category, Transaction.merchant, Transaction.amount,
    )
    for day, kind, category, merchant, amount in session.execute(rows.execution_options(yield_per=1000)):
        by_type[kind] += amount
        if kind != TransactionType.INCOME:
            allocation_usage[category] += amount
        if kind == TransactionType.CONSUMPTION_EXPENSE:
            by_category[category] += amount
            by_merchant[merchant] += amount
            by_day[day] += amount

    month_fraction = sum((
        Decimal((last - first).days + 1) / monthrange(first.year, first.month)[1]
        for first, last in _bucket_dates(start, end, weekly=False)
    ), Decimal(0))
    allocations = []
    for row in session.scalars(scope.select(BudgetAllocation).order_by(BudgetAllocation.category)):
        allocated = (row.allocated_amount * month_fraction).quantize(CENT, rounding=ROUND_HALF_UP)
        used = allocation_usage[row.category]
        allocations.append(allocation_balance(row.category, allocated, used))

    income = by_type[TransactionType.INCOME]
    expenses = by_type[TransactionType.CONSUMPTION_EXPENSE]
    investment = by_type[TransactionType.INVESTMENT_CONTRIBUTION]
    return DashboardResponse(
        start_date=start, end_date=end, currency=currency,
        income=income, consumption_expenses=expenses, investment_contributions=investment,
        unallocated_cash=income - expenses - investment,
        savings_rate=(
            ((income - expenses) * 100 / income).quantize(CENT, rounding=ROUND_HALF_UP) if income else None
        ),
        category_spending=_groups(by_category),
        weekly_trend=_trend(start, end, by_day, weekly=True),
        monthly_trend=_trend(start, end, by_day, weekly=False),
        top_merchants=_groups(by_merchant)[:5],
        remaining_allocations=allocations,
        recent_transactions=transaction_summaries(session, transactions, limit=5),
    )
