import re
from fastapi import HTTPException, status
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from modules.common.name_normalizer import check_duplicate_name
from .model import ExternalServiceProvider
from .repository import ExternalServiceProviderRepository
from .schemas import PartnerCreate

_NAME_STOPWORDS = {
    "co", "ltd", "limited", "inc", "corp", "corporation", "llc", "spa", "gmbh", "company", "group", "factory",
    "trade", "trading", "international", "holding", "holdings", "industries", "industrial",
    "شركة", "مؤسسة", "مصنع", "مجموعة", "محدودة", "ذمم", "ذ", "م", "تجارية", "صناعية", "استيراد", "تصدير",
}


def _candidate_name_filters(name: str):
    """Builds conservative SQL LIKE filters from significant tokens so stopwords don't hide duplicates."""
    text = re.sub(r"[^\w\s\u0600-\u06FF]", " ", (name or "").lower().strip())
    words = [w for w in text.split() if len(w) >= 2]
    significant = [w for w in words if w not in _NAME_STOPWORDS]
    tokens: list[str] = []
    if significant:
        tokens.append(significant[0][:4])
        if len(significant) >= 2:
            tokens.append(significant[1][:4])
    elif words:
        tokens.append(words[0][:4])

    if words and words[0] not in _NAME_STOPWORDS and len(words[0]) >= 3:
        raw_prefix = text[:4].strip()
        if len(raw_prefix) >= 3:
            tokens.append(raw_prefix)

    seen: set[str] = set()
    filters = []
    for tok in tokens:
        escaped = tok.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        pat = f"%{escaped}%"
        if pat not in seen:
            seen.add(pat)
            filters.append(ExternalServiceProvider.partner_name.ilike(pat, escape="\\"))
    if not filters:
        filters.append(func.lower(ExternalServiceProvider.partner_name) == (name or "").strip().lower())
    return filters


class ExternalServiceProviderValidator:
    def __init__(self, db: Session):
        self.db = db
        self.repository = ExternalServiceProviderRepository(db)

    def validate_create(self, data: PartnerCreate) -> None:
        p_name = (getattr(data, "partner_name", None) or getattr(data, "provider_name", None) or "").strip()
        if not p_name:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="اسم الشريك / مقدم الخدمة مطلوب."
            )

        # Strict Duplicate Name Check (Active & Inactive Partners/Banks) via filtered SQL candidates
        candidate_rows = (
            self.db.query(ExternalServiceProvider.partner_name, ExternalServiceProvider.partner_code)
            .filter(or_(*_candidate_name_filters(p_name)))
            .all()
        )
        existing_names = [row[0] for row in candidate_rows if row[0]]
        matched_name = check_duplicate_name(p_name, existing_names)

        if matched_name:
            matched_code = next((row[1] for row in candidate_rows if row[0] == matched_name), None)
            code_info = f" (كود: {matched_code})" if matched_code else ""
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"عفواً! الشريك / مقدم الخدمة / البنك '{p_name}' مسجل بالفعل بالنظام من قبل باسم متطابق أو تشابه كبير: '{matched_name}'{code_info}. لا يمكن تكرار التسجيل."
            )

        from modules.external_service_providers.schemas import PartnerType, normalize_partner_type
        norm_type = normalize_partner_type(data.partner_type)

        # Uniqueness checks via optimized SQL EXISTS repository helpers
        if norm_type == PartnerType.BANK.value and data.swift_code:
            if self.repository.exists_by_swift_code(data.swift_code):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"عفواً! كود السويفت SWIFT Code '{data.swift_code}' مسجل بالفعل لبنك آخر."
                )

        if norm_type == PartnerType.SHIPPING_LINE.value and data.scac_code:
            if self.repository.exists_by_scac_code(data.scac_code):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"عفواً! كود الـ SCAC '{data.scac_code}' مسجل بالفعل لخط ملاحي آخر."
                )

        if norm_type == PartnerType.FREIGHT_FORWARDER.value and data.fiata_id:
            if self.repository.exists_by_fiata_id(data.fiata_id):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"عفواً! رخصة أو كود الفياتا FIATA ID '{data.fiata_id}' مسجل بالفعل لوكيل شحن آخر."
                )

        if norm_type == PartnerType.INSPECTION_AGENCY.value and data.inspection_accreditation_number:
            if self.repository.exists_by_accreditation_number(data.inspection_accreditation_number):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"عفواً! رقم اعتماد جهة الفحص '{data.inspection_accreditation_number}' مسجل بالفعل لشركة فحص أخرى."
                )

        if norm_type == PartnerType.CUSTOMS_BROKER.value and data.clearance_license_number:
            if self.repository.exists_by_clearance_license_number(data.clearance_license_number):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"عفواً! رقم رخصة مزاولة التخليص الجمركي '{data.clearance_license_number}' مسجل بالفعل لمخلص جمركي آخر."
                )

        if norm_type == PartnerType.INLAND_TRANSPORT.value and data.transport_license_number:
            if self.repository.exists_by_transport_license_number(data.transport_license_number):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"عفواً! رقم ترخيص النقل البري '{data.transport_license_number}' مسجل بالفعل لشركة نقل أخرى."
                )

        if norm_type == PartnerType.INSURANCE_COMPANY.value and data.insurance_license_number:
            if self.repository.exists_by_insurance_license_number(data.insurance_license_number):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"عفواً! رقم ترخيص شركة التأمين (FRA) '{data.insurance_license_number}' مسجل بالفعل لشركة تأمين أخرى."
                )

        if data.default_free_days is not None and data.default_free_days < 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="فترة السماح الافتراضية (Free Days) يجب أن تكون رقماً موجباً أو صفراً."
            )