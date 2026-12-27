import re
from typing import Optional

from fastapi import HTTPException, status

_ENTITY_TYPE_RE = re.compile(r"^[a-z0-9][a-z0-9_.:-]{0,99}$")


def normalize_entity_type(value: str) -> str:
    cleaned = (value or "").strip().lower()
    if not cleaned or len(cleaned) > 100 or not _ENTITY_TYPE_RE.match(cleaned):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "INVALID_ENTITY_TYPE",
                "message": "نوع السجل غير صالح.",
            },
        )
    return cleaned


def normalize_entity_id(value: str) -> str:
    cleaned = str(value if value is not None else "").strip()
    if not cleaned or len(cleaned) > 100:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "INVALID_ENTITY_ID",
                "message": "معرّف السجل غير صالح.",
            },
        )
    return cleaned


def normalize_lock_token(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    cleaned = str(value).strip()
    return cleaned if cleaned else None


def normalize_reason(value: str) -> str:
    cleaned = (value or "").strip()
    if not cleaned or len(cleaned) > 500:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "INVALID_REASON",
                "message": "يجب إدخال سبب واضح لفك القفل قسرياً (1-500 حرف).",
            },
        )
    return cleaned
