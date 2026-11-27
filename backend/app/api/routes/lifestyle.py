from typing import Annotated

from fastapi import APIRouter, Query

from app.api.dependencies import ActiveDemoUser, DatabaseSession
from app.schemas.expense_api import DateFilters
from app.schemas.lifestyle import LifestyleResponse
from app.services.lifestyle import get_lifestyle

router = APIRouter(tags=["Lifestyle Intelligence"])


@router.get("/lifestyle")
def read_lifestyle(
    filters: Annotated[DateFilters, Query()], session: DatabaseSession, scope: ActiveDemoUser,
) -> LifestyleResponse:
    result = get_lifestyle(session, scope, filters)
    session.commit()
    return result
