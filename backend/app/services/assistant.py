from datetime import date, timedelta
from decimal import Decimal
from typing import Protocol

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models import Transaction
from app.models.enums import BudgetCategory, TransactionType
from app.schemas.assistant import (
    AssistantChatRequest, AssistantChatResponse, AssistantLink, AssistantMetric, AssistantPeriod,
)
from app.schemas.expense_api import DateFilters
from app.services import budget as budget_service
from app.services import cadence as cadence_service
from app.services import dashboard as dashboard_service
from app.services import lifestyle as lifestyle_service
from app.services import smart_cart as smart_cart_service
from app.services.assistant_nlu import ParsedPeriod, ParsedQuery, parse_question
from app.services.demo_user import DemoUserScope
from app.services.transactions import in_period
from app.utils.dates import today_in_bengaluru

ZERO = Decimal("0.00")

DISCLAIMER = (
    "Rule-based financial assistant using synthetic demo data. "
    "Read-only calculations — cannot modify budgets, place orders, or provide personalised investment advice."
)

SUGGESTED_QUESTIONS = [
    "Where am I overspending?",
    "How much did I spend on food this month?",
    "What groceries are due this week?",
    "Which grocery platform has the cheapest suggested cart?",
    "How much is left in my Food & Groceries budget?",
    "Can I afford a hypothetical INR 12000 trip?",
]


class AssistantProvider(Protocol):
    """Extensible assistant interface so an optional LLM provider can be added later."""

    engine_name: str

    def respond(
        self, session: Session, scope: DemoUserScope, request: AssistantChatRequest, *, today: date,
    ) -> AssistantChatResponse: ...


def _fmt_money(currency: str, amount: Decimal) -> str:
    sign = "-" if amount < 0 else ""
    return f"{sign}{currency} {abs(amount):,.2f}"


def _fmt_date(value: date) -> str:
    return value.strftime("%d %b %Y").lstrip("0")


def _period_query(period: ParsedPeriod) -> dict[str, str]:
    if period.kind in {"default", "this_month", "last_month", "explicit_month"}:
        return {"month": period.start_date.isoformat()[:7]}
    return {"start_date": period.start_date.isoformat(), "end_date": period.end_date.isoformat()}


def _money_metric(
    key: str, label: str, currency: str, amount: Decimal, *, tone: str = "neutral",
) -> AssistantMetric:
    return AssistantMetric(
        key=key, label=label, value=_fmt_money(currency, amount), amount=amount, kind="currency", tone=tone,
    )


def _known_categories(session: Session, scope: DemoUserScope) -> tuple[str, ...]:
    rows = session.scalars(scope.select(Transaction).with_only_columns(Transaction.category).distinct()).all()
    return tuple(sorted(set(rows)))


def _date_filters(period: ParsedPeriod) -> DateFilters:
    if period.kind in {"default", "this_month", "last_month", "explicit_month"}:
        return DateFilters(month=period.start_date.isoformat()[:7])
    return DateFilters(start_date=period.start_date, end_date=period.end_date)


def _count_category_transactions(
    session: Session, scope: DemoUserScope, period: ParsedPeriod, category: str,
) -> tuple[int, Decimal, Decimal]:
    """Return (count, consumption_total, investment_total) via parameterized ORM queries."""
    query = in_period(scope.select(Transaction), (period.start_date, period.end_date)).where(
        func.lower(Transaction.category) == category.casefold(),
        Transaction.transaction_type != TransactionType.INCOME,
    ).with_only_columns(Transaction.transaction_type, Transaction.amount)
    count = 0
    consumption = ZERO
    investments = ZERO
    for kind, amount in session.execute(query):
        count += 1
        if kind == TransactionType.CONSUMPTION_EXPENSE:
            consumption += amount
        elif kind == TransactionType.INVESTMENT_CONTRIBUTION:
            investments += amount
    return count, consumption, investments


class RuleBasedAssistantProvider:
    engine_name = "rule_based"

    def respond(
        self, session: Session, scope: DemoUserScope, request: AssistantChatRequest, *, today: date,
    ) -> AssistantChatResponse:
        categories = _known_categories(session, scope)
        parsed = parse_question(request.message, today, categories)

        handlers = {
            "spending_summary": self._spending_summary,
            "category_spending": self._category_spending,
            "income_and_cash": self._income_and_cash,
            "overspending_analysis": self._overspending_analysis,
            "remaining_budget": self._remaining_budget,
            "food_delivery_spending": self._food_delivery_spending,
            "upcoming_groceries": self._upcoming_groceries,
            "smart_cart_comparison": self._smart_cart_comparison,
            "affordability_check": self._affordability_check,
            "unsupported": self._unsupported,
        }
        return handlers[parsed.intent](session, scope, parsed, today)

    def _spending_summary(
        self, session: Session, scope: DemoUserScope, parsed: ParsedQuery, today: date,
    ) -> AssistantChatResponse:
        report = dashboard_service.get_dashboard(session, scope, _date_filters(parsed.period))
        cur = report.currency
        period = AssistantPeriod(label=parsed.period.label, start_date=report.start_date, end_date=report.end_date)

        if report.consumption_expenses == 0 and report.income == 0 and report.investment_contributions == 0:
            answer = f"No transactions are recorded for {parsed.period.label}."
        else:
            top = report.category_spending[0] if report.category_spending else None
            top_text = f" Your highest consumption category was {top.name} ({_fmt_money(cur, top.amount)})." if top else ""
            savings_text = (
                f" Savings rate is {report.savings_rate:.2f}%."
                if report.savings_rate is not None
                else " Savings rate is unavailable with zero recorded income."
            )
            answer = (
                f"For {parsed.period.label}, recorded consumption spending was {_fmt_money(cur, report.consumption_expenses)} "
                f"with {_fmt_money(cur, report.income)} in recorded income, {_fmt_money(cur, report.investment_contributions)} "
                f"in investments, and {_fmt_money(cur, report.unallocated_cash)} in unallocated cash.{savings_text}{top_text}"
            )

        metrics = [
            _money_metric("consumption_expenses", "Consumption", cur, report.consumption_expenses),
            _money_metric("income", "Recorded income", cur, report.income, tone="positive" if report.income > 0 else "neutral"),
            _money_metric("investment_contributions", "Investments", cur, report.investment_contributions),
            _money_metric(
                "unallocated_cash", "Unallocated cash", cur, report.unallocated_cash,
                tone="negative" if report.unallocated_cash < 0 else "positive",
            ),
        ]
        figures = {
            "currency": cur,
            "income": str(report.income),
            "consumption_expenses": str(report.consumption_expenses),
            "investment_contributions": str(report.investment_contributions),
            "unallocated_cash": str(report.unallocated_cash),
            "savings_rate": str(report.savings_rate) if report.savings_rate is not None else None,
            "top_category": report.category_spending[0].name if report.category_spending else None,
            "top_category_amount": str(report.category_spending[0].amount) if report.category_spending else None,
        }
        return AssistantChatResponse(
            intent="spending_summary",
            answer=answer,
            metrics=metrics,
            figures=figures,
            period=period,
            links=[
                AssistantLink(label="Open Overview", path="/", query=_period_query(parsed.period)),
                AssistantLink(label="View Transactions", path="/transactions", query=_period_query(parsed.period)),
            ],
            disclaimer=DISCLAIMER,
        )

    def _category_spending(
        self, session: Session, scope: DemoUserScope, parsed: ParsedQuery, today: date,
    ) -> AssistantChatResponse:
        filters = _date_filters(parsed.period)
        report = dashboard_service.get_dashboard(session, scope, filters)
        cur = report.currency
        period = AssistantPeriod(label=parsed.period.label, start_date=report.start_date, end_date=report.end_date)

        if parsed.category is None:
            if not report.category_spending:
                answer = f"No consumption expenses are recorded across categories for {parsed.period.label}."
                return AssistantChatResponse(
                    intent="category_spending", answer=answer, period=period,
                    figures={"currency": cur, "total_consumption": "0.00", "categories": {}},
                    links=[AssistantLink(label="Open Overview", path="/", query=_period_query(parsed.period))],
                    disclaimer=DISCLAIMER,
                )
            top_items = report.category_spending[:4]
            summary = ", ".join(f"{item.name}: {_fmt_money(cur, item.amount)}" for item in top_items)
            answer = (
                f"Total consumption spending for {parsed.period.label} was {_fmt_money(cur, report.consumption_expenses)}. "
                f"Top categories: {summary}."
            )
            metrics = [
                _money_metric(f"category_{index}", item.name, cur, item.amount)
                for index, item in enumerate(top_items)
            ]
            figures = {
                "currency": cur,
                "total_consumption": str(report.consumption_expenses),
                "categories": {item.name: str(item.amount) for item in report.category_spending},
            }
            return AssistantChatResponse(
                intent="category_spending", answer=answer, metrics=metrics, figures=figures, period=period,
                links=[
                    AssistantLink(label="Open Overview", path="/", query=_period_query(parsed.period)),
                    AssistantLink(label="View Transactions", path="/transactions", query=_period_query(parsed.period)),
                ],
                disclaimer=DISCLAIMER,
            )

        category = parsed.category
        count, consumption, investments = _count_category_transactions(session, scope, parsed.period, category)
        total_used = consumption + investments
        allocation = next((row for row in report.remaining_allocations if row.category.casefold() == category.casefold()), None)
        share = (
            (consumption * 100 / report.consumption_expenses).quantize(Decimal("0.01"))
            if report.consumption_expenses > 0 and consumption > 0
            else None
        )

        metrics = [
            _money_metric("category_total", category, cur, total_used),
            AssistantMetric(key="transaction_count", label="Transactions", value=str(count), kind="count"),
        ]
        figures: dict = {
            "currency": cur,
            "category": category,
            "total_amount": str(total_used),
            "consumption_amount": str(consumption),
            "investment_amount": str(investments),
            "transaction_count": count,
            "consumption_share_percent": str(share) if share is not None else None,
        }

        if count == 0:
            answer = f"You have no recorded spending in {category} for {parsed.period.label}."
        else:
            kind_label = "investment contributions" if investments > 0 and consumption == 0 else "spending"
            parts = [
                f"You recorded {_fmt_money(cur, total_used)} in {category} {kind_label} across {count} transaction(s) for {parsed.period.label}."
            ]
            if share is not None:
                parts.append(f"That accounts for {share:.2f}% of your {_fmt_money(cur, report.consumption_expenses)} consumption spending.")
            if category == BudgetCategory.FOOD.value:
                life = lifestyle_service.get_lifestyle(session, scope, filters)
                fd = life.delivery.food_delivery
                gd = life.delivery.grocery_delivery
                parts.append(
                    f"Within this period, Swiggy & Zomato food delivery totalled {_fmt_money(cur, fd.spending)} ({fd.count} orders) "
                    f"and grocery delivery totalled {_fmt_money(cur, gd.spending)} ({gd.count} orders)."
                )
                metrics.append(_money_metric("food_delivery_spending", "Food delivery", cur, fd.spending))
                metrics.append(_money_metric("grocery_delivery_spending", "Grocery delivery", cur, gd.spending))
                figures["food_delivery_spending"] = str(fd.spending)
                figures["food_delivery_orders"] = fd.count
                figures["grocery_delivery_spending"] = str(gd.spending)
                figures["grocery_delivery_orders"] = gd.count
            if allocation is not None:
                parts.append(
                    f"Against the period allocation of {_fmt_money(cur, allocation.allocated_amount)}, "
                    f"{_fmt_money(cur, allocation.remaining_amount)} remains."
                )
                metrics.append(_money_metric(
                    "remaining_allocation", "Remaining budget", cur, allocation.remaining_amount,
                    tone="negative" if allocation.remaining_amount < 0 else "positive",
                ))
                figures["allocated_amount"] = str(allocation.allocated_amount)
                figures["remaining_amount"] = str(allocation.remaining_amount)
            answer = " ".join(parts)

        tx_query = {**_period_query(parsed.period), "category": category}
        return AssistantChatResponse(
            intent="category_spending", answer=answer, metrics=metrics, figures=figures, period=period,
            links=[
                AssistantLink(label=f"View {category} transactions", path="/transactions", query=tx_query),
                AssistantLink(label="Open Budget Planner", path="/budget", query={"month": report.start_date.isoformat()[:7]}),
            ],
            disclaimer=DISCLAIMER,
        )

    def _income_and_cash(
        self, session: Session, scope: DemoUserScope, parsed: ParsedQuery, today: date,
    ) -> AssistantChatResponse:
        report = dashboard_service.get_dashboard(session, scope, _date_filters(parsed.period))
        plan = budget_service.read_budget(session, scope, report.start_date.replace(day=1), today)
        cur = report.currency
        period = AssistantPeriod(label=parsed.period.label, start_date=report.start_date, end_date=report.end_date)

        if report.income == 0:
            savings_clause = "Savings rate is unavailable because recorded income is zero."
        else:
            savings_clause = f"Your savings rate (including investments and unallocated cash) is {report.savings_rate:.2f}%."

        answer = (
            f"For {parsed.period.label}, recorded income is {_fmt_money(cur, report.income)} "
            f"(your configured monthly income baseline is {_fmt_money(cur, plan.monthly_income)}). "
            f"After {_fmt_money(cur, report.consumption_expenses)} in consumption expenses and "
            f"{_fmt_money(cur, report.investment_contributions)} in investment contributions, "
            f"recorded unallocated cash is {_fmt_money(cur, report.unallocated_cash)}. {savings_clause}"
        )
        metrics = [
            _money_metric("recorded_income", "Recorded income", cur, report.income, tone="positive" if report.income > 0 else "neutral"),
            _money_metric("baseline_income", "Profile monthly income", cur, plan.monthly_income),
            _money_metric(
                "unallocated_cash", "Unallocated cash", cur, report.unallocated_cash,
                tone="negative" if report.unallocated_cash < 0 else "positive",
            ),
            AssistantMetric(
                key="savings_rate", label="Savings rate",
                value=f"{report.savings_rate:.2f}%" if report.savings_rate is not None else "Unavailable",
                amount=report.savings_rate, kind="percent" if report.savings_rate is not None else "text",
            ),
        ]
        figures = {
            "currency": cur,
            "recorded_income": str(report.income),
            "configured_monthly_income": str(plan.monthly_income),
            "consumption_expenses": str(report.consumption_expenses),
            "investment_contributions": str(report.investment_contributions),
            "unallocated_cash": str(report.unallocated_cash),
            "savings_rate": str(report.savings_rate) if report.savings_rate is not None else None,
            "planned_unallocated_budget": str(plan.unallocated_amount),
        }
        return AssistantChatResponse(
            intent="income_and_cash", answer=answer, metrics=metrics, figures=figures, period=period,
            links=[
                AssistantLink(label="Open Overview", path="/", query=_period_query(parsed.period)),
                AssistantLink(label="Open Budget Planner", path="/budget", query={"month": report.start_date.isoformat()[:7]}),
            ],
            disclaimer=DISCLAIMER,
        )

    def _overspending_analysis(
        self, session: Session, scope: DemoUserScope, parsed: ParsedQuery, today: date,
    ) -> AssistantChatResponse:
        month_start = parsed.period.start_date.replace(day=1)
        plan = budget_service.read_budget(session, scope, month_start, today)
        cur = plan.currency
        month_label = month_start.strftime("%B %Y")
        month_end = parsed.period.end_date if parsed.period.kind in {"default", "this_month", "last_month", "explicit_month"} else (
            (month_start.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
        )
        period = AssistantPeriod(label=month_label, start_date=month_start, end_date=month_end)

        overspent = sorted(
            (row for row in plan.categories if row.is_overspent),
            key=lambda row: row.used_amount - row.allocated_amount,
            reverse=True,
        )
        nearing = [
            row for row in plan.categories
            if not row.is_overspent and row.utilisation_percent is not None and row.utilisation_percent >= 80
        ]
        week = plan.weekly_food_delivery

        metrics: list[AssistantMetric] = []
        if overspent:
            details = "; ".join(
                f"{row.category} by {_fmt_money(cur, row.used_amount - row.allocated_amount)} "
                f"({_fmt_money(cur, row.used_amount)} used vs {_fmt_money(cur, row.allocated_amount)} allocated)"
                for row in overspent
            )
            answer = f"In {month_label}, you are over budget in {len(overspent)} category(ies): {details}."
            for index, row in enumerate(overspent[:4]):
                over_by = row.used_amount - row.allocated_amount
                metrics.append(_money_metric(f"overspent_{index}", f"{row.category} over by", cur, over_by, tone="negative"))
        else:
            answer = f"In {month_label}, none of your seven budget categories are over their monthly allocation."
            if nearing:
                near_text = ", ".join(f"{row.category} ({row.utilisation_percent:.1f}%)" for row in nearing[:3])
                answer += f" Categories at 80% or higher utilisation: {near_text}."
                for index, row in enumerate(nearing[:3]):
                    metrics.append(_money_metric(f"nearing_{index}", f"{row.category} remaining", cur, row.remaining_amount, tone="warning"))
            else:
                metrics.append(AssistantMetric(key="overspent_count", label="Over-budget categories", value="0", kind="count", tone="positive"))

        if week.is_exceeded and week.cap_amount is not None:
            over_week = week.spent_amount - week.cap_amount
            answer += (
                f" Your weekly food delivery cap ({_fmt_money(cur, week.cap_amount)}) is also exceeded by "
                f"{_fmt_money(cur, over_week)} this week."
            )
            metrics.append(_money_metric("weekly_cap_over", "Weekly food cap over by", cur, over_week, tone="negative"))

        figures = {
            "currency": cur,
            "month": plan.month,
            "overspent_count": len(overspent),
            "overspent_categories": [
                {
                    "category": row.category,
                    "allocated_amount": str(row.allocated_amount),
                    "used_amount": str(row.used_amount),
                    "over_by": str(row.used_amount - row.allocated_amount),
                    "utilisation_percent": str(row.utilisation_percent) if row.utilisation_percent is not None else None,
                }
                for row in overspent
            ],
            "nearing_categories": [row.category for row in nearing],
            "weekly_cap_exceeded": week.is_exceeded,
        }
        return AssistantChatResponse(
            intent="overspending_analysis", answer=answer, metrics=metrics, figures=figures, period=period,
            links=[
                AssistantLink(label="Open Budget Planner", path="/budget", query={"month": plan.month}),
                AssistantLink(label="Open AI Insights", path="/insights"),
            ],
            disclaimer=DISCLAIMER,
        )

    def _remaining_budget(
        self, session: Session, scope: DemoUserScope, parsed: ParsedQuery, today: date,
    ) -> AssistantChatResponse:
        month_start = parsed.period.start_date.replace(day=1)
        plan = budget_service.read_budget(session, scope, month_start, today)
        cur = plan.currency
        month_end = (month_start.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
        month_label = month_start.strftime("%B %Y")
        period = AssistantPeriod(label=month_label, start_date=month_start, end_date=month_end)

        if parsed.category is not None:
            match = next((row for row in plan.categories if row.category.casefold() == parsed.category.casefold()), None)
            if match is None:
                answer = (
                    f"{parsed.category} does not have a dedicated allocation in the seven-category Budget Planner for {month_label}."
                )
                return AssistantChatResponse(
                    intent="remaining_budget", answer=answer, period=period,
                    figures={"currency": cur, "category": parsed.category, "has_allocation": False},
                    links=[AssistantLink(label="Open Budget Planner", path="/budget", query={"month": plan.month})],
                    disclaimer=DISCLAIMER,
                )

            if match.is_overspent:
                over_by = match.used_amount - match.allocated_amount
                status_line = f"You are over budget by {_fmt_money(cur, over_by)} (remaining balance: {_fmt_money(cur, match.remaining_amount)})."
            else:
                status_line = f"You have {_fmt_money(cur, match.remaining_amount)} remaining."
            util_line = (
                f" Utilisation is {match.utilisation_percent:.2f}%."
                if match.utilisation_percent is not None
                else " Utilisation percentage is unavailable with zero allocation."
            )
            answer = (
                f"For {match.category} in {month_label}, you have used {_fmt_money(cur, match.used_amount)} "
                f"out of {_fmt_money(cur, match.allocated_amount)} allocated. {status_line}{util_line}"
            )
            metrics = [
                _money_metric("allocated_amount", "Allocated", cur, match.allocated_amount),
                _money_metric("used_amount", "Used", cur, match.used_amount),
                _money_metric(
                    "remaining_amount", "Remaining", cur, match.remaining_amount,
                    tone="negative" if match.is_overspent else "positive",
                ),
                AssistantMetric(
                    key="utilisation_percent", label="Utilisation",
                    value=f"{match.utilisation_percent:.2f}%" if match.utilisation_percent is not None else "Unavailable",
                    amount=match.utilisation_percent,
                    kind="percent" if match.utilisation_percent is not None else "text",
                    tone="negative" if match.is_overspent else "warning" if (match.utilisation_percent or 0) >= 80 else "neutral",
                ),
            ]
            figures = {
                "currency": cur,
                "month": plan.month,
                "category": match.category,
                "allocated_amount": str(match.allocated_amount),
                "used_amount": str(match.used_amount),
                "remaining_amount": str(match.remaining_amount),
                "utilisation_percent": str(match.utilisation_percent) if match.utilisation_percent is not None else None,
                "is_overspent": match.is_overspent,
            }
            if match.category == BudgetCategory.FOOD.value and plan.weekly_food_delivery.cap_amount is not None:
                wk = plan.weekly_food_delivery
                answer += (
                    f" Your separate weekly food delivery cap is {_fmt_money(cur, wk.cap_amount)}, "
                    f"with {_fmt_money(cur, wk.spent_amount)} spent this week."
                )
                figures["weekly_food_cap"] = str(wk.cap_amount)
                figures["weekly_food_spent"] = str(wk.spent_amount)
            return AssistantChatResponse(
                intent="remaining_budget", answer=answer, metrics=metrics, figures=figures, period=period,
                links=[
                    AssistantLink(label="Open Budget Planner", path="/budget", query={"month": plan.month}),
                    AssistantLink(label=f"View {match.category} transactions", path="/transactions", query={"month": plan.month, "category": match.category}),
                ],
                disclaimer=DISCLAIMER,
            )

        total_used = sum((row.used_amount for row in plan.categories), ZERO)
        total_remaining = plan.total_allocated - total_used
        overspent_names = [row.category for row in plan.categories if row.is_overspent]
        extra = f" Over-budget categories: {', '.join(overspent_names)}." if overspent_names else " All categories are within their allocations."
        answer = (
            f"Across all seven budget categories in {month_label}, you have used {_fmt_money(cur, total_used)} "
            f"out of {_fmt_money(cur, plan.total_allocated)} allocated, leaving {_fmt_money(cur, total_remaining)} "
            f"across allocations and {_fmt_money(cur, plan.unallocated_amount)} in unallocated planned income.{extra}"
        )
        metrics = [
            _money_metric("total_allocated", "Total allocated", cur, plan.total_allocated),
            _money_metric("total_used", "Used across categories", cur, total_used),
            _money_metric(
                "total_remaining", "Net remaining", cur, total_remaining,
                tone="negative" if total_remaining < 0 else "positive",
            ),
            _money_metric("unallocated_income", "Unallocated plan", cur, plan.unallocated_amount),
        ]
        figures = {
            "currency": cur,
            "month": plan.month,
            "total_allocated": str(plan.total_allocated),
            "total_used": str(total_used),
            "total_remaining": str(total_remaining),
            "unallocated_plan_amount": str(plan.unallocated_amount),
            "overspent_categories": overspent_names,
        }
        return AssistantChatResponse(
            intent="remaining_budget", answer=answer, metrics=metrics, figures=figures, period=period,
            links=[AssistantLink(label="Open Budget Planner", path="/budget", query={"month": plan.month})],
            disclaimer=DISCLAIMER,
        )

    def _food_delivery_spending(
        self, session: Session, scope: DemoUserScope, parsed: ParsedQuery, today: date,
    ) -> AssistantChatResponse:
        life = lifestyle_service.get_lifestyle(session, scope, _date_filters(parsed.period))
        plan = budget_service.read_budget(session, scope, today.replace(day=1), today)
        cur = life.currency
        period = AssistantPeriod(label=parsed.period.label, start_date=life.start_date, end_date=life.end_date)

        fd = life.delivery.food_delivery
        platforms = {row.label: row for row in life.delivery.food_platforms}
        if parsed.platform in platforms:
            chosen = platforms[parsed.platform]
            avg = f" (average {_fmt_money(cur, chosen.average_order_value)} per order)" if chosen.average_order_value is not None else ""
            answer = (
                f"You spent {_fmt_money(cur, chosen.spending)} across {chosen.count} {chosen.label} order(s) "
                f"for {parsed.period.label}{avg}."
            )
            metrics = [
                _money_metric("platform_spending", f"{chosen.label} spending", cur, chosen.spending),
                AssistantMetric(key="platform_orders", label="Orders", value=str(chosen.count), kind="count"),
            ]
            if chosen.average_order_value is not None:
                metrics.append(_money_metric("average_order_value", "Avg order value", cur, chosen.average_order_value))
            figures = {
                "currency": cur,
                "platform": chosen.label,
                "spending": str(chosen.spending),
                "order_count": chosen.count,
                "average_order_value": str(chosen.average_order_value) if chosen.average_order_value is not None else None,
            }
        else:
            if fd.count == 0:
                answer = f"You have no recorded Swiggy or Zomato food delivery orders for {parsed.period.label}."
            else:
                breakdown = ", ".join(
                    f"{row.label}: {_fmt_money(cur, row.spending)} ({row.count})"
                    for row in life.delivery.food_platforms
                )
                avg = f" with an average order value of {_fmt_money(cur, fd.average_order_value)}" if fd.average_order_value is not None else ""
                answer = (
                    f"For {parsed.period.label}, food delivery spending totalled {_fmt_money(cur, fd.spending)} "
                    f"across {fd.count} order(s){avg}. Breakdown: {breakdown}."
                )
            wk = plan.weekly_food_delivery
            if wk.cap_amount is not None:
                answer += (
                    f" Current week ({_fmt_date(wk.start_date)} – {_fmt_date(wk.end_date)}) spend is "
                    f"{_fmt_money(cur, wk.spent_amount)} against your {_fmt_money(cur, wk.cap_amount)} weekly cap."
                )
            metrics = [
                _money_metric("food_delivery_spending", "Food delivery", cur, fd.spending),
                AssistantMetric(key="order_count", label="Orders", value=str(fd.count), kind="count"),
            ]
            if fd.average_order_value is not None:
                metrics.append(_money_metric("average_order_value", "Avg order value", cur, fd.average_order_value))
            if wk.cap_amount is not None:
                metrics.append(_money_metric(
                    "weekly_cap_remaining", "Weekly cap remaining", cur, wk.remaining_amount,
                    tone="negative" if wk.is_exceeded else "positive",
                ))
            figures = {
                "currency": cur,
                "food_delivery_spending": str(fd.spending),
                "order_count": fd.count,
                "average_order_value": str(fd.average_order_value) if fd.average_order_value is not None else None,
                "platforms": {row.label: {"spending": str(row.spending), "count": row.count} for row in life.delivery.food_platforms},
                "weekly_cap_amount": str(wk.cap_amount) if wk.cap_amount is not None else None,
                "weekly_spent_amount": str(wk.spent_amount),
            }

        return AssistantChatResponse(
            intent="food_delivery_spending", answer=answer, metrics=metrics, figures=figures, period=period,
            links=[
                AssistantLink(label="Open Lifestyle Intelligence", path="/lifestyle", query=_period_query(parsed.period)),
                AssistantLink(label="Open Budget Planner", path="/budget", query={"month": today.isoformat()[:7]}),
            ],
            disclaimer=DISCLAIMER,
        )

    def _upcoming_groceries(
        self, session: Session, scope: DemoUserScope, parsed: ParsedQuery, today: date,
    ) -> AssistantChatResponse:
        predictions = cadence_service.current_predictions(session, scope, as_of=today)
        if parsed.period.kind == "today":
            cutoff = today
            window_label = f"Through today ({_fmt_date(today)})"
        elif parsed.period.kind in {"explicit_month", "this_month"}:
            cutoff = parsed.period.end_date
            window_label = f"Through {_fmt_date(cutoff)}"
        elif parsed.period.kind == "next_days":
            cutoff = parsed.period.end_date
            window_label = parsed.period.label
        else:
            cutoff = today + timedelta(days=7)
            window_label = f"Overdue and due within 7 days ({_fmt_date(today)} – {_fmt_date(cutoff)})"

        period = AssistantPeriod(label=window_label, start_date=today, end_date=cutoff)

        if not predictions:
            answer = (
                "No recurring grocery predictions are available yet. "
                "At least three distinct purchase dates per catalogue-linked SKU are required to estimate repurchase dates."
            )
            return AssistantChatResponse(
                intent="upcoming_groceries", answer=answer, period=period,
                metrics=[AssistantMetric(key="due_count", label="Due items", value="0", kind="count")],
                figures={"due_count": 0, "total_tracked_skus": 0, "items": []},
                links=[AssistantLink(label="Open Lifestyle Intelligence", path="/lifestyle")],
                disclaimer=DISCLAIMER,
            )

        due = [row for row in predictions if row.next_predicted_due_date <= cutoff]
        overdue = [row for row in due if row.status == "overdue"]
        due_today = [row for row in due if row.status == "due"]
        upcoming = [row for row in due if row.status == "upcoming"]

        if not due:
            next_item = predictions[0]
            answer = (
                f"No recurring grocery SKUs are estimated to be due through {_fmt_date(cutoff)}. "
                f"The next estimated item is {next_item.item_name} on {_fmt_date(next_item.next_predicted_due_date)}."
            )
        else:
            listing = "; ".join(
                f"{row.item_name} ({row.status}, est. {_fmt_date(row.next_predicted_due_date)})"
                for row in due[:6]
            )
            more = f" (+{len(due) - 6} more)" if len(due) > 6 else ""
            answer = (
                f"{len(due)} recurring grocery item(s) are estimated to be due or overdue through {_fmt_date(cutoff)}: "
                f"{listing}{more}."
            )

        metrics = [
            AssistantMetric(key="due_count", label="Due or overdue", value=str(len(due)), kind="count", tone="warning" if due else "positive"),
            AssistantMetric(key="overdue_count", label="Overdue", value=str(len(overdue)), kind="count", tone="negative" if overdue else "neutral"),
            AssistantMetric(key="due_today_count", label="Due today", value=str(len(due_today)), kind="count"),
            AssistantMetric(key="upcoming_count", label="Upcoming", value=str(len(upcoming)), kind="count"),
        ]
        figures = {
            "as_of": today.isoformat(),
            "cutoff_date": cutoff.isoformat(),
            "due_count": len(due),
            "overdue_count": len(overdue),
            "due_today_count": len(due_today),
            "upcoming_count": len(upcoming),
            "items": [
                {
                    "sku_code": row.sku_code,
                    "item_name": row.item_name,
                    "status": row.status,
                    "next_predicted_due_date": row.next_predicted_due_date.isoformat(),
                    "confidence_score": str(row.confidence_score),
                }
                for row in due
            ],
        }
        return AssistantChatResponse(
            intent="upcoming_groceries", answer=answer, metrics=metrics, figures=figures, period=period,
            links=[
                AssistantLink(label="Open Smart Shopping", path="/shopping"),
                AssistantLink(label="Open Lifestyle Intelligence", path="/lifestyle"),
            ],
            assumptions=["Repurchase dates are estimated from recorded receipt purchase intervals; physical home stock is not tracked."],
            disclaimer=DISCLAIMER,
        )

    def _smart_cart_comparison(
        self, session: Session, scope: DemoUserScope, parsed: ParsedQuery, today: date,
    ) -> AssistantChatResponse:
        shopping = smart_cart_service.get_cart(session, scope, create=False, today=today)
        cur = shopping.currency
        cart = shopping.cart
        period = AssistantPeriod(label=f"Simulated catalogue ({_fmt_date(shopping.as_of)})", start_date=shopping.as_of, end_date=shopping.as_of)
        included = [item for item in cart.items if item.is_included]

        if not included:
            answer = (
                "There are currently no due or included grocery items in your suggested cart to compare across platforms."
            )
            return AssistantChatResponse(
                intent="smart_cart_comparison", answer=answer, period=period,
                metrics=[AssistantMetric(key="included_items", label="Cart items", value="0", kind="count")],
                figures={"currency": cur, "included_items": 0, "cheapest_platform": None, "platforms": {}},
                links=[AssistantLink(label="Open Smart Shopping", path="/shopping")],
                disclaimer=DISCLAIMER,
            )

        complete = sorted(
            (quote for quote in cart.platforms if quote.total is not None),
            key=lambda quote: (quote.total, quote.platform),
        )
        incomplete = [quote for quote in cart.platforms if quote.total is None]

        if not complete:
            answer = (
                f"None of Blinkit, Zepto, or Swiggy Instamart currently has all {len(included)} included item(s) in stock "
                "for a complete single-platform cart."
            )
            return AssistantChatResponse(
                intent="smart_cart_comparison", answer=answer, period=period,
                metrics=[AssistantMetric(key="included_items", label="Included items", value=str(len(included)), kind="count")],
                figures={"currency": cur, "included_items": len(included), "cheapest_platform": None, "platforms": {}},
                links=[AssistantLink(label="Open Smart Shopping", path="/shopping")],
                disclaimer=DISCLAIMER,
            )

        cheapest = complete[0]
        highest = complete[-1]
        savings = highest.total - cheapest.total
        cart_label = "saved draft cart" if cart.id is not None else "suggested cart"
        quotes_text = ", ".join(
            f"{quote.platform}: {_fmt_money(cur, quote.total)} (delivery {_fmt_money(cur, quote.delivery_fee)})"
            for quote in complete
        )
        missing_note = (
            f" Unavailable for a full basket: {', '.join(quote.platform for quote in incomplete)}."
            if incomplete
            else ""
        )
        savings_note = (
            f" Choosing {cheapest.platform} saves {_fmt_money(cur, savings)} compared with the highest complete quote ({highest.platform})."
            if savings > 0
            else " All complete platform quotes have the same total."
        )
        answer = (
            f"{cheapest.platform} has the cheapest complete {cart_label} for {len(included)} item(s) at "
            f"{_fmt_money(cur, cheapest.total)} (merchandise {_fmt_money(cur, cheapest.merchandise_total)} + "
            f"{_fmt_money(cur, cheapest.delivery_fee)} delivery). Complete quotes: {quotes_text}.{savings_note}{missing_note}"
        )
        metrics = [
            AssistantMetric(key="cheapest_platform", label="Cheapest platform", value=cheapest.platform, kind="text", tone="positive"),
            _money_metric("cheapest_total", "Cheapest total", cur, cheapest.total, tone="positive"),
            _money_metric("potential_savings", "Est. savings vs highest", cur, savings, tone="positive" if savings > 0 else "neutral"),
            AssistantMetric(key="included_items", label="Items compared", value=str(len(included)), kind="count"),
        ]
        figures = {
            "currency": cur,
            "cart_id": cart.id,
            "included_items": len(included),
            "cheapest_platform": cheapest.platform,
            "cheapest_total": str(cheapest.total),
            "cheapest_merchandise_total": str(cheapest.merchandise_total),
            "cheapest_delivery_fee": str(cheapest.delivery_fee),
            "baseline_highest_total": str(highest.total),
            "potential_savings": str(savings),
            "platforms": {
                quote.platform: {
                    "total": str(quote.total) if quote.total is not None else None,
                    "merchandise_total": str(quote.merchandise_total),
                    "delivery_fee": str(quote.delivery_fee),
                    "unavailable_skus": quote.unavailable_skus,
                }
                for quote in cart.platforms
            },
        }
        return AssistantChatResponse(
            intent="smart_cart_comparison", answer=answer, metrics=metrics, figures=figures, period=period,
            links=[AssistantLink(label="Review in Smart Shopping", path="/shopping")],
            assumptions=["Quotes use synthetic in-stock catalogue prices and include one platform delivery fee per complete basket."],
            disclaimer=DISCLAIMER,
        )

    def _affordability_check(
        self, session: Session, scope: DemoUserScope, parsed: ParsedQuery, today: date,
    ) -> AssistantChatResponse:
        month_start = parsed.period.start_date.replace(day=1)
        report = dashboard_service.get_dashboard(session, scope, DateFilters(month=month_start.isoformat()[:7]))
        plan = budget_service.read_budget(session, scope, month_start, today)
        cur = report.currency
        period = AssistantPeriod(label=month_start.strftime("%B %Y"), start_date=report.start_date, end_date=report.end_date)

        if parsed.amount_error:
            return AssistantChatResponse(
                intent="affordability_check",
                answer=f"{parsed.amount_error} Try asking, for example: \"Can I afford a hypothetical INR 12000 trip?\"",
                period=period,
                suggested_questions=["Can I afford a hypothetical INR 12000 trip?"],
                disclaimer=DISCLAIMER,
            )

        if parsed.amount is None:
            return AssistantChatResponse(
                intent="affordability_check",
                answer="Include a rupee amount so I can calculate the hypothetical cash-flow impact, such as \"Can I afford a hypothetical INR 12000 trip?\"",
                period=period,
                suggested_questions=["Can I afford a hypothetical INR 12000 trip?"],
                disclaimer=DISCLAIMER,
            )

        amount = parsed.amount
        categories = {row.category: row for row in plan.categories}
        commitment_categories = (BudgetCategory.RENT, BudgetCategory.BILLS, BudgetCategory.SAVINGS)
        remaining_commitments = sum(
            (max(ZERO, categories[cat].remaining_amount) for cat in commitment_categories if cat in categories),
            ZERO,
        )
        emergency_remaining = max(ZERO, categories[BudgetCategory.EMERGENCY].remaining_amount) if BudgetCategory.EMERGENCY in categories else ZERO

        available_cash = report.unallocated_cash
        after_expense = available_cash - amount
        after_commitments = available_cash - remaining_commitments
        after_both = after_commitments - amount

        assumptions = [
            f"Uses recorded transactions for {period.label} only; external bank balances, credit lines, and unrecorded bills are outside the ledger.",
            "Remaining commitments equal the positive remaining monthly allocations for Rent / PG, Bills & Essentials, and Savings & Investments.",
            "This is a deterministic cash-flow scenario estimate, not a guarantee or personalised financial/investment recommendation.",
        ]

        if report.income == 0 and report.consumption_expenses == 0 and report.investment_contributions == 0:
            verdict = "insufficient_data"
            answer = (
                f"No income or expenses are recorded for {period.label}, so affordability for a hypothetical {_fmt_money(cur, amount)} "
                f"expense cannot be assessed from recorded cash flow yet. Against your configured monthly income of "
                f"{_fmt_money(cur, plan.monthly_income)}, planned unallocated budget headroom is {_fmt_money(cur, plan.unallocated_amount)}."
            )
            tone = "warning"
        elif after_both >= 0:
            verdict = "within_cash_and_commitments"
            answer = (
                f"Based on recorded {period.label} activity, a hypothetical {_fmt_money(cur, amount)} expense fits within "
                f"your recorded unallocated cash of {_fmt_money(cur, available_cash)}, leaving {_fmt_money(cur, after_expense)} "
                f"in unallocated cash ({_fmt_money(cur, after_both)} after setting aside {_fmt_money(cur, remaining_commitments)} "
                "for remaining Rent, Bills, and Savings & Investments allocations)."
            )
            tone = "positive"
        elif after_expense >= 0:
            verdict = "tight_with_commitments"
            shortfall = abs(after_both)
            answer = (
                f"Your recorded unallocated cash for {period.label} is {_fmt_money(cur, available_cash)}, which covers a hypothetical "
                f"{_fmt_money(cur, amount)} expense on paper (leaving {_fmt_money(cur, after_expense)}). However, after accounting for "
                f"{_fmt_money(cur, remaining_commitments)} in remaining Rent, Bills, and Savings & Investments allocations, "
                f"it would create a {_fmt_money(cur, shortfall)} shortfall against those planned commitments."
            )
            tone = "warning"
        else:
            verdict = "exceeds_available_cash"
            shortfall = abs(after_expense)
            income_note = ""
            if report.income == 0 and plan.monthly_income > 0:
                baseline_cash = plan.monthly_income - report.consumption_expenses - report.investment_contributions
                baseline_after = baseline_cash - amount - remaining_commitments
                income_note = (
                    f" Note: no income is recorded for {period.label} yet. Assuming your configured monthly income baseline "
                    f"of {_fmt_money(cur, plan.monthly_income)} is received, estimated remaining cash after recorded outlays, "
                    f"remaining commitments, and this expense would be {_fmt_money(cur, baseline_after)}."
                )
                assumptions.append(
                    f"No income transactions are recorded for {period.label}; the conditional note uses your configured profile "
                    f"monthly income baseline ({_fmt_money(cur, plan.monthly_income)}), which is not yet recorded income."
                )
            reserve_note = (
                f" (Your Emergency / Flexible Fund allocation currently shows {_fmt_money(cur, emergency_remaining)} unspent in the monthly plan.)"
                if emergency_remaining > 0
                else ""
            )
            answer = (
                f"A hypothetical {_fmt_money(cur, amount)} expense exceeds your recorded {period.label} unallocated cash of "
                f"{_fmt_money(cur, available_cash)} by {_fmt_money(cur, shortfall)}, leaving {_fmt_money(cur, after_expense)} "
                f"before {_fmt_money(cur, remaining_commitments)} in remaining planned commitments.{income_note}{reserve_note}"
            )
            tone = "negative"

        metrics = [
            _money_metric("hypothetical_expense", "Hypothetical expense", cur, amount),
            _money_metric("available_cash", "Current unallocated cash", cur, available_cash, tone="negative" if available_cash < 0 else "neutral"),
            _money_metric("remaining_commitments", "Remaining commitments", cur, remaining_commitments),
            _money_metric("cash_after_expense", "Cash after expense", cur, after_expense, tone=tone),
        ]
        figures = {
            "currency": cur,
            "verdict": verdict,
            "hypothetical_amount": str(amount),
            "recorded_income": str(report.income),
            "consumption_expenses": str(report.consumption_expenses),
            "investment_contributions": str(report.investment_contributions),
            "available_unallocated_cash": str(available_cash),
            "remaining_commitments": str(remaining_commitments),
            "post_expense_unallocated_cash": str(after_expense),
            "post_expense_after_commitments": str(after_both),
            "emergency_allocation_remaining": str(emergency_remaining),
            "configured_monthly_income": str(plan.monthly_income),
            "planned_unallocated_budget": str(plan.unallocated_amount),
        }
        return AssistantChatResponse(
            intent="affordability_check", answer=answer, metrics=metrics, figures=figures, period=period,
            links=[
                AssistantLink(label="Open Budget Planner", path="/budget", query={"month": plan.month}),
                AssistantLink(label="Open Overview", path="/", query={"month": plan.month}),
            ],
            assumptions=assumptions,
            disclaimer=DISCLAIMER,
        )

    def _unsupported(
        self, session: Session, scope: DemoUserScope, parsed: ParsedQuery, today: date,
    ) -> AssistantChatResponse:
        period = AssistantPeriod(label=parsed.period.label, start_date=parsed.period.start_date, end_date=parsed.period.end_date)
        if parsed.is_mutation_request:
            answer = (
                "I am a read-only assistant and cannot modify budgets, record transactions, or place orders automatically. "
                "You can review and approve changes directly in Budget Planner, Transactions, or Smart Shopping."
            )
            links = [
                AssistantLink(label="Open Budget Planner", path="/budget"),
                AssistantLink(label="Open Smart Shopping", path="/shopping"),
                AssistantLink(label="View Transactions", path="/transactions"),
            ]
        else:
            answer = (
                "I couldn't match that question to a supported financial calculation. "
                "I can answer questions about spending summaries, category totals, income and unallocated cash, "
                "overspending, remaining category budgets, food delivery spend, upcoming groceries, smart-cart comparisons, "
                "and hypothetical affordability checks."
            )
            links = [
                AssistantLink(label="Open Overview", path="/"),
                AssistantLink(label="Open AI Insights", path="/insights"),
            ]
        return AssistantChatResponse(
            intent="unsupported",
            answer=answer,
            period=period,
            links=links,
            suggested_questions=SUGGESTED_QUESTIONS,
            disclaimer=DISCLAIMER,
        )


_DEFAULT_PROVIDER: AssistantProvider = RuleBasedAssistantProvider()


def get_assistant_provider() -> AssistantProvider:
    return _DEFAULT_PROVIDER


def chat(
    session: Session,
    scope: DemoUserScope,
    request: AssistantChatRequest,
    *,
    provider: AssistantProvider | None = None,
    today: date | None = None,
) -> AssistantChatResponse:
    active_provider = provider or get_assistant_provider()
    return active_provider.respond(session, scope, request, today=today or today_in_bengaluru())
