from fastapi import APIRouter

from app.api.dependencies import ActiveDemoUser, DatabaseSession
from app.schemas.assistant import AssistantChatRequest, AssistantChatResponse
from app.services import assistant

router = APIRouter(prefix="/assistant", tags=["Ask FinPulse AI"])


@router.post("/chat")
def chat_with_assistant(
    payload: AssistantChatRequest, session: DatabaseSession, scope: ActiveDemoUser,
) -> AssistantChatResponse:
    try:
        return assistant.chat(session, scope, payload)
    finally:
        # Keep the assistant strictly read-only at the transaction boundary.
        session.rollback()
