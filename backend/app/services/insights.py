from collections import Counter
from datetime import date, datetime, timedelta, timezone

from pydantic import ValidationError
from sqlalchemy import case
from sqlalchemy.orm import Session

from app.models import AIInsight, Transaction
from app.schemas.budget import ManualBudgetWrite
from app.schemas.insight import ApplyInsight, InsightCounts, InsightFeed, InsightStatus, InsightView, WeeklyCapAction
from app.services.budget import change_budget, read_budget
from app.services.demo_user import DemoUserScope
from app.services.insight_rules import WEEKLY_ORDERING, RuleContext, category_utilisation, food_delivery_surge, weekly_ordering
from app.services.insight_shopping import shopping_insights
from app.services.transactions import in_period
from app.utils.dates import today_in_bengaluru


class InsightError(ValueError):
    def __init__(self, message: str, status: int = 409):
        super().__init__(message)
        self.status = status


def _context(session: Session, scope: DemoUserScope, today: date) -> RuleContext:
    first = today.replace(day=1)
    previous = (first - timedelta(days=1)).replace(day=1)
    earliest = min(previous, today - timedelta(days=59))
    rows = session.scalars(in_period(scope.select(Transaction), (earliest, today))).all()
    return RuleContext(today, read_budget(session, scope, first, today), rows)


def _generated(scope: DemoUserScope):
    return scope.select(AIInsight).where(AIInsight.condition_key.is_not(None))


def _status(row: AIInsight) -> InsightStatus:
    if row.applied_at is not None:
        return "applied"
    if row.is_dismissed:
        return "dismissed"
    return "resolved" if row.resolved_at is not None else "active"


def refresh_insights(session: Session, scope: DemoUserScope, today: date | None = None) -> str:
    """Reconcile derived insights in the caller's transaction."""
    scope.lock_for_write(session)
    context = _context(session, scope, today or today_in_bengaluru())
    candidates = [
        food_delivery_surge(context), weekly_ordering(context), *category_utilisation(context),
        *shopping_insights(session, scope, context),
    ]
    existing = {row.condition_key: row for row in session.scalars(_generated(scope))}
    now = datetime.now(timezone.utc)
    for candidate in candidates:
        if candidate is None:
            continue
        row = existing.pop(candidate.condition_key, None)
        if row is None:
            row = AIInsight(user_id=scope.user_id, condition_key=candidate.condition_key, created_at=now)
            session.add(row)
        elif row.is_dismissed or row.applied_at is not None:
            continue
        row.insight_type = candidate.insight_type
        row.severity = candidate.severity
        row.title = candidate.title
        row.description = candidate.description
        row.calculation = candidate.calculation
        row.potential_savings = candidate.potential_savings
        row.action_payload_json = candidate.action.model_dump(mode="json") if candidate.action else None
        row.resolved_at = None
    for row in existing.values():
        if _status(row) == "active":
            row.resolved_at = now
    session.flush()
    return context.budget.currency


def _supported_action(row: AIInsight) -> WeeklyCapAction:
    if row.insight_type != WEEKLY_ORDERING:
        raise InsightError("This insight has no supported action.", 422)
    try:
        return WeeklyCapAction.model_validate(row.action_payload_json)
    except ValidationError as error:
        raise InsightError("This insight has no valid weekly cap action.", 422) from error


def _view(row: AIInsight) -> InsightView:
    status = _status(row)
    action = None
    if status == "active" and row.insight_type == WEEKLY_ORDERING:
        try:
            action = _supported_action(row)
        except InsightError:
            pass
    return InsightView(
        id=row.id, insight_type=row.insight_type, severity=row.severity, title=row.title, description=row.description,
        calculation=row.calculation or "", potential_savings=row.potential_savings, action=action,
        status=status, created_at=row.created_at, resolved_at=row.resolved_at,
    )


def read_feed(session: Session, scope: DemoUserScope, limit: int) -> InsightFeed:
    today = today_in_bengaluru()
    currency = refresh_insights(session, scope, today)
    query = _generated(scope)
    conditions = (AIInsight.resolved_at.is_(None), AIInsight.is_dismissed.is_(False), AIInsight.applied_at.is_(None))
    severity_rank = case((AIInsight.severity == "high", 0), (AIInsight.severity == "warning", 1), else_=2)
    active = session.scalars(
        query.where(*conditions).order_by(severity_rank, AIInsight.created_at.desc(), AIInsight.id.desc())
    ).all()
    resolved = session.scalars(query.where(AIInsight.id.not_in(
        query.where(*conditions).with_only_columns(AIInsight.id),
    )).order_by(AIInsight.resolved_at.desc(), AIInsight.id.desc())).all()
    counts = Counter(row.severity for row in active)
    return InsightFeed(
        as_of=today, currency=currency, active=[_view(row) for row in active[:limit]],
        resolved=[_view(row) for row in resolved[:limit]],
        counts=InsightCounts(active=len(active), resolved=len(resolved), info=counts["info"],
                             warning=counts["warning"], high=counts["high"]),
    )


def _get_for_update(session: Session, scope: DemoUserScope, insight_id: int) -> AIInsight:
    scope.lock_for_write(session)
    row = session.scalar(_generated(scope).where(AIInsight.id == insight_id))
    if row is None:
        raise InsightError("Insight not found.", 404)
    return row


def dismiss_insight(session: Session, scope: DemoUserScope, insight_id: int) -> InsightView:
    row = _get_for_update(session, scope, insight_id)
    status = _status(row)
    if status == "dismissed":
        return _view(row)
    if status != "active":
        raise InsightError("This insight has already been resolved.")
    row.is_dismissed = True
    row.resolved_at = datetime.now(timezone.utc)
    return _view(row)


def apply_insight(session: Session, scope: DemoUserScope, insight_id: int, payload: ApplyInsight) -> InsightView:
    row = _get_for_update(session, scope, insight_id)
    stored = _supported_action(row)
    if stored.amount != payload.amount:
        raise InsightError("The approved amount differs from the current suggestion. Review the insight again.")
    status = _status(row)
    if status == "applied":
        return _view(row)
    if status != "active":
        raise InsightError("This insight has already been resolved.")

    today = today_in_bengaluru()
    fresh = weekly_ordering(_context(session, scope, today))
    if fresh is None or fresh.condition_key != row.condition_key or fresh.action != stored:
        raise InsightError("This cap suggestion is out of date. Refresh the insights before applying.")
    change_budget(
        session, scope, today.replace(day=1), today,
        ManualBudgetWrite(weekly_food_delivery_cap=stored.amount),
    )
    row.applied_at = row.resolved_at = datetime.now(timezone.utc)
    refresh_insights(session, scope, today)
    return _view(row)
