import re
from fastapi import HTTPException
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from modules.common.name_normalizer import check_duplicate_name
from .model import ImportCompany
from .repository import (
    importer_id_exists,
    registration_number_exists,
    vat_id_exists,
)
from .schemas import ImportCompanyCreate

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
            filters.append(ImportCompany.importer_name.ilike(pat, escape="\\"))
    if not filters:
        filters.append(func.lower(ImportCompany.importer_name) == (name or "").strip().lower())
    return filters


def validate_company(
    db: Session,
    company_data: ImportCompanyCreate
) -> None:
    # 1. Importer Name Required
    if not company_data.importer_name or not str(company_data.importer_name).strip():
        raise HTTPException(
            status_code=400,
            detail="اسم الشركة المستوردة مطلوب."
        )

    # 2. Strict Duplicate Name Detection (Active & Inactive Companies) via filtered SQL candidates
    candidate_rows = (
        db.query(ImportCompany.importer_name)
        .filter(or_(*_candidate_name_filters(company_data.importer_name)))
        .all()
    )
    existing_names = [row[0] for row in candidate_rows if row[0]]
    matched_name = check_duplicate_name(company_data.importer_name, existing_names)

    if matched_name:
        raise HTTPException(
            status_code=400,
            detail=f"عفواً! شركة الاستيراد '{company_data.importer_name.strip()}' مسجلة بالفعل بالنظام من قبل باسم متطابق أو تشابه كبير: '{matched_name}'. لا يمكن تكرار تسجيل الشركات المستوردة."
        )

    # 3. Entity Type Validation
    entity_type = company_data.entity_type or "LOCAL_IMPORTER"

    if entity_type == "LOCAL_IMPORTER":
        # Mandatory fields for Local Importer
        if not company_data.importer_id or not str(company_data.importer_id).strip():
            raise HTTPException(
                status_code=400,
                detail="رقم كود المستورد (بطاقة استيرادية) مطلوب للمستورد المحلي."
            )
        if not company_data.importer_id_expiry:
            raise HTTPException(
                status_code=400,
                detail="تاريخ انتهاء كود المستورد مطلوب للمستورد المحلي."
            )

        if not company_data.vat_id or not str(company_data.vat_id).strip():
            raise HTTPException(
                status_code=400,
                detail="رقم التسجيل الضريبي (البطاقة الضريبية) مطلوب للمستورد المحلي."
            )
        if not company_data.vat_id_expiry:
            raise HTTPException(
                status_code=400,
                detail="تاريخ انتهاء التسجيل الضريبي مطلوب للمستورد المحلي."
            )

        if not company_data.registration_number or not str(company_data.registration_number).strip():
            raise HTTPException(
                status_code=400,
                detail="رقم السجل التجاري مطلوب للمستورد المحلي."
            )
        if not company_data.registration_expiry:
            raise HTTPException(
                status_code=400,
                detail="تاريخ انتهاء السجل التجاري مطلوب للمستورد المحلي."
            )

        # Uniqueness checks via optimized SQL EXISTS queries
        imp_id = str(company_data.importer_id).strip()
        if importer_id_exists(db, imp_id):
            raise HTTPException(
                status_code=400,
                detail=f"عفواً! رقم كود المستورد '{imp_id}' مسجل بالفعل لشركة أخرى."
            )

        vat = str(company_data.vat_id).strip()
        if vat_id_exists(db, vat):
            raise HTTPException(
                status_code=400,
                detail=f"عفواً! رقم التسجيل الضريبي '{vat}' مسجل بالفعل لشركة أخرى."
            )

        reg_num = str(company_data.registration_number).strip()
        if registration_number_exists(db, reg_num):
            raise HTTPException(
                status_code=400,
                detail=f"عفواً! رقم السجل التجاري '{reg_num}' مسجل بالفعل لشركة أخرى."
            )

    elif entity_type == "FOREIGN_EXPORTER":
        # Foreign Exporter must NOT contain Egyptian local identifiers
        has_egyptian_data = any([
            bool(company_data.importer_id and str(company_data.importer_id).strip()),
            bool(company_data.vat_id and str(company_data.vat_id).strip()),
            bool(company_data.registration_number and str(company_data.registration_number).strip()),
            company_data.importer_id_expiry is not None,
            company_data.vat_id_expiry is not None,
            company_data.registration_expiry is not None,
        ])
        if has_egyptian_data:
            raise HTTPException(
                status_code=400,
                detail="عفواً! بيانات المعرفات المصرية (كود المستورد، البطاقة الضريبية، السجل التجاري) تخص المستورد المصري فقط ولا يمكن إدخالها للمورد الأجنبي."
            )
    else:
        raise HTTPException(
            status_code=400,
            detail=f"نوع الكيان غير صحيح: '{entity_type}'."
        )
