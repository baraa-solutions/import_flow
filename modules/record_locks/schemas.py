from typing import Any, Dict, Optional

from pydantic import BaseModel, Field


class AcquireLockRequest(BaseModel):
    entity_type: str = Field(..., min_length=1, max_length=100)
    entity_id: str = Field(..., min_length=1, max_length=100)


class HeartbeatLockRequest(BaseModel):
    entity_type: str = Field(..., min_length=1, max_length=100)
    entity_id: str = Field(..., min_length=1, max_length=100)
    lock_token: str = Field(..., min_length=1, max_length=128)
    is_user_active: bool = True


class ReleaseLockRequest(BaseModel):
    entity_type: str = Field(..., min_length=1, max_length=100)
    entity_id: str = Field(..., min_length=1, max_length=100)
    lock_token: str = Field(..., min_length=1, max_length=128)


class ForceUnlockRequest(BaseModel):
    entity_type: str = Field(..., min_length=1, max_length=100)
    entity_id: str = Field(..., min_length=1, max_length=100)
    reason: str = Field(..., min_length=1, max_length=500)


class RecordLockResponse(BaseModel):
    lock_token: str
    entity_type: str
    entity_id: str
    locked_by: str
    locked_by_name: str
    locked_at: str
    last_heartbeat_at: str
    expires_at: str
    idle_warning_at: str
    idle_timeout_at: str
    is_owner: bool = True


class ReleaseLockResponse(BaseModel):
    released: bool


class LockStatusResponse(BaseModel):
    is_locked: bool
    lock: Optional[Dict[str, Any]] = None


class ForceUnlockResponse(BaseModel):
    unlocked: bool
    previous_locked_by: Optional[str] = None
