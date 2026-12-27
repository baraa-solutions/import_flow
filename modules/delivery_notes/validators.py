"""Validation helpers and coded HTTP error builders for delivery notes Stage 4 (PR-1D)."""

from __future__ import annotations

from typing import Any, Dict, Optional

from fastapi import HTTPException

from modules.common import system_messages as sm


def dn_error(
    status_code: int,
    code: str,
    *,
    params: Optional[Dict[str, Any]] = None,
    extra: Optional[Dict[str, Any]] = None,
) -> HTTPException:
    """Build a coded HTTPException whose code is registered in system_messages.CATALOG."""
    safe_params = params or {}
    detail: Dict[str, Any] = {
        "code": code,
        "message": sm.render_en(code, safe_params, "note"),
    }
    if safe_params:
        detail["params"] = safe_params
    if extra:
        detail.update(extra)
    return HTTPException(status_code=status_code, detail=detail)
