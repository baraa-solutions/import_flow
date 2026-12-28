"""
Customs clearance domain rules: payment / release guards, lab result codes, coded errors.
"""
from datetime import date, datetime
from typing import Any, Optional

from fastapi import HTTPException, status

from modules.common.errors import CodedHTTPException
from modules.common.validators import ensure_file_open

# Payment amounts are EGP with 2 decimals: a difference below one piastre is rounding noise.
MONEY_TOLERANCE = 0.01
PAID_PAYMENT_STATUSES = ("Paid & Verified", "Paid", "Duties Paid")
FINAL_RELEASE_STATUS = "Final Release Granted"

EXEMPTION_RESOLUTION_STATUSES = ("APPLIED", "NOT_APPLIED", "PARTIAL")
EXEMPTION_FOLLOWUP_REQUIRED_STATUSES = ("NOT_APPLIED", "PARTIAL")

DUTY_SOURCE_NAFEZA_ACTUAL = "NAFEZA_ACTUAL"
DUTY_SOURCE_ENGINE_ESTIMATE = "ENGINE_ESTIMATE"
DUTY_SOURCE_LOCAL_ESTIMATE = "LOCAL_ESTIMATE"
ACTUAL_DUTY_ZERO_CONFLICT = "CC_ACTUAL_DUTY_ZERO_CONFLICT"
VALID_DUTY_SOURCES = (
    DUTY_SOURCE_NAFEZA_ACTUAL,
    DUTY_SOURCE_ENGINE_ESTIMATE,
    DUTY_SOURCE_LOCAL_ESTIMATE,
)

# The seven itemised CL-02 components; their rounded sum is total_duty_payable (one formula for every path).
DUTY_COMPONENT_FIELDS = (
    "import_duty_amount",
    "vat_amount",
    "schedule_tax_amount",
    "development_fee_amount",
    "customs_service_fees",
    "wht_amount",
    "lab_service_fees",
)

# LAB_TEST_RESULT codes (enum registration pending, see docs/plans/review-shared-needs.md).
LAB_CONFORMING = "CONFORMING"
LAB_NON_CONFORMING = "NON_CONFORMING"
_LAB_RESULT_LEGACY = {
    "conforming": LAB_CONFORMING,
    "approved": LAB_CONFORMING,
    "مطابق": LAB_CONFORMING,
    "مقبول": LAB_CONFORMING,
    "non-conforming": LAB_NON_CONFORMING,
    "non conforming": LAB_NON_CONFORMING,
    "nonconforming": LAB_NON_CONFORMING,
    "rejected": LAB_NON_CONFORMING,
    "غير مطابق": LAB_NON_CONFORMING,
    "مرفوض": LAB_NON_CONFORMING,
}

DUTY_NOT_PAID_MESSAGE = (
    "لا يمكن إصدار أمر الإفراج الجمركي النهائي قبل تأكيد وتوثيق سداد الرسوم الجمركية بنجاح عبر سداد (CL-03)."
)


def coded_error(status_code: int, code: str, message_ar: str, **params: Any) -> HTTPException:
    """``HTTPException`` with ``detail = {"code", "message" (Arabic), **params}`` (codes listed in
    docs/plans/review-shared-needs.md, "06-07 shared needs")."""
    return HTTPException(status_code=status_code, detail={"code": code, "message": message_ar, **params})


def normalize_lab_test_result(value: Any) -> str:
    """``CONFORMING`` / ``NON_CONFORMING`` from a code or a legacy label; anything else raises ``ValueError``."""
    text = str(value or "").strip()
    if text.upper() in (LAB_CONFORMING, LAB_NON_CONFORMING):
        return text.upper()
    code = _LAB_RESULT_LEGACY.get(text.lower())
    if code is None:
        raise ValueError("lab_test_result must be CONFORMING or NON_CONFORMING")
    return code


def has_conflicting_zero_actual_duty(record) -> bool:
    """True when ``NAFEZA_ACTUAL`` carries ``actual_duty_total`` equal to 0 (or None),
    yet ``total_duty_payable``, ``duty_paid_amount``, or the sum of the 7 duty components
    is strictly positive (> ``MONEY_TOLERANCE``).

    True customs exemptions (all 0.0) return ``False`` and remain accepted.
    """
    if record is None:
        return False
    source = getattr(record, "actual_duty_source", None)
    if source != DUTY_SOURCE_NAFEZA_ACTUAL:
        return False
    actual = getattr(record, "actual_duty_total", None)
    if actual is not None and float(actual) > MONEY_TOLERANCE:
        return False
    payable = float(getattr(record, "total_duty_payable", 0.0) or 0.0)
    paid = float(getattr(record, "duty_paid_amount", 0.0) or 0.0)
    comp_sum = round(
        sum(float(getattr(record, field, 0.0) or 0.0) for field in DUTY_COMPONENT_FIELDS),
        2,
    )
    return (
        payable > MONEY_TOLERANCE
        or paid > MONEY_TOLERANCE
        or comp_sum > MONEY_TOLERANCE
    )


def build_actual_duty_zero_conflict_error(
    record,
    *,
    import_file_id: Optional[int] = None,
):
    """Build HTTP 409 ``CC_ACTUAL_DUTY_ZERO_CONFLICT`` detailing the conflicting totals."""
    decl_label = (
        str(getattr(record, "declaration_46_no", None) or "").strip()
        or str(getattr(record, "clearance_code", None) or "").strip()
        or f"IMP-{import_file_id or getattr(record, 'import_file_id', '')}"
    )
    actual_val = getattr(record, "actual_duty_total", None)
    payable_val = round(float(getattr(record, "total_duty_payable", 0.0) or 0.0), 2)
    paid_val = round(float(getattr(record, "duty_paid_amount", 0.0) or 0.0), 2)
    comp_sum = round(
        sum(float(getattr(record, field, 0.0) or 0.0) for field in DUTY_COMPONENT_FIELDS),
        2,
    )
    return coded_error(
        status.HTTP_409_CONFLICT,
        ACTUAL_DUTY_ZERO_CONFLICT,
        (
            f"تعارض في إجمالي الرسوم الجمركية الفعلية للإقرار ({decl_label}): "
            f"المصدر NAFEZA_ACTUAL والقيمة الفعلية {actual_val if actual_val is not None else 'NULL'} "
            f"بينما المستحق ({payable_val:,.2f}) أو المدفوع ({paid_val:,.2f}) أو مجموع المكونات ({comp_sum:,.2f}) أكبر من صفر. "
            "يرجى مراجعة المستند الفعلي من نافذة وتصحيح الإجمالي قبل المتابعة."
        ),
        message_en=(
            f"Conflicting actual customs duty on {decl_label}: source is NAFEZA_ACTUAL with "
            f"actual_duty_total={actual_val if actual_val is not None else 'NULL'}, while "
            f"total_duty_payable={payable_val:.2f}, duty_paid_amount={paid_val:.2f}, "
            f"components_sum={comp_sum:.2f}. Please reconcile against official Nafeza documents."
        ),
        declaration_46_no=decl_label,
        actual_duty_total=actual_val,
        total_duty_payable=payable_val,
        duty_paid_amount=paid_val,
        components_sum=comp_sum,
    )


def has_verified_actual_duty(record) -> bool:
    """True when the record carries a verified backend actual duty (NAFEZA_ACTUAL or assessed CL-02 claim)."""
    if record is None:
        return False
    source = getattr(record, "actual_duty_source", None)
    if source == DUTY_SOURCE_LOCAL_ESTIMATE:
        return False
    if source == DUTY_SOURCE_NAFEZA_ACTUAL:
        return True
    return is_assessed(record)


def assessed_duty_total(record) -> float:
    """The assessed duty a payment must cover: ``actual_duty_total`` (CL-02), else ``total_duty_payable``.
    A LOCAL_ESTIMATE draft returns 0.0; explicit zero on NAFEZA_ACTUAL returns 0.0 directly."""
    source = getattr(record, "actual_duty_source", None)
    if source == DUTY_SOURCE_LOCAL_ESTIMATE:
        return 0.0
    if source == DUTY_SOURCE_NAFEZA_ACTUAL and record.actual_duty_total is not None:
        return float(record.actual_duty_total)
    actual = float(record.actual_duty_total or 0.0)
    return actual if actual > 0 else float(record.total_duty_payable or 0.0)


def is_assessed(record) -> bool:
    """Assessed = ``assessment_status == "Assessed"``, assessed total > 0 (or explicit 0.0 on
    NAFEZA_ACTUAL), AND nafeza_claim_number present (proving CL-02 actually ran)."""
    if record is None or getattr(record, "actual_duty_source", None) == DUTY_SOURCE_LOCAL_ESTIMATE:
        return False
    has_amount = assessed_duty_total(record) > 0 or (
        getattr(record, "actual_duty_source", None) == DUTY_SOURCE_NAFEZA_ACTUAL
        and record.actual_duty_total is not None
    )
    return (
        record.assessment_status == "Assessed"
        and has_amount
        and bool((record.nafeza_claim_number or "").strip())
    )


def is_duty_fully_paid(record) -> bool:
    """Paid status AND the paid amount covers the assessed total (a partial payment is not "paid")."""
    if record is None or record.payment_status not in PAID_PAYMENT_STATUSES:
        return False
    return float(record.duty_paid_amount or 0.0) >= assessed_duty_total(record) - MONEY_TOLERANCE


def is_released(record, imp_file=None) -> bool:
    """True once final customs release has been granted on the clearance record or import file."""
    if record is not None and record.status == FINAL_RELEASE_STATUS:
        return True
    if imp_file is not None and getattr(imp_file, "is_customs_released", False):
        return True
    return False


def is_declaration_locked(record, imp_file=None) -> bool:
    """True when explicitly locked OR already released (legacy released rows stay locked)."""
    if record is not None and bool(getattr(record, "is_declaration_locked", False)):
        return True
    return is_released(record, imp_file)


def validate_not_locked(record, imp_file=None) -> None:
    """Block direct edits on a locked customs declaration (409 CC_DECLARATION_LOCKED)."""
    if is_declaration_locked(record, imp_file):
        decl_ref = (
            (getattr(record, "declaration_46_no", None) or "").strip()
            or (getattr(record, "clearance_code", None) or "").strip()
            or f"IMP-{getattr(imp_file, 'import_file_id', '')}"
        )
        raise CodedHTTPException(
            status.HTTP_409_CONFLICT,
            "CC_DECLARATION_LOCKED",
            f"الإقرار الجمركي ({decl_ref}) مقفول ولا يمكن تعديله مباشرة. يرجى إنشاء قيد تعديل لاحق بدلاً من ذلك.",
            declaration_ref=decl_ref,
        )


def validate_exemption_resolution_inputs(
    resolution_status: Optional[str],
    reason: Optional[str],
    difference_egp: Optional[float],
) -> Optional[str]:
    """Validate exemption resolution payload fields. Returns normalized uppercase status or None."""
    if resolution_status is None:
        return None
    normalized = str(resolution_status).strip().upper()
    if normalized not in EXEMPTION_RESOLUTION_STATUSES:
        raise CodedHTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "CC_EXEMPTION_REASON_REQUIRED",
            f"حالة حسم الإعفاء غير صالحة ({resolution_status}). القيم المسموحة: APPLIED, NOT_APPLIED, PARTIAL.",
            resolution_status=normalized,
        )
    if normalized in EXEMPTION_FOLLOWUP_REQUIRED_STATUSES:
        clean_reason = (reason or "").strip()
        if not clean_reason or difference_egp is None:
            raise CodedHTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                "CC_EXEMPTION_REASON_REQUIRED",
                "حالة حسم الإعفاء NOT_APPLIED أو PARTIAL تتطلب إدخال سبب غير فارغ وقيمة فرق الإعفاء بالجنيه.",
                resolution_status=normalized,
            )
    return normalized


def validate_exemption_resolution_for_payment(record) -> None:
    """CL-03 payment guard: block duty payment if exemption resolution is NOT_APPLIED/PARTIAL without reason, diff, and task.
    Legacy rows with exemption_resolution_status IS NULL remain unblocked."""
    if record is None:
        return
    status_val = getattr(record, "exemption_resolution_status", None)
    if status_val not in EXEMPTION_FOLLOWUP_REQUIRED_STATUSES:
        return
    reason = (getattr(record, "exemption_not_applied_reason", None) or "").strip()
    diff = getattr(record, "exemption_difference_egp", None)
    task_id = getattr(record, "exemption_resolution_task_id", None)
    if not reason or diff is None or task_id is None:
        raise CodedHTTPException(
            status.HTTP_409_CONFLICT,
            "CC_EXEMPTION_REASON_REQUIRED",
            "لا يمكن سداد الرسوم الجمركية قبل تسجيل سبب عدم تطبيق الإعفاء وقيمة الفرق وإنشاء مهمة متابعة.",
            resolution_status=status_val,
        )


def validate_not_released(record, imp_file=None) -> None:
    """Guard clearance workflow stages after final customs release (409 CC_ALREADY_RELEASED)."""
    if is_released(record, imp_file):
        raise CodedHTTPException(
            status.HTTP_409_CONFLICT,
            "CC_ALREADY_RELEASED",
            "تم الإفراج الجمركي النهائي عن هذه الشحنة ولا يمكن تعديل مراحل التخليص.",
        )


def validate_not_paid(record) -> None:
    """Guard duty assessment and payment once duties are fully paid (409 CC_ALREADY_PAID)."""
    if is_duty_fully_paid(record):
        raise CodedHTTPException(
            status.HTTP_409_CONFLICT,
            "CC_ALREADY_PAID",
            "تم سداد الرسوم الجمركية بالكامل لهذه الشحنة.",
        )


def validate_delete_allowed(record, imp_file=None) -> None:
    """Block soft-deleting a clearance record once duty is paid or finally released (409 CC_DELETE_NOT_ALLOWED),
    or once explicitly locked prior to release/payment (409 CC_DECLARATION_LOCKED)."""
    if is_released(record, imp_file) or is_duty_fully_paid(record):
        raise CodedHTTPException(
            status.HTTP_409_CONFLICT,
            "CC_DELETE_NOT_ALLOWED",
            "لا يمكن حذف سجل التخليص الجمركي بعد سداد الرسوم أو صدور الإفراج الجمركي النهائي.",
        )
    if record is not None and bool(getattr(record, "is_declaration_locked", False)):
        validate_not_locked(record, imp_file)


def reconcile_duty_target_total(record) -> float:
    """Authoritative approved/paid customs total that reconciled components must equal (never mutated)."""
    source = getattr(record, "actual_duty_source", None)
    if source == DUTY_SOURCE_NAFEZA_ACTUAL and record.actual_duty_total is not None:
        return round(float(record.actual_duty_total), 2)
    assessed_total = float(record.actual_duty_total or record.total_duty_payable or 0.0)
    paid = float(record.duty_paid_amount or 0.0)
    return round(assessed_total or paid, 2)


def validate_reconcile_source_policy(
    record,
    *,
    confirm_nafeza_source: bool = False,
    confirm_legacy_null_review: bool = False,
    nafeza_claim_number: Optional[str] = None,
    sadad_number: Optional[str] = None,
) -> tuple[Optional[str], str, Optional[str], Optional[str]]:
    """Enforce source integrity during component reconciliation.

    - ``LOCAL_ESTIMATE`` is always rejected with 409.
    - ``NAFEZA_ACTUAL`` stays ``NAFEZA_ACTUAL``.
    - ``None`` (legacy) or other non-``NAFEZA_ACTUAL`` sources are NEVER auto-upgraded:
      * Upgraded to ``NAFEZA_ACTUAL`` ONLY when ``confirm_nafeza_source=True`` AND a Nafeza
        claim or Sadad reference exists (on the payload or the record).
      * Kept ``None`` and documented in ``AuditLog`` when ``confirm_legacy_null_review=True``
        (without ``confirm_nafeza_source``) for legacy ``None`` records only.
      * Otherwise rejected with 409 ``CC_RECONCILE_NULL_SOURCE_NEEDS_REVIEW``.

    Returns ``(new_source, review_mode, claim_to_set, sadad_to_set)``.
    """
    source = getattr(record, "actual_duty_source", None)
    if source == DUTY_SOURCE_LOCAL_ESTIMATE:
        raise CodedHTTPException(
            status.HTTP_409_CONFLICT,
            "CC_RECONCILE_LOCAL_ESTIMATE_FORBIDDEN",
            "لا يمكن تسوية مكونات الرسوم الجمركية لسجل مصدره تقدير محلي (LOCAL_ESTIMATE).",
        )

    clean_claim = (nafeza_claim_number or "").strip() or None
    clean_sadad = (sadad_number or "").strip() or None
    existing_claim = (getattr(record, "nafeza_claim_number", None) or "").strip() or None
    existing_sadad = (getattr(record, "sadad_number", None) or "").strip() or None
    claim_to_set = clean_claim if (clean_claim and not existing_claim) else None
    sadad_to_set = clean_sadad if (clean_sadad and not existing_sadad) else None

    if source == DUTY_SOURCE_NAFEZA_ACTUAL:
        return DUTY_SOURCE_NAFEZA_ACTUAL, "NAFEZA_ALREADY_VERIFIED", claim_to_set, sadad_to_set

    has_nafeza_ref = bool(existing_claim or existing_sadad or clean_claim or clean_sadad)
    if confirm_nafeza_source:
        if not has_nafeza_ref:
            raise CodedHTTPException(
                status.HTTP_409_CONFLICT,
                "CC_RECONCILE_NULL_SOURCE_NEEDS_REVIEW",
                "لترقية مصدر الرسوم إلى NAFEZA_ACTUAL يلزم إرفاق أو وجود رقم مطالبة نافذة أو رقم السداد الإلكتروني (سداد).",
            )
        return DUTY_SOURCE_NAFEZA_ACTUAL, "NAFEZA_CONFIRMED_UPGRADE", claim_to_set, sadad_to_set

    if source is None and confirm_legacy_null_review:
        return None, "LEGACY_NULL_ADMIN_REVIEW", None, None

    raise CodedHTTPException(
        status.HTTP_409_CONFLICT,
        "CC_RECONCILE_NULL_SOURCE_NEEDS_REVIEW",
        "السجل غير موثق بمصدر NAFEZA_ACTUAL. أكّد مطابقة مستند نافذة (confirm_nafeza_source مع رقم المطالبة أو السداد) أو أكّد المراجعة الإدارية التاريخية (confirm_legacy_null_review).",
    )


def validate_reconcile_components_sum(target_total: float, components: dict[str, float]) -> float:
    """Require sum of the seven components to match the approved total within ±0.01 EGP."""
    comp_sum = round(sum(float(v or 0.0) for v in components.values()), 2)
    diff = round(float(target_total) - comp_sum, 2)
    if abs(diff) > MONEY_TOLERANCE:
        raise CodedHTTPException(
            status.HTTP_409_CONFLICT,
            "CC_RECONCILE_TOTAL_MISMATCH",
            f"مجموع مكونات الرسوم ({comp_sum:,.2f} ج.م) لا يطابق إجمالي الجمارك المعتمد ({float(target_total):,.2f} ج.م) — الفرق {diff:+,.2f} ج.م.",
        )
    return comp_sum


def validate_bank_receipt_no(receipt_no: str) -> None:
    """Validates bank receipt number is non-empty and has proper format."""
    if not receipt_no or not receipt_no.strip():
        raise HTTPException(status_code=400, detail="رقم إيصال السداد البنكي إجباري ومطلوب لتوثيق سداد الرسوم الجمركية.")


def validate_duty_payment_amount(record, paid_amount: float) -> None:
    """CL-05: a payment needs an assessed record (409) and must cover the assessed total (400, no partials)."""
    if not is_assessed(record):
        raise coded_error(
            status.HTTP_409_CONFLICT,
            "CC_DUTY_NOT_ASSESSED",
            "لا يمكن تسجيل السداد قبل احتساب الرسوم الجمركية النهائية (CL-02).",
        )
    assessed = assessed_duty_total(record)
    if float(paid_amount) < assessed - MONEY_TOLERANCE:
        raise coded_error(
            status.HTTP_400_BAD_REQUEST,
            "CC_DUTY_UNDERPAID",
            f"المبلغ المسدد ({round(float(paid_amount), 2)}) أقل من إجمالي الرسوم الجمركية المحتسبة ({round(assessed, 2)}).",
            paid_amount=round(float(paid_amount), 2),
            assessed_amount=round(assessed, 2),
        )


def validate_release_payment(record) -> None:
    """CL-06: release only for an existing record whose duty is fully paid."""
    if is_duty_fully_paid(record):
        return
    if record is not None and record.payment_status in PAID_PAYMENT_STATUSES:
        raise coded_error(
            status.HTTP_400_BAD_REQUEST,
            "CC_DUTY_UNDERPAID",
            "لا يمكن إصدار الإفراج الجمركي: المبلغ المسدد أقل من إجمالي الرسوم الجمركية المحتسبة.",
            paid_amount=round(float(record.duty_paid_amount or 0.0), 2),
            assessed_amount=round(assessed_duty_total(record), 2),
        )
    raise coded_error(status.HTTP_400_BAD_REQUEST, "CC_DUTY_NOT_PAID", DUTY_NOT_PAID_MESSAGE)


def validate_release_permit_no(permit_no: Optional[str]) -> str:
    text = (permit_no or "").strip()
    if not text:
        raise HTTPException(status_code=400, detail="رقم إذن/تصريح الإفراج الجمركي النهائي مطلوب ولا يمكن أن يكون فارغاً.")
    if len(text) < 3:
        raise HTTPException(status_code=400, detail="رقم إذن الإفراج الجمركي الأخضر يجب ألا يقل عن 3 أحرف أو أرقام.")
    return text


def acid_expiry_date(imp_file) -> Optional[date]:
    """The file's ACID expiry as a date; an unparseable stored value is a 400, never silently ignored."""
    value = getattr(imp_file, "acid_expiry_date", None)
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        raise coded_error(
            status.HTTP_400_BAD_REQUEST,
            "CC_ACID_EXPIRY_INVALID",
            "تاريخ انتهاء صلاحية رقم ACID المسجل على ملف الشحنة غير صالح. يرجى تصحيحه أولاً.",
            import_file_id=imp_file.import_file_id,
        )


def validate_acid_not_expired_for_release(imp_file) -> None:
    """DC-02 / ACID-002: hard block of the final release while the ACID is expired."""
    if imp_file.is_customs_released:
        return
    expiry = acid_expiry_date(imp_file)
    if expiry and expiry < date.today():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"حظر الإفراج الجمركي: رقم القيد الجمركي ACID ({imp_file.acid_number or 'غير محدد'}) "
                f"منتهي الصلاحية منذ {expiry}. "
                "لا يجوز إصدار إذن الإفراج الجمركي النهائي إلا بعد تجديد أو تمديد صلاحية الرقم التعريفي عبر منظومة نافذة."
            ),
        )


def validate_under_bond_allowed(record, imp_file) -> None:
    """CL-08: no under-bond release on a record already under bond or finally released."""
    released = record.status == FINAL_RELEASE_STATUS or bool(imp_file is not None and imp_file.is_customs_released)
    if record.is_under_bond_release or released:
        raise coded_error(
            status.HTTP_409_CONFLICT,
            "CC_UNDER_BOND_NOT_ALLOWED",
            "لا يمكن إصدار إفراج تحت التحفظ: الشحنة مفرج عنها تحت التحفظ أو إفراجاً نهائياً بالفعل.",
            clearance_status=record.status,
        )


def validate_release_not_quarantined(record) -> None:
    """No final release while the under-bond quarantine lock is active (lab result pending / non-conforming)."""
    if record is not None and record.quarantine_lock:
        raise coded_error(
            status.HTTP_409_CONFLICT,
            "CC_RELEASE_QUARANTINE_LOCKED",
            "لا يمكن إصدار الإفراج الجمركي النهائي والشحنة تحت التحفظ المعملي. يجب تسجيل نتيجة فحص مطابقة وفك التحفظ أولاً.",
            clearance_code=record.clearance_code,
        )


def validate_lab_result_open(record) -> None:
    """A lab result is recorded only while the quarantine lock is active and the record is not finally released."""
    if record.status == FINAL_RELEASE_STATUS or not record.quarantine_lock:
        raise coded_error(
            status.HTTP_409_CONFLICT,
            "CC_LAB_RESULT_ALREADY_FINAL",
            "تم تسجيل نتيجة الفحص المعملي وفك التحفظ أو الإفراج النهائي بالفعل لهذه الشحنة.",
            clearance_status=record.status,
        )


from modules.financial_settlement.validators import LOCKED_SETTLEMENT_STATUSES

SETTLEMENT_LOCKED_STATUSES = LOCKED_SETTLEMENT_STATUSES


def validate_settlement_open(
    db: Any, import_file_id: int, entity_label: str = "فواتير التخليص والرسوم الجمركية"
) -> None:
    """CL-05 / BEW0-06: clearance duties and invoices cannot be modified after the landed-cost settlement is approved."""
    from modules.financial_settlement.model import LandedCostSettlementRecord

    settlement = (
        db.query(LandedCostSettlementRecord)
        .filter(
            LandedCostSettlementRecord.import_file_id == import_file_id,
            LandedCostSettlementRecord.is_active == True,  # noqa: E712
        )
        .first()
    )
    if settlement and settlement.status in LOCKED_SETTLEMENT_STATUSES:
        raise coded_error(
            status.HTTP_409_CONFLICT,
            "CC_SETTLEMENT_LOCKED",
            f"لا يمكن تعديل {entity_label} بعد اعتماد تسوية تكلفة الوصول.",
            settlement_code=settlement.settlement_code,
            settlement_status=settlement.status,
        )


def validate_release_regulatory_requirements(db: Any, import_file_id: int) -> None:
    """CL-04 Customs Release Guard:
    Verify regulatory authority approvals (GOEIC / NFSA / technical authorities)
    and pre-shipment/goods inspection requirements before issuing customs release.
    """
    from modules.import_requirements.repository import get_assessment_by_import_file

    assessment = get_assessment_by_import_file(db, import_file_id)
    if assessment is None:
        return

    import_permit_required = bool(assessment.import_permit_required)
    permit_status = assessment.permit_status
    inspection_required = bool(assessment.inspection_required)
    inspection_status = assessment.inspection_status

    permit_failed = import_permit_required and permit_status != "Approved"
    inspection_failed = inspection_required and inspection_status not in ("Completed", "Waived")

    if permit_failed or inspection_failed:
        errors = []
        if permit_failed:
            authority = assessment.permit_issuing_authority or "الرقابة على الصادرات والواردات (GOEIC) / سلامة الغذاء"
            errors.append(
                f"موافقة الجهات الرقابية مطلوبة ({authority}) وحالتها الحالية '{permit_status}' وليست 'Approved'."
            )
        if inspection_failed:
            body = assessment.inspection_body or "فحص ومعاينة البضاعة"
            errors.append(
                f"فحص ومعاينة البضاعة مطلوب ({body}) وحالته الحالية '{inspection_status}' وليست 'Completed' أو 'Waived'."
            )

        raise CodedHTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "CC_REGULATORY_REQUIREMENTS_NOT_MET",
            (
                "لا يمكن إصدار الإفراج الجمركي: لم تكتمل موافقات الجهات الرقابية أو فحص ومعاينة البضاعة "
                "(GOEIC / سلامة الغذاء / الفحص الفني)."
            ),
            errors="; ".join(errors),
            import_file_id=import_file_id,
            assessment_id=assessment.assessment_id,
            assessment_code=assessment.assessment_code,
            import_permit_required=import_permit_required,
            permit_status=permit_status,
            permit_issuing_authority=assessment.permit_issuing_authority,
            inspection_required=inspection_required,
            inspection_status=inspection_status,
            inspection_body=assessment.inspection_body,
        )
