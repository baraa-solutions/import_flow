"""Pydantic request/response contracts for the server-side AI Assistant endpoint."""

from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field, model_validator


class ShipmentContextPayload(BaseModel):
    shipment_id: Optional[int] = Field(None, gt=0)
    file_code: Optional[str] = Field(None, max_length=64)
    shipment_name: Optional[str] = Field(None, max_length=255)
    client_name: Optional[str] = Field(None, max_length=255)
    step_id: Optional[int] = Field(None, ge=1, le=10)
    step_name: Optional[str] = Field(None, max_length=255)
    screen_reference: Optional[str] = Field(None, max_length=255)
    live_data: Optional[str] = Field(None, max_length=60000)
    screen_context: Optional[str] = Field(None, max_length=255)
    language: Literal["ar", "en"] = "ar"


class AiToolResponsePayload(BaseModel):
    name: str = Field(..., min_length=1, max_length=128)
    response: Dict[str, Any] = Field(default_factory=dict)


class AiChatRequest(BaseModel):
    message: Optional[str] = Field(None, max_length=8000)
    session_id: Optional[str] = Field(None, min_length=8, max_length=64)
    shipment_context: Optional[ShipmentContextPayload] = None
    tool_responses: Optional[List[AiToolResponsePayload]] = Field(None, max_length=16)

    @model_validator(mode="after")
    def _validate_turn(self) -> "AiChatRequest":
        has_message = bool(self.message and self.message.strip())
        has_tool_results = bool(self.tool_responses)
        if not has_message and not has_tool_results:
            raise ValueError("Either message or tool_responses must be provided.")
        if has_tool_results and not self.session_id:
            raise ValueError("session_id is required when submitting tool_responses.")
        return self


class AiToolCall(BaseModel):
    name: str
    args: Dict[str, Any] = Field(default_factory=dict)


class AiChatResponse(BaseModel):
    session_id: str
    reply: Optional[str] = None
    tool_calls: List[AiToolCall] = Field(default_factory=list)
    model: Optional[str] = None
    did_perform_write: bool = False


class AiAssistantStatusResponse(BaseModel):
    configured: bool
    default_model: str
    supported_models: List[str]
