from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Query

from app.api.dependencies import ActiveDemoUser, DatabaseSession
from app.schemas.insight import ApplyInsight, InsightFeed, InsightView
from app.services import insights
from app.services.budget import BudgetError

router = APIRouter(prefix="/insights", tags=["Financial Insights"])
InsightID = Annotated[int, Path(ge=1, le=2_147_483_647)]


def _commit(session, operation, *args):
    try:
        response = operation(session, *args)
        session.commit()
        return response
    except (insights.InsightError, BudgetError) as error:
        session.rollback()
        raise HTTPException(error.status, str(error)) from error


@router.get("")
def read_insights(
    session: DatabaseSession, scope: ActiveDemoUser, limit: Annotated[int, Query(ge=1, le=100)] = 100,
) -> InsightFeed:
    return _commit(session, insights.read_feed, scope, limit)


@router.post("/{insight_id}/apply")
def apply(insight_id: InsightID, payload: ApplyInsight, session: DatabaseSession, scope: ActiveDemoUser) -> InsightView:
    return _commit(session, insights.apply_insight, scope, insight_id, payload)


@router.post("/{insight_id}/dismiss")
def dismiss(insight_id: InsightID, session: DatabaseSession, scope: ActiveDemoUser) -> InsightView:
    return _commit(session, insights.dismiss_insight, scope, insight_id)
