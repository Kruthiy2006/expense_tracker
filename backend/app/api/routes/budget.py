from datetime import date
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query

from app.api.dependencies import ActiveDemoUser, DatabaseSession
from app.schemas.budget import ApplyBudgetRecommendation, BudgetOverview, BudgetQuery, BudgetRecommendation, ManualBudgetWrite
from app.services import budget, transaction_hooks
from app.utils.dates import today_in_bengaluru

router = APIRouter(prefix="/budget", tags=["Adaptive Budget Planner"])


def _report_month(filters: BudgetQuery, today: date) -> date:
    return date.fromisoformat(f"{filters.month}-01") if filters.month else today.replace(day=1)


@router.get("")
def read_budget(
    filters: Annotated[BudgetQuery, Query()], session: DatabaseSession, scope: ActiveDemoUser,
) -> BudgetOverview:
    today = today_in_bengaluru()
    return budget.read_budget(session, scope, _report_month(filters, today), today)


@router.put("")
def update_budget(
    payload: ManualBudgetWrite | ApplyBudgetRecommendation,
    filters: Annotated[BudgetQuery, Query()], session: DatabaseSession, scope: ActiveDemoUser,
    background: BackgroundTasks,
) -> BudgetOverview:
    today = today_in_bengaluru()
    try:
        result = budget.change_budget(session, scope, _report_month(filters, today), today, payload)
        session.commit()
        if payload.mode != "validate":
            background.add_task(transaction_hooks.refresh_after_commit, scope.user_id, session.get_bind())
        return result
    except budget.BudgetError as error:
        session.rollback()
        raise HTTPException(error.status, str(error)) from error


@router.post("/auto-calibrate")
def preview_recommendation(session: DatabaseSession, scope: ActiveDemoUser) -> BudgetRecommendation:
    return budget.recommend_budget(session, scope, today_in_bengaluru())
