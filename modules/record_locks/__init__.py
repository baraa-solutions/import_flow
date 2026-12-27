"""Pessimistic Edit Lock Engine (Phase 2)."""

from .model import RecordLock
from .service import (
    EDIT_LOCK_HEADER,
    RecordLockService,
    assert_edit_lock_valid,
    require_record_edit_lock,
)

__all__ = [
    "EDIT_LOCK_HEADER",
    "RecordLock",
    "RecordLockService",
    "assert_edit_lock_valid",
    "require_record_edit_lock",
]
