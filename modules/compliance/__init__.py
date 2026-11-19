"""
Pre-ACID Compliance Gate Module for ImportFlow ERP.
Enforces Ministerial Decree 43/2016 (Qualified Factory Registration)
and GOEIC White List 770/2005 regulatory clearance prior to ACID declaration.
"""

from .schemas import (
    ComplianceAlert,
    PreAcidCheckRequest,
    PreAcidCheckResponse,
)
from .service import pre_acid_compliance_check
from .router import compliance_router, router

__all__ = [
    "ComplianceAlert",
    "PreAcidCheckRequest",
    "PreAcidCheckResponse",
    "pre_acid_compliance_check",
    "compliance_router",
    "router",
]
