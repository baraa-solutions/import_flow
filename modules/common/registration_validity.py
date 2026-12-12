"""Shared Decree 43 & White List 770 registration expiry validity evaluator."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Optional

import settings


class RegistrationValidityStatus:
    NOT_REGISTERED = "NOT_REGISTERED"
    NO_EXPIRY_DATE = "NO_EXPIRY_DATE"
    VALID = "VALID"
    EXPIRING_SOON = "EXPIRING_SOON"
    GRACE = "GRACE"
    EXPIRED = "EXPIRED"


@dataclass(frozen=True)
class RegistrationValidityResult:
    status: str
    is_valid: bool
    days_remaining: Optional[int]
    alert_code: Optional[str]
    alert_level: Optional[str]
    message: str
    message_ar: str


def _to_date(value: Optional[date | datetime]) -> Optional[date]:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    return value


def _reg_label(registration_type: str) -> tuple[str, str]:
    norm = (registration_type or "").strip().upper()
    if norm in ("WHITE_LIST", "WHITE_LIST_770", "770"):
        return ("White List (Decree 770)", "القائمة البيضاء (قرار 770)")
    if norm in ("ISO", "ISO_9001"):
        return ("ISO Certificate", "شهادة الآيزو (ISO)")
    return ("Decree 43/2016", "القرار 43 لسنة 2016")


def evaluate_registration_validity(
    registered: bool,
    expiry_date: Optional[date | datetime],
    reference_date: Optional[date | datetime] = None,
    registration_type: str = "DECREE_43",
) -> RegistrationValidityResult:
    """Evaluate registration validity against configurable EXPIRY_WARNING_DAYS & DECREE43_GRACE_DAYS."""
    label_en, label_ar = _reg_label(registration_type)
    if not bool(registered):
        return RegistrationValidityResult(
            status=RegistrationValidityStatus.NOT_REGISTERED,
            is_valid=False,
            days_remaining=None,
            alert_code=None,
            alert_level=None,
            message=f"{label_en} registration is not active.",
            message_ar=f"لا يوجد قيد مفعّل لـ {label_ar}.",
        )

    exp = _to_date(expiry_date)
    if exp is None:
        return RegistrationValidityResult(
            status=RegistrationValidityStatus.NO_EXPIRY_DATE,
            is_valid=True,
            days_remaining=None,
            alert_code="REGISTRATION_EXPIRY_MISSING",
            alert_level="WARNING",
            message=f"{label_en} is marked registered without an expiry date.",
            message_ar=f"تم تفعيل قيد {label_ar} بدون تحديد تاريخ انتهاء.",
        )

    ref = _to_date(reference_date) or date.today()
    days_remaining = (exp - ref).days
    warning_days = int(getattr(settings, "EXPIRY_WARNING_DAYS", 30))
    grace_days = int(getattr(settings, "DECREE43_GRACE_DAYS", 30))
    norm_type = (registration_type or "DECREE_43").strip().upper()
    has_grace = norm_type in ("DECREE_43", "DECREE43")

    if days_remaining > warning_days:
        return RegistrationValidityResult(
            status=RegistrationValidityStatus.VALID,
            is_valid=True,
            days_remaining=days_remaining,
            alert_code=None,
            alert_level=None,
            message=f"{label_en} registration is valid until {exp.isoformat()}.",
            message_ar=f"قيد {label_ar} سارٍ حتى {exp.isoformat()}.",
        )

    if 0 <= days_remaining <= warning_days:
        return RegistrationValidityResult(
            status=RegistrationValidityStatus.EXPIRING_SOON,
            is_valid=True,
            days_remaining=days_remaining,
            alert_code="REGISTRATION_EXPIRING_SOON",
            alert_level="INFO",
            message=f"{label_en} registration expires in {days_remaining} day(s) ({exp.isoformat()}).",
            message_ar=f"ينتهي قيد {label_ar} خلال {days_remaining} يوماً ({exp.isoformat()}).",
        )

    if has_grace and -grace_days <= days_remaining < 0:
        return RegistrationValidityResult(
            status=RegistrationValidityStatus.GRACE,
            is_valid=True,
            days_remaining=days_remaining,
            alert_code="REGISTRATION_IN_GRACE",
            alert_level="WARNING",
            message=(
                f"{label_en} expired on {exp.isoformat()} and is within the "
                f"{grace_days}-day post-expiry grace period."
            ),
            message_ar=(
                f"انتهى قيد {label_ar} في {exp.isoformat()} ويعمل حالياً داخل مهلة السماح "
                f"({grace_days} يوماً بعد الانتهاء)."
            ),
        )

    return RegistrationValidityResult(
        status=RegistrationValidityStatus.EXPIRED,
        is_valid=False,
        days_remaining=days_remaining,
        alert_code="REGISTRATION_EXPIRED",
        alert_level="ERROR",
        message=f"{label_en} registration expired on {exp.isoformat()}.",
        message_ar=f"انتهت صلاحية قيد {label_ar} بتاريخ {exp.isoformat()}.",
    )
