"""
Service for AI Formal Letter Drafting (AI-DRAFT-014)
"""

import json
import urllib.parse
from datetime import datetime, date, timedelta, timezone
from typing import Dict, Any, List, Optional
from sqlalchemy import or_
from sqlalchemy.orm import Session
from fastapi import HTTPException, status

from .schemas import (
    FormalLetterGenerateRequest,
    FormalLetterResponse,
    FormalLetterTemplateInfo,
    FormalLetterRecordResponse,
    SupplierRequestStatusResponse,
    MarkSupplierRequestSentRequest,
)
from .templates import (
    TEMPLATE_METADATA,
    DEMURRAGE_EXTENSION_TEMPLATE,
    BANK_DELEGATION_TEMPLATE,
    BANK_FORM4_APPLICATION_TEMPLATE,
    CUSTOMS_BROKER_MANDATE_TEMPLATE,
    SUPPLIER_FINAL_ORIGINALS_REQUEST_TEMPLATE,
    INSPECTION_REQUEST_TEMPLATE,
)
from .validators import validate_formal_letter_request
from .model import FormalLetterRecord
from . import repository

from modules.import_files.model import ImportFile
from modules.import_companies.model import ImportCompany
from modules.suppliers.model import Supplier
from modules.external_service_providers.model import ExternalServiceProvider
from modules.freight_booking.model import ShipmentBooking
from modules.import_documentation.model import (
    CustomsDeclarationDraft,
    DraftBLReviewSession,
    AcidRegistrationSession,
)
from modules.docs_customs_approval.model import (
    DocsCustomsApprovalSession,
    CustomsDocumentApproval,
)
from modules.purchase_orders.model import PurchaseOrder
from modules.smart_tasks.model import SmartTask
from modules.original_documents_collection.model import OriginalDocumentsCollectionSession
from modules.common.sequence_generator import next_yearly_code


def get_available_templates_service() -> List[FormalLetterTemplateInfo]:
    return [FormalLetterTemplateInfo(**meta) for meta in TEMPLATE_METADATA]


def generate_formal_letter_service(
    db: Session, req: FormalLetterGenerateRequest, user: str = "System"
) -> FormalLetterResponse:
    validate_formal_letter_request(req.import_file_id, req.template_type, req.extension_days or 21)

    # 1. Fetch Import File
    import_file = (
        db.query(ImportFile)
        .filter(ImportFile.import_file_id == req.import_file_id, ImportFile.is_active == True)
        .first()
    )
    if not import_file:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"ملف الاستيراد رقم [{req.import_file_id}] غير موجود.",
        )

    # 2. Fetch linked Company & Supplier
    company = None
    if import_file.company_id:
        company = (
            db.query(ImportCompany)
            .filter(ImportCompany.company_id == import_file.company_id)
            .first()
        )

    supplier = None
    if import_file.supplier_id:
        supplier = (
            db.query(Supplier)
            .filter(Supplier.supplier_id == import_file.supplier_id)
            .first()
        )

    # 3. Fetch linked Booking
    booking = (
        db.query(ShipmentBooking)
        .filter(ShipmentBooking.import_file_id == import_file.import_file_id)
        .first()
    )

    # 4. Fetch linked Customs Declaration or Draft BL for B/L Number
    bl_number = None
    decl = (
        db.query(CustomsDeclarationDraft)
        .filter(CustomsDeclarationDraft.import_file_id == import_file.import_file_id)
        .first()
    )
    if decl and decl.bl_number:
        bl_number = decl.bl_number
    else:
        bl_review = (
            db.query(DraftBLReviewSession)
            .filter(DraftBLReviewSession.import_file_id == import_file.import_file_id)
            .first()
        )
        if bl_review and bl_review.draft_bl_number:
            bl_number = bl_review.draft_bl_number

    if not bl_number:
        bl_number = "بموجب إذن الشحن"

    # 5. Fetch linked Broker Provider if exists
    broker_provider = None
    if import_file.broker_id:
        broker_provider = (
            db.query(ExternalServiceProvider)
            .filter(ExternalServiceProvider.provider_id == import_file.broker_id)
            .first()
        )

    # Extract clean parameters
    today_str = date.today().strftime("%Y/%m/%d")
    company_name = (company.importer_name if company else None) or import_file.company_name or "الشركة المستوردة"
    commercial_registry = (company.registration_number if company else None) or "سجل تجاري استيرادي"
    tax_id = (company.vat_id if company else None) or (company.importer_id if company else None) or "بطاقة ضريبية معتمدة"
    company_address = (company.address if company else None) or "جمهورية مصر العربية"
    importer_customs_id = (company.importer_id if company else None) or "مسجل بالمنظومة"
    acid_number = import_file.acid_number or (decl.acid_number if decl else None) or "قيد الاستخراج"
    vessel_name = (booking.vessel_name if booking else None) or "السفينة الناقلة"
    voyage_number = (booking.voyage_number if booking else None) or "الرحلة الحالية"
    po_number_clean = (
        import_file.po_number
        or ("PO-PENDING" if req.template_type == "supplier_final_originals_request" else "أمر الشراء المعتمد")
    )
    supplier_name = (supplier.company_name if supplier else None) or import_file.supplier_name or "المورد الأجنبي"
    total_amount = f"{import_file.estimated_cost:,.2f}" if import_file.estimated_cost else "حسب الفاتورة التجارية"
    currency_code = import_file.estimated_cost_currency or "USD"
    port_of_discharge = import_file.port_of_discharge or "ميناء الإسكندرية / الدخيلة"

    # Default recipient and bank names
    recipient_name = req.recipient_name or (booking.shipping_line_name if booking else None) or "التوكيل الملاحي المختص"
    bank_name = req.bank_name or "البنك التجاري المعتمد"
    bank_branch = req.bank_branch or "الفرع الرئيسي"
    broker_name = (
        req.broker_name
        or (broker_provider.partner_name if broker_provider else None)
        or import_file.broker_name
        or "المكتب المعتمد للتخليص"
    )
    broker_license = (
        req.broker_license
        or (broker_provider.clearance_license_number if broker_provider else None)
        or "ترخيص مصلحة الجمارك"
    )
    broker_office_name = (
        (broker_provider.partner_name if broker_provider else None)
        or import_file.broker_name
        or "مكتب التخليص الجمركي"
    )

    # Fetch linked DocsCustomsApprovalSession, AcidRegistrationSession, and PurchaseOrder
    customs_session = (
        db.query(DocsCustomsApprovalSession)
        .filter(
            DocsCustomsApprovalSession.import_file_id == import_file.import_file_id,
            DocsCustomsApprovalSession.is_active == True,
        )
        .order_by(DocsCustomsApprovalSession.session_id.desc())
        .first()
    )

    acid_session = (
        db.query(AcidRegistrationSession)
        .filter(
            AcidRegistrationSession.import_file_id == import_file.import_file_id,
            AcidRegistrationSession.is_active == True,
        )
        .order_by(AcidRegistrationSession.acid_id.desc())
        .first()
    )

    po_record = None
    first_po_id = None
    if hasattr(import_file, "po_ids") and import_file.po_ids and isinstance(import_file.po_ids, list) and len(import_file.po_ids) > 0:
        first_po_id = import_file.po_ids[0]
    elif hasattr(import_file, "po_id"):
        first_po_id = getattr(import_file, "po_id")
    if first_po_id:
        po_record = db.query(PurchaseOrder).filter(PurchaseOrder.po_id == first_po_id).first()
    elif getattr(import_file, "po_number", None):
        po_record = db.query(PurchaseOrder).filter(PurchaseOrder.po_number == import_file.po_number).first()

    pi_number = (
        req.pi_number
        or import_file.pi_number
        or (po_record.proforma_invoice_number if po_record else None)
        or "PI-PENDING"
    )
    acid_number_clean = (
        import_file.acid_number
        or (acid_session.acid_number if acid_session else None)
        or (decl.acid_number if decl else None)
        or "PENDING / AWAITING ISSUANCE"
    )
    supplier_contact = (supplier.contact_person if supplier else None) or "Export Operations Manager"
    supplier_email = (supplier.email if supplier else None) or "export@supplier.com"
    supplier_country = (supplier.foreign_exporter_country if supplier else None) or "Exporter Origin"
    importer_cargox_id = (
        (acid_session.cargox_id if acid_session and acid_session.cargox_id else None)
        or (f"EG-{company.vat_id or company.importer_id}" if company and (company.vat_id or company.importer_id) else None)
        or "EG-CARGOX-REGISTERED"
    )
    courier_delivery_address = (
        req.courier_address
        or (company.address if company else None)
        or "Plot 42, 2nd Industrial Zone, 6th of October City, Giza, Egypt"
    )
    courier_contact_person = req.courier_contact or "Import Logistics & Customs Documentation Dept."
    courier_phone = (
        req.courier_phone
        or (company.phone if company else None)
        or (company.mobile if company else None)
        or "+20 2 38200000"
    )
    dispatch_deadline = req.dispatch_deadline or (date.today() + timedelta(days=7)).strftime("%Y-%m-%d")

    # Build Approved Documents List reflecting what was actually approved
    approved_docs_en_lines = []
    approved_docs_ar_lines = []
    if customs_session:
        inv_ref = customs_session.final_invoice_ref or "Approved Draft"
        inv_st = customs_session.final_invoice_status or "Approved"
        approved_docs_en_lines.append(f"  * Commercial Invoice [Ref: {inv_ref}] (Status: {inv_st})")
        approved_docs_ar_lines.append(f"  • الفاتورة التجارية النهائية [رقم: {inv_ref}] (الحالة: {inv_st})")

        pl_ref = customs_session.final_pl_ref or "Approved Draft"
        pl_st = customs_session.final_pl_status or "Approved"
        approved_docs_en_lines.append(f"  * Detailed Packing List [Ref: {pl_ref}] (Status: {pl_st})")
        approved_docs_ar_lines.append(f"  • بيان العبوة التفصيلي [رقم: {pl_ref}] (الحالة: {pl_st})")

        bl_ref = customs_session.draft_bl_ref or bl_number or "Original B/L"
        bl_st = customs_session.draft_bl_status or "Approved"
        approved_docs_en_lines.append(f"  * Bill of Lading (B/L) [Ref: {bl_ref}] (Status: {bl_st})")
        approved_docs_ar_lines.append(f"  • بوليصة الشحن البحرية/الجوية الأصلية [رقم: {bl_ref}] (الحالة: {bl_st})")

        coo_ref = customs_session.coo_ref or "Approved Draft"
        coo_st = customs_session.coo_status or "Approved"
        approved_docs_en_lines.append(f"  * Certificate of Origin (COO / EUR.1) [Ref: {coo_ref}] (Status: {coo_st})")
        approved_docs_ar_lines.append(f"  • شهادة المنشأ الأصلية / EUR.1 [رقم: {coo_ref}] (الحالة: {coo_st})")

        coc_ref = customs_session.coc_ref
        coc_st = customs_session.coc_status or ""
        if coc_ref or (coc_st and "waived" not in coc_st.lower() and "not required" not in coc_st.lower()):
            approved_docs_en_lines.append(f"  * Inspection / Conformity Certificate [Ref: {coc_ref or 'Verified'}] (Status: {coc_st or 'Approved'})")
            approved_docs_ar_lines.append(f"  • شهادة الفحص والمطابقة النوعية [رقم: {coc_ref or 'معتمدة'}] (الحالة: {coc_st or 'معتمد'})")
    else:
        # Check individual CustomsDocumentApproval items
        active_approvals = (
            db.query(CustomsDocumentApproval)
            .filter(
                CustomsDocumentApproval.import_file_id == import_file.import_file_id,
                CustomsDocumentApproval.is_active == True,
            )
            .all()
        )
        if active_approvals:
            for item in active_approvals:
                ref_txt = item.document_reference_no or "Approved Draft"
                st_txt = item.overall_status or item.customs_status or "Approved"
                approved_docs_en_lines.append(f"  * {item.document_type} [Ref: {ref_txt}] (Status: {st_txt})")
                approved_docs_ar_lines.append(f"  • {item.document_type} [رقم: {ref_txt}] (الحالة: {st_txt})")
        else:
            approved_docs_en_lines = [
                f"  * Commercial Invoice [Ref: {import_file.po_number or 'Draft'}] (Status: Required)",
                f"  * Detailed Packing List (Status: Required)",
                f"  * Original Bill of Lading (B/L) [Ref: {bl_number}] (Status: Required)",
                f"  * Certificate of Origin (COO / EUR.1) (Status: Required)",
            ]
            approved_docs_ar_lines = [
                f"  • الفاتورة التجارية [رقم: {import_file.po_number or 'مسودة'}] (الحالة: مطلوبة)",
                f"  • بيان العبوة التفصيلي (الحالة: مطلوب)",
                f"  • بوليصة الشحن الأصلية [رقم: {bl_number}] (الحالة: مطلوبة)",
                f"  • شهادة المنشأ الأصلية / EUR.1 (الحالة: مطلوبة)",
            ]

    approved_documents_list_en = "\n".join(approved_docs_en_lines)
    approved_documents_list_ar = "\n".join(approved_docs_ar_lines)

    if req.include_arabic_copy is not False:
        arabic_bilingual_section = f"""=======================================================
--- النسخة العربية للسجلات والتوثيق الداخلي والمراجعة الجمركية ---
=======================================================
التاريخ: {today_str}

السادة / {supplier_name} المحترمون
تحية طيبة وبعد،،،

الموضوع: طلب إرسال أصول المستندات النهائية والرفع على منصة كارجو إكس (CargoX)
ملف الاستيراد: {import_file.import_file_code} | أمر الشراء: {po_number_clean} | الفاتورة المبدئية: {pi_number}
رقم القيد الجمركي المبدئي (ACID): {acid_number_clean} | ميناء الوصول: {port_of_discharge}

نحيطكم علماً بأنه قد تم فحص واعتماد مسودات المستندات الجمركية والتجارية الخاصة بالشحنة المشار إليها بعاليه من قِبل إدارة الاستيراد والمكتب المعتمد للتخليص الجمركي بمصر.

يرجى التكرم بسرعة اتخاذ الإجراءات التالية:
1. رفع المستندات المعتمدة نهائياً على منظومة CargoX وربطها برقم ACID [{acid_number_clean}] طرف حساب شركتنا: {company_name} (رقم ضريبي: {tax_id}).
2. إرسال أصول المستندات الورقية المختومة بالبريد السريع الدولي إلى العنوان: {courier_delivery_address} في موعد أقصاه [{dispatch_deadline}]، وموافاتنا برقم بوليصة الشحن الجوي (AWB).
3. نؤكد على ضرورة التطابق التام بين الأصول الورقية والمرفوعة إلكترونياً مع المسودات المعتمدة دون أي تغيير في البنود أو الأوزان أو الأسعار تفادياً لغرامات مصلحة الجمارك المصرية.

المستندات المعتمدة المطلوب إرسالها:
{approved_documents_list_ar}

شاكرين حسن تعاونكم الدائم،،،
شركة / {company_name}
إدارة العمليات والتجارة الخارجية
"""
    else:
        arabic_bilingual_section = ""

    custom_notes_section = ""
    if req.custom_notes and req.custom_notes.strip():
        custom_notes_section = f"Additional Instructions & Notes:\n{req.custom_notes.strip()}\n\n"

    params = {
        "current_date": today_str,
        "company_name": company_name,
        "commercial_registry": commercial_registry,
        "tax_id": tax_id,
        "company_address": company_address,
        "importer_customs_id": importer_customs_id,
        "bl_number": bl_number,
        "acid_number": acid_number_clean,
        "vessel_name": vessel_name,
        "voyage_number": voyage_number,
        "po_number": po_number_clean,
        "supplier_name": supplier_name,
        "total_amount": total_amount,
        "currency_code": currency_code,
        "port_of_discharge": port_of_discharge,
        "recipient_name": recipient_name,
        "bank_name": bank_name,
        "bank_branch": bank_branch,
        "bank_account_no": "حساب الشركة الجاري طرفكم",
        "delegate_name": broker_name,
        "delegate_national_id": "الثابت ببطاقة الرقم القومي ورخصة التخليص",
        "broker_name": broker_name,
        "broker_license": broker_license,
        "broker_office_name": broker_office_name,
        "payment_method": "اعتماد مستندي / تحصيل مستندي (CAD)",
        "documentary_collection_ref": "إشعار التحصيل البنكي للشحنة",
        "extension_days": req.extension_days or 21,
        "custom_notes_section": custom_notes_section,
        "supplier_contact_person": supplier_contact,
        "supplier_email": supplier_email,
        "supplier_country": supplier_country,
        "import_file_code": import_file.import_file_code,
        "pi_number": pi_number,
        "importer_cargox_id": importer_cargox_id,
        "courier_delivery_address": courier_delivery_address,
        "courier_contact_person": courier_contact_person,
        "courier_phone": courier_phone,
        "dispatch_deadline": dispatch_deadline,
        "approved_documents_list": approved_documents_list_en,
        "arabic_bilingual_section": arabic_bilingual_section,
        "goods_description": getattr(import_file, "goods_nature", None) or getattr(import_file, "item_description", None) or "مشمول البضاعة الواردة",
        "standard_specification": "المواصفة القياسية المصرية ES والمعايير المعتمدة بالهيئة العامة للرقابة على الصادرات والواردات (GOEIC)",
        "inspection_location": supplier_country or "موقع المصنع / المستودع المعتمد للتجهيز",
        "requested_inspection_date": "فور الجاهزية ووفقاً للجدول الميداني لمهندسي الفحص",
    }

    # Select template
    if req.template_type == "demurrage_extension":
        letter_title = "خطاب طلب مد فترة سماح غرامات التأخير للتوكيل الملاحي"
        body = DEMURRAGE_EXTENSION_TEMPLATE.format(**params)
    elif req.template_type == "bank_delegation":
        letter_title = "خطاب تفويض بنكي معتمد لاستلام بوالص الشحن والمستندات الأصلية"
        body = BANK_DELEGATION_TEMPLATE.format(**params)
    elif req.template_type == "bank_form4":
        letter_title = "طلب استخراج نموذج (4) جمركي لفتح اعتماد أو سداد مستندي"
        body = BANK_FORM4_APPLICATION_TEMPLATE.format(**params)
    elif req.template_type == "customs_broker_mandate":
        letter_title = "خطاب تفويض وتوكيل مخلص جمركي رسمي مع التعهدات القانونية"
        body = CUSTOMS_BROKER_MANDATE_TEMPLATE.format(**params)
    elif req.template_type == "supplier_final_originals_request":
        letter_title = "طلب إرسال أصول المستندات النهائية والرفع على منظومة كارجو إكس"
        body = SUPPLIER_FINAL_ORIGINALS_REQUEST_TEMPLATE.format(**params)
    elif req.template_type == "inspection_request":
        letter_title = "خطاب طلب فحص ومعاينة ما قبل الشحن وإصدار شهادة المطابقة (COC / PSI)"
        body = INSPECTION_REQUEST_TEMPLATE.format(**params)
    elif req.template_type == "supplier_coo_request":
        from modules.import_documentation.coo_request_task import render_coo_supplier_request_letter
        letter_title = "طلب إصدار شهادة المنشأ من المورد بناءً على مسودة البوليصة المعتمدة"
        rendered = render_coo_supplier_request_letter(
            db,
            req.import_file_id,
            custom_notes=req.custom_notes,
            include_arabic_copy=getattr(req, "include_arabic_copy", True) is not False,
        )
        body = rendered["letter_body"]
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="نوع القالب غير معروف.",
        )

    # Save to history
    record = repository.create_letter_record(
        db,
        {
            "import_file_id": import_file.import_file_id,
            "template_type": req.template_type,
            "letter_title_ar": letter_title,
            "recipient_name": recipient_name,
            "letter_body": body,
            "notes": req.custom_notes,
        },
        user=user,
    )

    return FormalLetterResponse(
        letter_id=record.letter_id,
        letter_code=record.letter_code,
        template_type=req.template_type,
        letter_title_ar=letter_title,
        letter_body=body,
        import_file_id=import_file.import_file_id,
        import_file_code=import_file.import_file_code,
        generated_at=record.created_at.strftime("%Y-%m-%d %H:%M"),
    )


def get_file_letter_history_service(db: Session, import_file_id: int) -> List[FormalLetterRecordResponse]:
    records = repository.get_letters_by_file(db, import_file_id)
    return [FormalLetterRecordResponse.model_validate(r) for r in records]


def get_supplier_request_status_service(db: Session, import_file_id: int) -> SupplierRequestStatusResponse:
    import_file = (
        db.query(ImportFile)
        .filter(ImportFile.import_file_id == import_file_id, ImportFile.is_active == True)
        .first()
    )
    if not import_file:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"ملف الاستيراد رقم [{import_file_id}] غير موجود.",
        )

    # 1. Check DocsCustomsApprovalSession status
    session = (
        db.query(DocsCustomsApprovalSession)
        .filter(
            DocsCustomsApprovalSession.import_file_id == import_file_id,
            DocsCustomsApprovalSession.is_active == True,
        )
        .order_by(DocsCustomsApprovalSession.session_id.desc())
        .first()
    )

    approval_completed = False
    approval_status = "NOT_STARTED"
    approved_documents: List[Dict[str, Any]] = []

    if session:
        approval_status = session.overall_status or "DRAFT"
        if session.overall_status in ["APPROVED", "CONDITIONALLY_APPROVED"] and not session.is_draft:
            approval_completed = True

        approved_documents.append({
            "document_type": "Commercial Invoice",
            "ref_number": session.final_invoice_ref,
            "status": session.final_invoice_status or "Approved",
            "is_required": True,
        })
        approved_documents.append({
            "document_type": "Packing List",
            "ref_number": session.final_pl_ref,
            "status": session.final_pl_status or "Approved",
            "is_required": True,
        })
        approved_documents.append({
            "document_type": "Bill of Lading",
            "ref_number": session.draft_bl_ref,
            "status": session.draft_bl_status or "Approved",
            "is_required": True,
        })
        approved_documents.append({
            "document_type": "Certificate of Origin",
            "ref_number": session.coo_ref,
            "status": session.coo_status or "Approved",
            "is_required": True,
        })
        coc_st = session.coc_status or ""
        coc_req = bool(session.coc_ref or ("waived" not in coc_st.lower() and "not required" not in coc_st.lower()))
        approved_documents.append({
            "document_type": "Inspection Certificate",
            "ref_number": session.coc_ref,
            "status": session.coc_status or "Waived / Not Required",
            "is_required": coc_req,
        })
    else:
        # Check individual CustomsDocumentApproval items
        active_items = (
            db.query(CustomsDocumentApproval)
            .filter(
                CustomsDocumentApproval.import_file_id == import_file_id,
                CustomsDocumentApproval.is_active == True,
            )
            .all()
        )
        if active_items:
            all_approved = all(
                a.commercial_status == "Approved" and a.customs_status in ["Approved", "Conditionally Approved"]
                for a in active_items
            )
            if all_approved:
                approval_completed = True
                approval_status = "APPROVED"
            else:
                approval_status = "IN_REVIEW"

            for a in active_items:
                approved_documents.append({
                    "document_type": a.document_type,
                    "ref_number": a.document_reference_no,
                    "status": a.overall_status or a.customs_status,
                    "is_required": True,
                })

    can_generate = approval_completed

    # 2. Check existing FormalLetterRecord
    letter_rec = (
        db.query(FormalLetterRecord)
        .filter(
            FormalLetterRecord.import_file_id == import_file_id,
            FormalLetterRecord.template_type == "supplier_final_originals_request",
            FormalLetterRecord.is_active == True,
        )
        .order_by(FormalLetterRecord.letter_id.desc())
        .first()
    )

    has_letter = letter_rec is not None
    letter_id = letter_rec.letter_id if letter_rec else None
    letter_code = letter_rec.letter_code if letter_rec else None
    letter_body = letter_rec.letter_body if letter_rec else None

    # Parse tracking meta
    request_sent = False
    sent_date = None
    sent_method = None
    due_date = None
    recipient_email = None
    supplier_responded = False
    response_date = None
    response_notes = None

    if letter_rec and letter_rec.notes:
        try:
            meta = json.loads(letter_rec.notes)
            if isinstance(meta, dict):
                request_sent = bool(meta.get("request_sent", False))
                sent_date = meta.get("sent_date")
                sent_method = meta.get("sent_method")
                due_date = meta.get("due_date")
                recipient_email = meta.get("recipient_email")
                supplier_responded = bool(meta.get("supplier_responded", False))
                response_date = meta.get("response_date")
                response_notes = meta.get("response_notes")
        except Exception:
            pass

    # 3. Check linked SmartTask
    linked_task = (
        db.query(SmartTask)
        .filter(
            SmartTask.import_file_id == import_file_id,
            SmartTask.is_active == True,
            or_(
                SmartTask.task_type.in_(["ORIGINAL_DOCS_RECEIPT", "ORIGINAL_DOCS", "SH-04"]),
                SmartTask.step_code.in_(["STEP_10", "STEP_11"]),
                SmartTask.title.ilike("%original%"),
                SmartTask.title.ilike("%cargox%"),
            ),
        )
        .order_by(SmartTask.task_id.desc())
        .first()
    )
    linked_task_id = linked_task.task_id if linked_task else None
    linked_task_code = linked_task.task_code if linked_task else None
    if linked_task:
        if not due_date and linked_task.due_date:
            due_date = str(linked_task.due_date)
        if not sent_date and linked_task.reminder_date:
            sent_date = str(linked_task.reminder_date)

    # 4. Supplier email lookup
    supplier = None
    if import_file.supplier_id:
        supplier = db.query(Supplier).filter(Supplier.supplier_id == import_file.supplier_id).first()
    if not recipient_email and supplier and supplier.email:
        recipient_email = supplier.email

    # 5. Email Subject, Body & mailto link
    po_num = import_file.po_number or "PO"
    acid_num = import_file.acid_number or "ACID-PENDING"
    email_subject = f"Request for Final Original Shipping Documents & CargoX Upload - PO #{po_num} - ACID #{acid_num} - {import_file.import_file_code}"

    # If letter was not generated yet and can_generate is true, generate it so preview is ready
    email_body = letter_body
    if not email_body and can_generate:
        try:
            preview_res = generate_formal_letter_service(
                db,
                FormalLetterGenerateRequest(
                    import_file_id=import_file_id,
                    template_type="supplier_final_originals_request",
                ),
                user="System",
            )
            email_body = preview_res.letter_body
            has_letter = True
            letter_id = preview_res.letter_id
            letter_code = preview_res.letter_code
        except Exception:
            pass

    mailto_target = recipient_email or "export@supplier.com"
    encoded_sub = urllib.parse.quote(email_subject)
    encoded_body = urllib.parse.quote(email_body or "")
    mailto_link = f"mailto:{mailto_target}?subject={encoded_sub}&body={encoded_body}"

    return SupplierRequestStatusResponse(
        can_generate=can_generate,
        approval_completed=approval_completed,
        approval_status=approval_status,
        approved_documents=approved_documents,
        has_letter=has_letter,
        letter_id=letter_id,
        letter_code=letter_code,
        letter_body=email_body,
        request_sent=request_sent,
        sent_date=sent_date,
        sent_method=sent_method,
        due_date=due_date,
        recipient_email=recipient_email,
        supplier_responded=supplier_responded,
        response_date=response_date,
        response_notes=response_notes,
        email_subject=email_subject,
        email_body=email_body,
        mailto_link=mailto_link,
        linked_task_id=linked_task_id,
        linked_task_code=linked_task_code,
    )


def mark_supplier_request_sent_service(
    db: Session, req: MarkSupplierRequestSentRequest, user: str = "System"
) -> SupplierRequestStatusResponse:
    import_file = (
        db.query(ImportFile)
        .filter(ImportFile.import_file_id == req.import_file_id, ImportFile.is_active == True)
        .first()
    )
    if not import_file:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"ملف الاستيراد رقم [{req.import_file_id}] غير موجود.",
        )

    # 1. Get or create letter record
    letter_rec = None
    if req.letter_id:
        letter_rec = (
            db.query(FormalLetterRecord)
            .filter(FormalLetterRecord.letter_id == req.letter_id)
            .first()
        )
    if not letter_rec:
        letter_rec = (
            db.query(FormalLetterRecord)
            .filter(
                FormalLetterRecord.import_file_id == req.import_file_id,
                FormalLetterRecord.template_type == "supplier_final_originals_request",
                FormalLetterRecord.is_active == True,
            )
            .order_by(FormalLetterRecord.letter_id.desc())
            .first()
        )
    if not letter_rec:
        gen_res = generate_formal_letter_service(
            db,
            FormalLetterGenerateRequest(
                import_file_id=req.import_file_id,
                template_type="supplier_final_originals_request",
            ),
            user=user,
        )
        letter_rec = (
            db.query(FormalLetterRecord)
            .filter(FormalLetterRecord.letter_id == gen_res.letter_id)
            .first()
        )

    sent_date = req.sent_date or date.today().strftime("%Y-%m-%d")
    due_date = req.due_date or (date.today() + timedelta(days=7)).strftime("%Y-%m-%d")
    sent_method = req.sent_method or "Email"

    tracking_data = {
        "request_sent": True,
        "sent_date": sent_date,
        "sent_method": sent_method,
        "due_date": due_date,
        "recipient_email": req.recipient_email,
        "supplier_responded": bool(req.supplier_responded),
        "response_date": req.response_date if req.supplier_responded else None,
        "response_notes": req.response_notes,
        "notes": req.notes,
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "updated_by": user,
    }
    if letter_rec:
        letter_rec.notes = json.dumps(tracking_data, ensure_ascii=False)
        letter_rec.updated_at = datetime.now(timezone.utc)
        letter_rec.updated_by = user

    # 2. Update or create linked SmartTask for original documents follow-up
    linked_task = (
        db.query(SmartTask)
        .filter(
            SmartTask.import_file_id == req.import_file_id,
            SmartTask.is_active == True,
            or_(
                SmartTask.task_type.in_(["ORIGINAL_DOCS_RECEIPT", "ORIGINAL_DOCS", "SH-04"]),
                SmartTask.step_code.in_(["STEP_10", "STEP_11"]),
                SmartTask.title.ilike("%original%"),
                SmartTask.title.ilike("%cargox%"),
            ),
        )
        .order_by(SmartTask.task_id.desc())
        .first()
    )

    tag = f"[Supplier Request: Sent {sent_date} via {sent_method}. Due: {due_date}. Responded: {'Yes' if req.supplier_responded else 'No'}]"
    if linked_task:
        linked_task.reminder_date = sent_date
        linked_task.due_date = due_date
        linked_task.status = "In Progress"
        if linked_task.notes:
            linked_task.notes = f"{linked_task.notes}\n{tag}"
        else:
            linked_task.notes = tag
        linked_task.updated_at = datetime.now(timezone.utc)
        linked_task.updated_by = user
    else:
        task_code = next_yearly_code(db, SmartTask.task_code, "TSK-ORIG", pad=4)
        new_task = SmartTask(
            task_code=task_code,
            title=f"Collect and verify original documents (SH-04) - {import_file.import_file_code}",
            description=f"Supplier requested on {sent_date} via {sent_method}. Awaiting originals dispatch and CargoX upload.",
            task_type="ORIGINAL_DOCS_RECEIPT",
            import_file_id=import_file.import_file_id,
            import_file_code=import_file.import_file_code,
            priority="High",
            reminder_type="Originals Follow-up",
            due_date=due_date,
            reminder_date=sent_date,
            status="In Progress",
            step_code="STEP_10",
            notes=tag,
            created_by=user,
            updated_by=user,
        )
        db.add(new_task)

    # 3. Update OriginalDocumentsCollectionSession notes
    orig_session = (
        db.query(OriginalDocumentsCollectionSession)
        .filter(
            OriginalDocumentsCollectionSession.import_file_id == req.import_file_id,
            OriginalDocumentsCollectionSession.is_active == True,
        )
        .first()
    )
    if orig_session:
        session_tag = f"[Supplier Request Letter: Sent on {sent_date} via {sent_method}. Responded: {'Yes' if req.supplier_responded else 'No'}]"
        if orig_session.notes:
            orig_session.notes = f"{orig_session.notes}\n{session_tag}"
        else:
            orig_session.notes = session_tag
        orig_session.updated_at = datetime.now(timezone.utc)
        orig_session.updated_by = user

    db.commit()
    return get_supplier_request_status_service(db, req.import_file_id)
