"""
Base data structures and status models for Pre-Deploy Verification Gate.
Zero-tolerance enforcement: statuses are PASS or FAIL only.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Optional


class Status(str, Enum):
    PASS = "PASS"
    FAIL = "FAIL"


@dataclass
class CheckResult:
    item_id: str
    target: str
    name: str
    status: Status
    details: str
    evidence: str
    command: Optional[str] = None
    exit_code: Optional[int] = None
    output_excerpt: Optional[str] = None
    duration_seconds: float = 0.0
    reused_from: Optional[str] = None


class GateUsageError(Exception):
    """Raised on invalid CLI arguments or invocation errors (Exit code 2)."""
