"""FastAPI router for the server-side AI Assistant (HTTP + RBAC + rate limit only)."""

from fastapi import APIRouter, Depends

from modules.ai_assistant.rate_limiter import ai_assistant_limiter
from modules.ai_assistant.schemas import AiAssistantStatusResponse, AiChatRequest, AiChatResponse
from modules.ai_assistant.service import AiAssistantService, get_ai_assistant_service
from modules.auth.permissions import require_permission
from modules.users.model import User

router = APIRouter(
    prefix="/api/v1/ai-assistant",
    tags=["AI Assistant"],
)


@router.get(
    "/status",
    response_model=AiAssistantStatusResponse,
    summary="Check whether the server-side AI provider is configured",
)
def get_ai_status(
    current_user: User = Depends(require_permission("import_files.view")),
    service: AiAssistantService = Depends(get_ai_assistant_service),
) -> AiAssistantStatusResponse:
    return service.get_status()


@router.post(
    "/chat",
    response_model=AiChatResponse,
    summary="Send a message and shipment context to the server-side AI model",
)
def chat_with_ai(
    payload: AiChatRequest,
    current_user: User = Depends(require_permission("import_files.view")),
    service: AiAssistantService = Depends(get_ai_assistant_service),
) -> AiChatResponse:
    ai_assistant_limiter.check(current_user.user_id)
    return service.chat(current_user.user_id, payload)
