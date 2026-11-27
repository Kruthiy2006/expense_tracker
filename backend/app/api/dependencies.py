from typing import Annotated

from fastapi import Depends, HTTPException
from sqlalchemy.orm import Session

from app.config.database import get_db
from app.config.settings import settings
from app.models import User
from app.services.demo_user import DemoUserScope

DatabaseSession = Annotated[Session, Depends(get_db)]


def get_demo_user_scope(session: DatabaseSession) -> DemoUserScope:
    scope = DemoUserScope(settings.demo_user_id)
    if session.scalar(scope.select(User)) is None:
        raise HTTPException(status_code=404, detail="The configured demo user does not exist")
    return scope


ActiveDemoUser = Annotated[DemoUserScope, Depends(get_demo_user_scope)]
