"""
Pydantic Schemas for Pre-Shipment Inspection Requests (Step 7 / BP-016).
"""
from datetime import date, datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, Field


class InspectionProviderOption(BaseModel):
    provider_id: int
    partner_name: str
    partner_code: str
    inspection_accreditation_number: Optional[str] = None
    inspection_scope: Optional[str] = None
    contact_person: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None


class InspectionRequestPrefillResponse(BaseModel):
    import_file_id: int
    import_file_code: Optional[str] = None
    assessment_id: Optional[int] = None
    inspection_required: bool = False
    inspection_mandate_reason: Optional[str] = None
    supplier_id: Optional[int] = None
    supplier_name: Optional[str] = None
    factory_country: Optional[str] = None
    hs_code: Optional[str] = None
    product_summary: Optional[str] = None
    standard_specification: Optional[str] = None
    inspection_location: Optional[str] = None
    po_ids: List[int] = Field(default_factory=list)
    available_inspection_agencies: List[InspectionProviderOption] = Field(default_factory=list)


class InspectionRequestCreate(BaseModel):
    import_file_id: int = Field(..., description="معرف ملف الاستيراد المرتبط")
    inspection_body_id: int = Field(..., description="معرف شركة الفحص والتفتيش المعتمدة")
    po_id: Optional[int] = Field(None, description="معرف أمر الشراء الأساسي إن وجد")
    po_ids: Optional[List[int]] = Field(None, description="قائمة أوامر الشراء المشمولة بالفحص")
    assessment_id: Optional[int] = Field(None, description="معرف تقييم الاشتراطات الاستيرادية")
    requested_certificate_type: str = Field("COC", description="نوع الشهادة المطلوبة: COC, PSI, VOC, COA")
    standard_specification: Optional[str] = Field(None, description="المواصفة القياسية أو اللائحة الفنية المعتمدة")
    product_summary: Optional[str] = Field(None, description="وصف مشمول البضاعة والأصناف")
    hs_code: Optional[str] = Field(None, description="البند الجمركي المنسق")
    supplier_id: Optional[int] = Field(None, description="معرف المورد")
    supplier_name: Optional[str] = Field(None, description="اسم المورد الخارجي")
    factory_name: Optional[str] = Field(None, description="اسم المصنع المنتج")
    factory_address: Optional[str] = Field(None, description="عنوان المصنع")
    factory_country: Optional[str] = Field(None, description="بلد التفتيش والإنتاج")
    inspection_location: Optional[str] = Field(None, description="موقع الفحص والمعاينة")
    requested_inspection_date: Optional[date] = Field(None, description="تاريخ الفحص المطلوب")
    cargo_ready_date: Optional[date] = Field(None, description="تاريخ جاهزية البضاعة للتفتيش")
    expected_loading_date: Optional[date] = Field(None, description="تاريخ الشحن والتحميل المتوقع")
    contact_person_name: Optional[str] = Field(None, description="اسم مسؤول التنسيق في المصنع/الموقع")
    contact_person_phone: Optional[str] = Field(None, description="هاتف مسؤول التواصل")
    contact_person_email: Optional[str] = Field(None, description="البريد الإلكتروني لمسؤول التواصل")
    attachments: Optional[List[Dict[str, Any]]] = Field(None, description="المستندات المرفقة بطلب الفحص")
    notes: Optional[str] = Field(None, description="ملاحظات أو تعليمات خاصة لشركة الفحص")
    is_overridden: bool = Field(False, description="تجاوز استثنائي إذا كان الفحص غير إلزامي نظامياً")
    override_reason: Optional[str] = Field(None, description="سبب التجاوز الاستثنائي لطلب الفحص")


class InspectionRequestUpdate(BaseModel):
    inspection_body_id: Optional[int] = None
    requested_certificate_type: Optional[str] = None
    standard_specification: Optional[str] = None
    product_summary: Optional[str] = None
    hs_code: Optional[str] = None
    factory_name: Optional[str] = None
    factory_address: Optional[str] = None
    factory_country: Optional[str] = None
    inspection_location: Optional[str] = None
    requested_inspection_date: Optional[date] = None
    agreed_inspection_date: Optional[date] = None
    actual_inspection_date: Optional[date] = None
    reschedule_reason: Optional[str] = None
    cargo_ready_date: Optional[date] = None
    expected_loading_date: Optional[date] = None
    contact_person_name: Optional[str] = None
    contact_person_phone: Optional[str] = None
    contact_person_email: Optional[str] = None
    attachments: Optional[List[Dict[str, Any]]] = None
    notes: Optional[str] = None
    is_overridden: Optional[bool] = None
    override_reason: Optional[str] = None
    version: Optional[int] = Field(None, ge=1)


class InspectionRequestStatusUpdate(BaseModel):
    status: str = Field(..., description="الحالة المستهدفة لطلب الفحص")
    scheduled_inspection_date: Optional[date] = Field(None, description="تاريخ الفحص المجدول من شركة المعاينة")
    actual_inspection_date: Optional[date] = Field(None, description="تاريخ إتمام المعاينة الفعلية")
    certificate_number: Optional[str] = Field(None, description="رقم شهادة الفحص الصادرة")
    certificate_issue_date: Optional[date] = Field(None, description="تاريخ إصدار الشهادة")
    certificate_expiry_date: Optional[date] = Field(None, description="تاريخ انتهاء صلاحية الشهادة")
    notes: Optional[str] = Field(None, description="ملاحظات توثيقية لتغيير الحالة")
    version: Optional[int] = Field(None, ge=1)


class InspectionRequestSendPayload(BaseModel):
    sending_method: str = Field("Email", description="طريقة الإرسال: Email, Portal, Manual")
    sent_notes: Optional[str] = Field(None, description="ملاحظات الإرسال أو رقم التتبع")
    sent_date: Optional[datetime] = Field(None, description="تاريخ ووقت الإرسال")
    version: Optional[int] = Field(None, ge=1)


class InspectionRequestResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    request_id: int
    request_code: str
    import_file_id: int
    import_file_code: Optional[str] = None
    po_id: Optional[int] = None
    po_ids: Optional[List[int]] = None
    assessment_id: Optional[int] = None
    inspection_body_id: Optional[int] = None
    inspection_body_name: Optional[str] = None
    inspection_body_code: Optional[str] = None
    inspection_scope: Optional[str] = None
    accreditation_number: Optional[str] = None
    product_summary: Optional[str] = None
    hs_code: Optional[str] = None
    supplier_id: Optional[int] = None
    supplier_name: Optional[str] = None
    factory_name: Optional[str] = None
    factory_address: Optional[str] = None
    factory_country: Optional[str] = None
    inspection_location: Optional[str] = None
    requested_inspection_date: Optional[date] = None
    cargo_ready_date: Optional[date] = None
    expected_loading_date: Optional[date] = None
    standard_specification: Optional[str] = None
    requested_certificate_type: str
    contact_person_name: Optional[str] = None
    contact_person_phone: Optional[str] = None
    contact_person_email: Optional[str] = None
    attachments: Optional[List[Dict[str, Any]]] = None
    notes: Optional[str] = None
    status: str
    request_date: date
    sent_date: Optional[datetime] = None
    acceptance_date: Optional[datetime] = None
    scheduled_inspection_date: Optional[date] = None
    agreed_inspection_date: Optional[date] = None
    actual_inspection_date: Optional[date] = None
    reschedule_reason: Optional[str] = None
    reschedule_count: int = 0
    auto_created: bool = False
    certificate_issue_date: Optional[date] = None
    certificate_expiry_date: Optional[date] = None
    certificate_number: Optional[str] = None
    sending_method: Optional[str] = None
    sent_by: Optional[str] = None
    sent_notes: Optional[str] = None
    is_overridden: bool
    override_reason: Optional[str] = None
    is_active: bool
    version: int = 1
    created_at: datetime
    updated_at: datetime
    created_by: str
    updated_by: str


class InspectionRequestSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    request_id: int
    request_code: str
    import_file_id: int
    import_file_code: Optional[str] = None
    inspection_body_name: Optional[str] = None
    requested_certificate_type: str
    status: str
    request_date: date
    scheduled_inspection_date: Optional[date] = None
    agreed_inspection_date: Optional[date] = None
    actual_inspection_date: Optional[date] = None
    reschedule_reason: Optional[str] = None
    reschedule_count: int = 0
    auto_created: bool = False
    certificate_number: Optional[str] = None
    certificate_issue_date: Optional[date] = None
    certificate_expiry_date: Optional[date] = None


class InspectionReschedulePayload(BaseModel):
    agreed_inspection_date: date = Field(..., description="الموعد الجديد المتفق عليه للفحص")
    reschedule_reason: Optional[str] = Field(None, description="سبب إعادة الجدولة (إلزامي)")
    version: Optional[int] = Field(None, ge=1)


class InspectionActualDatePayload(BaseModel):
    actual_inspection_date: date = Field(..., description="تاريخ الفحص الفعلي (لا يمكن أن يكون في المستقبل)")
    notes: Optional[str] = Field(None, description="ملاحظات اختيارية")
    version: Optional[int] = Field(None, ge=1)


class InspectionAutoEvaluateResponse(BaseModel):
    import_file_id: int
    pos_evaluated: int
    invoices_evaluated: int
    lines_evaluated: int
    counts: Dict[str, int] = Field(default_factory=dict)
    auto_draft_request_ids: List[int] = Field(default_factory=list)


class InspectionReadinessResponse(BaseModel):
    import_file_id: int
    import_file_code: Optional[str] = None
    inspection_required: bool
    readiness_status: str  # 'READY', 'WARNING', 'BLOCKED', 'NOT_REQUIRED'
    request_exists: bool
    request_code: Optional[str] = None
    request_status: Optional[str] = None
    inspection_body_name: Optional[str] = None
    certificate_number: Optional[str] = None
    certificate_expiry_date: Optional[date] = None
    is_certificate_expired: bool = False
    days_to_expiry: Optional[int] = None
    blocking_reasons: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
