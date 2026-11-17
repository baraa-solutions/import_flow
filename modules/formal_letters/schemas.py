"""
Pydantic Schemas for AI Formal Letter Drafting (AI-DRAFT-014)
"""

from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field, ConfigDict


class FormalLetterGenerateRequest(BaseModel):
    import_file_id: int = Field(..., description="معرف ملف الاستيراد المرتبط")
    template_type: str = Field(
        ...,
        description="نوع الخطاب: demurrage_extension, bank_delegation, bank_form4, customs_broker_mandate, supplier_final_originals_request",
    )
    recipient_name: Optional[str] = Field(None, description="اسم الجهة أو التوكيل أو البنك المستلم")
    broker_name: Optional[str] = Field(None, description="اسم المخلص الجمركي المفوض")
    broker_license: Optional[str] = Field(None, description="رقم رخصة التخليص الجمركي")
    bank_name: Optional[str] = Field(None, description="اسم البنك")
    bank_branch: Optional[str] = Field(None, description="فرع البنك")
    extension_days: Optional[int] = Field(21, description="عدد أيام مهلة السماح المطلوبة")
    custom_notes: Optional[str] = Field(None, description="ملاحظات أو تعهدات إضافية تضاف لنص الخطاب")
    dispatch_deadline: Optional[str] = Field(None, description="الموعد النهائي لإرسال المستندات ورفعها")
    courier_address: Optional[str] = Field(None, description="عنوان تسليم الأصول الورقية للبريد السريع")
    courier_contact: Optional[str] = Field(None, description="اسم جهة أو مسؤول الاستلام للبريد السريع")
    courier_phone: Optional[str] = Field(None, description="هاتف التواصل لاستلام البريد السريع")
    pi_number: Optional[str] = Field(None, description="رقم الفاتورة المبدئية")
    include_arabic_copy: Optional[bool] = Field(True, description="تضمين نسخة عربية للتوثيق الداخلي")


class FormalLetterResponse(BaseModel):
    letter_id: Optional[int] = None
    letter_code: Optional[str] = None
    template_type: str
    letter_title_ar: str
    letter_body: str
    import_file_id: int
    import_file_code: str
    generated_at: str


class FormalLetterTemplateInfo(BaseModel):
    template_type: str
    title_ar: str
    title_en: str
    description_ar: str


class FormalLetterRecordResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    letter_id: int
    letter_code: str
    import_file_id: int
    template_type: str
    letter_title_ar: str
    recipient_name: Optional[str] = None
    letter_body: str
    notes: Optional[str] = None
    created_at: datetime
    created_by: str


class SupplierApprovedDocItem(BaseModel):
    document_type: str
    ref_number: Optional[str] = None
    status: str
    is_required: bool = True


class SupplierRequestStatusResponse(BaseModel):
    can_generate: bool
    approval_completed: bool
    approval_status: str
    approved_documents: List[Dict[str, Any]] = Field(default_factory=list)
    has_letter: bool = False
    letter_id: Optional[int] = None
    letter_code: Optional[str] = None
    letter_body: Optional[str] = None
    request_sent: bool = False
    sent_date: Optional[str] = None
    sent_method: Optional[str] = None
    due_date: Optional[str] = None
    recipient_email: Optional[str] = None
    supplier_responded: bool = False
    response_date: Optional[str] = None
    response_notes: Optional[str] = None
    email_subject: Optional[str] = None
    email_body: Optional[str] = None
    mailto_link: Optional[str] = None
    linked_task_id: Optional[int] = None
    linked_task_code: Optional[str] = None


class MarkSupplierRequestSentRequest(BaseModel):
    import_file_id: int = Field(..., description="معرف ملف الاستيراد المرتبط")
    letter_id: Optional[int] = Field(None, description="معرف الخطاب المسجل بالسجل")
    sent_date: Optional[str] = Field(None, description="تاريخ الإرسال YYYY-MM-DD")
    sent_method: Optional[str] = Field("Email", description="طريقة الإرسال: Email, Courier, CargoX, WhatsApp, Other")
    due_date: Optional[str] = Field(None, description="الموعد النهائي لمتابعة المستندات YYYY-MM-DD")
    recipient_email: Optional[str] = Field(None, description="البريد الإلكتروني للمورد المستلم")
    notes: Optional[str] = Field(None, description="ملاحظات الإرسال")
    supplier_responded: Optional[bool] = Field(False, description="هل استجاب المورد؟")
    response_date: Optional[str] = Field(None, description="تاريخ استجابة المورد YYYY-MM-DD")
    response_notes: Optional[str] = Field(None, description="ملاحظات رد المورد ورقم بوليصة الشحن AWB")

