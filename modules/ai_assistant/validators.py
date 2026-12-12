"""Validation rules and coded HTTP errors for the AI Assistant module."""

import re
from typing import Optional

from fastapi import HTTPException, status

CODE_PROVIDER_NOT_CONFIGURED = "AI_PROVIDER_NOT_CONFIGURED"
CODE_PROVIDER_ERROR = "AI_PROVIDER_ERROR"
CODE_RATE_LIMIT_EXCEEDED = "AI_RATE_LIMIT_EXCEEDED"
CODE_INVALID_SESSION = "AI_INVALID_SESSION"
CODE_INVALID_TOOL = "AI_INVALID_TOOL"

MSG_PROVIDER_NOT_CONFIGURED = "المساعد الذكي غير مهيأ على الخادم حالياً. يرجى التواصل مع مدير النظام."
MSG_PROVIDER_ERROR = "تعذر الحصول على رد من خوادم الذكاء الاصطناعي حالياً. يرجى المحاولة بعد لحظات."
MSG_RATE_LIMIT_EXCEEDED = "تم تجاوز الحد المسموح من طلبات المساعد الذكي. يرجى الانتظار قليلاً ثم المحاولة مرة أخرى."
MSG_INVALID_SESSION = "جلسة المحادثة غير صالحة أو منتهية. يرجى بدء محادثة جديدة."
MSG_INVALID_TOOL = "أداة غير معروفة في استجابة المساعد الذكي."

SESSION_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{8,64}$")
CONTROL_CHARS_PATTERN = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

WRITE_TOOL_NAMES = frozenset({
    "update_container_allocation",
    "create_or_update_booking",
    "skip_step",
    "register_pending_reference",
})

KNOWN_TOOL_NAMES = WRITE_TOOL_NAMES | frozenset({
    "search_shipments",
    "query_acid_status",
    "query_shipment_field",
    "query_step_policy",
    "get_agent_audit_trail",
})


def coded_error(status_code: int, code: str, message: str, headers: Optional[dict] = None) -> HTTPException:
    return HTTPException(status_code=status_code, detail={"code": code, "message": message}, headers=headers)


def clean_text(value: Optional[str], max_length: int) -> Optional[str]:
    if value is None:
        return None
    cleaned = CONTROL_CHARS_PATTERN.sub("", value).strip()
    return cleaned[:max_length]


def validate_session_id(session_id: Optional[str]) -> str:
    if not session_id or not SESSION_ID_PATTERN.fullmatch(session_id):
        raise coded_error(status.HTTP_400_BAD_REQUEST, CODE_INVALID_SESSION, MSG_INVALID_SESSION)
    return session_id


def validate_tool_names(tool_names: list[str]) -> None:
    for name in tool_names:
        if name not in KNOWN_TOOL_NAMES:
            raise coded_error(status.HTTP_400_BAD_REQUEST, CODE_INVALID_TOOL, MSG_INVALID_TOOL)
