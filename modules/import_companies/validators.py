from fastapi import HTTPException
from sqlalchemy import or_
from sqlalchemy.orm import Session

from modules.common.name_normalizer import build_candidate_name_filters, check_duplicate_name
from .model import ImportCompany
from .repository import (
    importer_id_exists,
    registration_number_exists,
    vat_id_exists,
)
from .schemas import ImportCompanyCreate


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
        .filter(or_(*build_candidate_name_filters(ImportCompany.importer_name, company_data.importer_name)))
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
