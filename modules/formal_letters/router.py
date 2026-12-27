"""
FastAPI Router for AI Formal Letter Drafting (AI-DRAFT-014)
"""

from typing import List
from fastapi import APIRouter, Depends, status
from modules.auth.permissions import require_any_permission, require_permission
from modules.auth.router import get_current_user
from sqlalchemy.orm import Session
from database.database import get_db

from .schemas import (
    FormalLetterGenerateRequest,
    FormalLetterResponse,
    FormalLetterTemplateInfo,
    FormalLetterRecordResponse,
    SupplierRequestStatusResponse,
    MarkSupplierRequestSentRequest,
)
from .service import (
    get_available_templates_service,
    generate_formal_letter_service,
    get_file_letter_history_service,
    get_supplier_request_status_service,
    mark_supplier_request_sent_service,
)

router = APIRouter(prefix="/api/v1/formal-letters", tags=["Formal Letter Drafting (AI-DRAFT-014)"], dependencies=[Depends(get_current_user)])


@router.get(
    "/templates",
    response_model=List[FormalLetterTemplateInfo],
    summary="جلب قائمة قوالب الخطابات الرسمية المتاحة ومواصفاتها",
    dependencies=[Depends(require_any_permission("import_documentation.view", "bank_form4.view"))],
)
def get_letter_templates_endpoint():
    return get_available_templates_service()


@router.post(
    "/generate",
    response_model=FormalLetterResponse,
    status_code=status.HTTP_201_CREATED,
    summary="توليد وميكنة خطاب رسمي معتمد ببيانات الشحنة وحفظه بالسجل",
    dependencies=[Depends(require_any_permission("import_documentation.upload", "import_documentation.approve", "bank_form4.manage"))],
)
def generate_formal_letter_endpoint(req: FormalLetterGenerateRequest, db: Session = Depends(get_db)):
    return generate_formal_letter_service(db, req)


@router.get(
    "/history/{import_file_id}",
    response_model=List[FormalLetterRecordResponse],
    summary="جلب سجل الخطابات الرسمية الصادرة والمولدة لملف شحنة محدد",
    dependencies=[Depends(require_any_permission("import_documentation.view", "bank_form4.view"))],
)
def get_letter_history_endpoint(import_file_id: int, db: Session = Depends(get_db)):
    return get_file_letter_history_service(db, import_file_id)


@router.get(
    "/supplier-request-status/{import_file_id}",
    response_model=SupplierRequestStatusResponse,
    summary="التحقق من حالة وجاهزية طلب أصول المستندات من المورد وحالة الربط بـ CargoX",
    dependencies=[Depends(require_permission("import_documentation.view"))],
)
def get_supplier_request_status_endpoint(import_file_id: int, db: Session = Depends(get_db)):
    return get_supplier_request_status_service(db, import_file_id)


@router.post(
    "/mark-supplier-request-sent",
    response_model=SupplierRequestStatusResponse,
    summary="تسجيل إرسال طلب الأصول للمورد وتحديث المهمة الذكية وسجل التحصيل",
    dependencies=[Depends(require_permission("import_documentation.upload"))],
)
def mark_supplier_request_sent_endpoint(
    req: MarkSupplierRequestSentRequest,
    db: Session = Depends(get_db),
    user: str = Depends(get_current_user),
):
    actor = getattr(user, "username", str(user)) if user else "System"
    return mark_supplier_request_sent_service(db, req, user=actor)
