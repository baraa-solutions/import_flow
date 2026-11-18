"""
Certifications & Trademarks Module (GOEIC Decree 43, ISO 9001, WIPO Madrid, EUIPO, Global Brand).
"""
from .model import CompanyCertifications
from .router import router
from .schemas import (
    CompanyCertificationsBase,
    CompanyCertificationsCreate,
    CompanyCertificationsResponse,
    CompanyCertificationsUpdate,
)
from .service import (
    build_certifications_response,
    get_certifications_service,
    get_effective_decree_43_expiry,
    upsert_certifications_service,
)

__all__ = [
    "CompanyCertifications",
    "router",
    "CompanyCertificationsBase",
    "CompanyCertificationsCreate",
    "CompanyCertificationsResponse",
    "CompanyCertificationsUpdate",
    "build_certifications_response",
    "get_certifications_service",
    "get_effective_decree_43_expiry",
    "upsert_certifications_service",
]
