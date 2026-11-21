import logging
from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

from database.database import Base
from modules.import_companies.model import ImportCompany
from .model import CompanyGoeicRegistration, CompanyRegistrationStep
from .repository import (
    create_registration,
    create_steps_batch,
    get_last_step,
    get_registration_by_id,
    get_registration_by_type,
    get_registrations_by_company,
    get_steps_by_registration_id,
    update_registration,
    update_step,
)
from .schemas import (
    CompanyGoeicRegistrationCreate,
    CompanyGoeicRegistrationResponse,
    CompanyGoeicRegistrationUpdate,
    CompanyRegistrationStepResponse,
    CompanyRegistrationStepUpdate,
    GoeicRegistrationStatus,
    GoeicRegistrationType,
    UploadDecreePdfRequest,
)
from .validators import (
    validate_company_exists,
    validate_registration_exists,
    validate_registration_type,
    validate_step_exists,
    validate_unique_registration,
)


# ==================================================
# Default Steps Generator
# ==================================================

DECREE_43_DEFAULT_STEPS = [
    {
        "step_order": 1,
        "step_title": "ترخيص صناعي",
        "step_description": "الحصول على رخصة التصنيع أو السجل الصناعي للمصنع في بلد المنشأ وتوثيقه.",
    },
    {
        "step_order": 2,
        "step_title": "شهادة جودة IAF/ILAC وعلامة",
        "step_description": "تقديم شهادة الجودة الصادرة من جهة معتمدة من IAF أو ILAC وسند ملكية أو ترخيص العلامة التجارية.",
    },
    {
        "step_order": 3,
        "step_title": "تصديق سفارة",
        "step_description": "تصديق جميع المستندات من الغرفة التجارية بالمنشأ والسفارة المصرية المختصة.",
    },
    {
        "step_order": 4,
        "step_title": "ترجمة وتقديم",
        "step_description": "ترجمة المستندات ترجمة رسمية معتمدة وتقديم الملف للهيئة العامة للرقابة على الصادرات والواردات.",
    },
    {
        "step_order": 5,
        "step_title": "صدور القرار ورفع الـ PDF",
        "step_description": "صدور القرار بالقيد في سجل المصانع المؤهلة للقرار 43 ورفع صورة القرار الوزاري الرسمية.",
    },
]

WHITE_LIST_770_DEFAULT_STEPS = [
    {
        "step_order": 1,
        "step_title": "تحديد المصانع",
        "step_description": "حصر المصانع والشركات الموردة المستهدفة للإدراج في القائمة البيضاء طبقاً للائحة 770/2005.",
    },
    {
        "step_order": 2,
        "step_title": "شهادات ISO والمطابقة",
        "step_description": "استيفاء شهادات نظم إدارة الجودة ISO 9001/ISO 22000 وسجلات المطابقة والفحص المعملي.",
    },
    {
        "step_order": 3,
        "step_title": "تقديم إلكتروني وأصول",
        "step_description": "تقديم طلب الإدراج بالقائمة البيضاء عبر بوابة الهيئة وتسليم المستندات الأصلية المعتمدة.",
    },
    {
        "step_order": 4,
        "step_title": "قرار الفحص الظاهري ورفع PDF",
        "step_description": "صدور قرار الإدراج بالقائمة البيضاء لتيسير الفحص الظاهري وسحب عينات عشوائية ورفع القرار.",
    },
]


def generate_default_steps(
    db: Session, registration_id: int, reg_type: str
) -> List[CompanyRegistrationStep]:
    """
    Generates standard initial tracking steps for GOEIC registrations.
    - DECREE_43: 5 steps.
    - WHITE_LIST_770: 4 steps.
    """
    clean_type = reg_type.upper()
    if clean_type == GoeicRegistrationType.DECREE_43:
        template = DECREE_43_DEFAULT_STEPS
    elif clean_type == GoeicRegistrationType.WHITE_LIST_770:
        template = WHITE_LIST_770_DEFAULT_STEPS
    else:
        return []

    steps = [
        CompanyRegistrationStep(
            registration_id=registration_id,
            step_order=item["step_order"],
            step_title=item["step_title"],
            step_description=item["step_description"],
            is_completed=False,
        )
        for item in template
    ]
    return create_steps_batch(db, steps)


# ==================================================
# Dynamic Validity Calculation Engine
# ==================================================

def _fetch_company_certificates(db: Session, company_id: int) -> List[Dict[str, Any]]:
    """
    Retrieves all available certificate records for a company.
    Queries the dedicated CompanyCertifications table if present,
    and falls back to / augments from the ImportCompany master record.
    """
    certs: List[Dict[str, Any]] = []

    # 1. Dedicated CompanyCertifications / company_certificates table check
    for tbl_name in ("company_certifications", "company_certificates"):
        if tbl_name in Base.metadata.tables:
            table = Base.metadata.tables[tbl_name]
            try:
                rows = db.execute(table.select().where(table.c.company_id == company_id)).fetchall()
                for r in rows:
                    mapping = dict(r._mapping) if hasattr(r, "_mapping") else dict(r)
                    c_type = mapping.get("cert_type") or mapping.get("certificate_type") or mapping.get("type") or "CERT"
                    c_name = mapping.get("certificate_name") or mapping.get("name") or c_type
                    c_exp = mapping.get("expiry_date") or mapping.get("iso_expiry_date")
                    if c_exp:
                        certs.append({
                            "type": str(c_type).upper(),
                            "name": str(c_name),
                            "expiry_date": c_exp,
                        })
            except SQLAlchemyError as exc:
                logger.exception("Failed querying certificates from %s for company_id=%s: %s", tbl_name, company_id, exc)
                raise

    # 2. Extract from ImportCompany
    company = db.query(ImportCompany).filter(ImportCompany.company_id == company_id).first()
    if company:
        if getattr(company, "iso_expiry", None):
            certs.append({"type": "ISO", "name": "ISO Certificate", "expiry_date": company.iso_expiry})
        elif getattr(company, "iso_expiry_date", None):
            certs.append({"type": "ISO", "name": "ISO Certificate", "expiry_date": getattr(company, "iso_expiry_date")})

        if getattr(company, "iso_9001_expiry", None):
            certs.append({"type": "ISO_9001", "name": "ISO 9001", "expiry_date": company.iso_9001_expiry})

        if getattr(company, "wipo_expiry", None):
            certs.append({"type": "WIPO", "name": "WIPO Trademark", "expiry_date": company.wipo_expiry})

        if getattr(company, "euipo_expiry", None):
            certs.append({"type": "EUIPO", "name": "EUIPO Trademark", "expiry_date": company.euipo_expiry})

        if getattr(company, "global_brand_expiry", None):
            certs.append({"type": "GLOBAL_BRAND", "name": "Global Brand", "expiry_date": company.global_brand_expiry})

        if getattr(company, "decree_43_expiry", None):
            certs.append({"type": "DECREE_43", "name": "Decree 43 Certificate", "expiry_date": company.decree_43_expiry})

        if getattr(company, "white_list_expiry", None):
            certs.append({"type": "WHITE_LIST_770", "name": "White List Certificate", "expiry_date": company.white_list_expiry})

    return certs


def compute_registration_status(
    db: Session, company_id: int, registration_type: str
) -> Dict[str, Any]:
    """
    Computes dynamic registration validity:
    - DECREE_43:
        * Finds nearest expiry date among active certificates.
        * > 30 days -> ACTIVE
        * 0..30 days -> GRACE_PERIOD
        * < 0 days -> SUSPENDED_EXPIRED
    - WHITE_LIST_770:
        * Inspects iso_expiry_date.
        * > 60 days -> ACTIVE
        * 0..60 days -> GRACE_PERIOD
        * < 0 days -> SUSPENDED_EXPIRED
    """
    clean_type = registration_type.upper()
    today = date.today()
    certs = _fetch_company_certificates(db, company_id)

    # Check if a registration record already exists to honor NOT_REQUIRED / IN_PROGRESS states
    existing_reg = get_registration_by_type(db, company_id, clean_type)

    if clean_type == GoeicRegistrationType.DECREE_43:
        # Decree 43 considers all qualifying certificates (ISO, Trademarks, IAF/ILAC, etc.)
        valid_certs = [c for c in certs if c.get("expiry_date")]
        if not valid_certs:
            fallback_status = existing_reg.status if existing_reg else GoeicRegistrationStatus.NOT_REQUIRED
            return {
                "computed_status": fallback_status,
                "effective_expiry": None,
                "days_remaining": None,
                "blocking_cert": None,
            }

        # Find bottleneck (nearest expiry date)
        bottleneck = min(valid_certs, key=lambda c: c["expiry_date"])
        effective_expiry = bottleneck["expiry_date"]
        blocking_cert = bottleneck["name"]
        days_remaining = (effective_expiry - today).days

        if days_remaining > 30:
            computed_status = GoeicRegistrationStatus.ACTIVE
        elif 0 <= days_remaining <= 30:
            computed_status = GoeicRegistrationStatus.GRACE_PERIOD
        else:
            computed_status = GoeicRegistrationStatus.SUSPENDED_EXPIRED

        return {
            "computed_status": computed_status,
            "effective_expiry": effective_expiry,
            "days_remaining": days_remaining,
            "blocking_cert": blocking_cert,
        }

    elif clean_type == GoeicRegistrationType.WHITE_LIST_770:
        # White list focuses on ISO management systems (ISO 9001 / ISO 22000 / general ISO)
        iso_certs = [
            c for c in certs
            if c.get("expiry_date") and (
                "ISO" in c["type"].upper() or "ISO" in c["name"].upper()
            )
        ]

        if not iso_certs:
            fallback_status = existing_reg.status if existing_reg else GoeicRegistrationStatus.NOT_REQUIRED
            return {
                "computed_status": fallback_status,
                "effective_expiry": None,
                "days_remaining": None,
                "blocking_cert": None,
            }

        bottleneck = min(iso_certs, key=lambda c: c["expiry_date"])
        effective_expiry = bottleneck["expiry_date"]
        blocking_cert = bottleneck["name"]
        days_remaining = (effective_expiry - today).days

        if days_remaining > 60:
            computed_status = GoeicRegistrationStatus.ACTIVE
        elif 0 <= days_remaining <= 60:
            computed_status = GoeicRegistrationStatus.GRACE_PERIOD
        else:
            computed_status = GoeicRegistrationStatus.SUSPENDED_EXPIRED

        return {
            "computed_status": computed_status,
            "effective_expiry": effective_expiry,
            "days_remaining": days_remaining,
            "blocking_cert": blocking_cert,
        }

    fallback_status = existing_reg.status if existing_reg else GoeicRegistrationStatus.NOT_REQUIRED
    return {
        "computed_status": fallback_status,
        "effective_expiry": None,
        "days_remaining": None,
        "blocking_cert": None,
    }


# ==================================================
# On Decree PDF Uploaded Workflow
# ==================================================

def on_decree_pdf_uploaded(
    db: Session,
    registration_id: int,
    pdf_url: str,
    decree_no: Optional[str] = None,
    list_no: Optional[str] = None,
    uploaded_by: Optional[str] = None,
) -> CompanyGoeicRegistration:
    """
    Automated workflow when ministerial decree PDF is uploaded:
    1. Updates decree_pdf_url, decree_number, list_number, issue_date = date.today().
    2. Switches status to 'ACTIVE'.
    3. Auto-completes the final registration step in tracker.
    """
    registration = get_registration_by_id(db, registration_id)
    if not registration:
        raise ValueError(f"Registration with id {registration_id} not found.")

    registration.decree_pdf_url = pdf_url
    if decree_no:
        registration.decree_number = decree_no
    if list_no:
        registration.list_number = list_no
    registration.issue_date = date.today()
    registration.status = GoeicRegistrationStatus.ACTIVE
    if uploaded_by:
        registration.updated_by = uploaded_by

    # Complete last step
    last_step = get_last_step(db, registration_id)
    if last_step:
        last_step.is_completed = True
        last_step.completed_at = date.today()
        if uploaded_by:
            last_step.completed_by = uploaded_by
        if not last_step.document_url:
            last_step.document_url = pdf_url

    db.commit()
    db.refresh(registration)
    return registration


# ==================================================
# High-Level Services & Response Formatting
# ==================================================

def _format_registration_response(
    db: Session, registration: CompanyGoeicRegistration
) -> CompanyGoeicRegistrationResponse:
    """Calculates dynamic validity metrics and serializes registration response."""
    validity = compute_registration_status(
        db, registration.company_id, registration.registration_type
    )

    steps_db = get_steps_by_registration_id(db, registration.id)
    steps_resp = [
        CompanyRegistrationStepResponse.model_validate(s) for s in steps_db
    ]

    resp = CompanyGoeicRegistrationResponse.model_validate(registration)
    resp.steps = steps_resp
    resp.effective_expiry = validity["effective_expiry"]
    resp.days_remaining = validity["days_remaining"]
    resp.computed_status = validity["computed_status"]
    resp.blocking_cert = validity["blocking_cert"]
    return resp


def get_company_registrations_service(
    db: Session, company_id: int
) -> List[CompanyGoeicRegistrationResponse]:
    """Retrieves all registrations with dynamic validity metrics for a company."""
    validate_company_exists(db, company_id)
    registrations = get_registrations_by_company(db, company_id)
    return [_format_registration_response(db, r) for r in registrations]


def get_registration_by_type_service(
    db: Session, company_id: int, reg_type: str
) -> CompanyGoeicRegistrationResponse:
    """Retrieves a single registration by company ID and type."""
    validate_company_exists(db, company_id)
    registration = validate_registration_exists(db, company_id, reg_type)
    return _format_registration_response(db, registration)


def create_registration_service(
    db: Session,
    company_id: int,
    data: CompanyGoeicRegistrationCreate,
    user_name: Optional[str] = None,
) -> CompanyGoeicRegistrationResponse:
    """Creates a new registration and generates its default steps tracker."""
    validate_company_exists(db, company_id)
    clean_type = validate_registration_type(data.registration_type)
    validate_unique_registration(db, company_id, clean_type)

    registration = create_registration(
        db,
        company_id=company_id,
        reg_data=data,
        created_by=user_name,
    )

    if data.generate_steps:
        generate_default_steps(db, registration.id, clean_type)

    return _format_registration_response(db, registration)


def update_registration_service(
    db: Session,
    company_id: int,
    reg_type: str,
    data: CompanyGoeicRegistrationUpdate,
    user_name: Optional[str] = None,
) -> CompanyGoeicRegistrationResponse:
    """Updates registration metadata."""
    validate_company_exists(db, company_id)
    registration = validate_registration_exists(db, company_id, reg_type)
    updated = update_registration(db, registration, data, updated_by=user_name)
    return _format_registration_response(db, updated)


def get_registration_steps_service(
    db: Session, company_id: int, reg_type: str
) -> List[CompanyRegistrationStepResponse]:
    """Retrieves all tracker steps for a registration."""
    validate_company_exists(db, company_id)
    registration = validate_registration_exists(db, company_id, reg_type)
    steps = get_steps_by_registration_id(db, registration.id)
    return [CompanyRegistrationStepResponse.model_validate(s) for s in steps]


def update_registration_step_service(
    db: Session,
    company_id: int,
    reg_type: str,
    step_id: int,
    data: CompanyRegistrationStepUpdate,
    user_name: Optional[str] = None,
) -> CompanyRegistrationStepResponse:
    """Updates an individual step in the registration tracker."""
    validate_company_exists(db, company_id)
    registration = validate_registration_exists(db, company_id, reg_type)
    step = validate_step_exists(db, registration.id, step_id)
    updated = update_step(db, step, data, updated_by=user_name)
    return CompanyRegistrationStepResponse.model_validate(updated)


def upload_decree_pdf_service(
    db: Session,
    company_id: int,
    reg_type: str,
    data: UploadDecreePdfRequest,
    user_name: Optional[str] = None,
) -> CompanyGoeicRegistrationResponse:
    """Handles decree PDF upload, status auto-switch to ACTIVE, and final step completion."""
    validate_company_exists(db, company_id)
    registration = validate_registration_exists(db, company_id, reg_type)

    updated = on_decree_pdf_uploaded(
        db,
        registration_id=registration.id,
        pdf_url=data.decree_pdf_url,
        decree_no=data.decree_number,
        list_no=data.list_number,
        uploaded_by=user_name,
    )
    if data.issue_date:
        updated.issue_date = data.issue_date
        db.commit()
        db.refresh(updated)

    return _format_registration_response(db, updated)
