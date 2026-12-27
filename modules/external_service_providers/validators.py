from fastapi import HTTPException, status
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from modules.common.name_normalizer import build_candidate_name_filters, check_duplicate_name
from .model import ExternalServiceProvider
from .repository import ExternalServiceProviderRepository
from .schemas import PartnerCreate


class ExternalServiceProviderValidator:
    def __init__(self, db: Session):
        self.db = db
        self.repository = ExternalServiceProviderRepository(db)

    def _find_partner_name_by_code(self, column, value: str) -> str | None:
        cleaned = value.strip().upper()
        row = (
            self.db.query(ExternalServiceProvider.partner_name)
            .filter(func.upper(func.trim(column)) == cleaned)
            .limit(1)
            .first()
        )
        return row[0] if row else None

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
            .filter(or_(*build_candidate_name_filters(ExternalServiceProvider.partner_name, p_name)))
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

        # Uniqueness checks via single-row scalar SQL lookup (no full-table scan) preserving partner name
        if norm_type == PartnerType.BANK.value and data.swift_code:
            existing_name = self._find_partner_name_by_code(ExternalServiceProvider.swift_code, data.swift_code)
            if existing_name is not None:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"عفواً! كود السويفت SWIFT Code '{data.swift_code}' مسجل بالفعل للبنك: '{existing_name}'."
                )

        if norm_type == PartnerType.SHIPPING_LINE.value and data.scac_code:
            existing_name = self._find_partner_name_by_code(ExternalServiceProvider.scac_code, data.scac_code)
            if existing_name is not None:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"عفواً! كود الـ SCAC '{data.scac_code}' مسجل بالفعل للخط الملاحي: '{existing_name}'."
                )

        if norm_type == PartnerType.FREIGHT_FORWARDER.value and data.fiata_id:
            existing_name = self._find_partner_name_by_code(ExternalServiceProvider.fiata_id, data.fiata_id)
            if existing_name is not None:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"عفواً! رخصة أو كود الفياتا FIATA ID '{data.fiata_id}' مسجل بالفعل لوكيل الشحن: '{existing_name}'."
                )

        if norm_type == PartnerType.INSPECTION_AGENCY.value and data.inspection_accreditation_number:
            existing_name = self._find_partner_name_by_code(
                ExternalServiceProvider.inspection_accreditation_number,
                data.inspection_accreditation_number,
            )
            if existing_name is not None:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"عفواً! رقم اعتماد جهة الفحص '{data.inspection_accreditation_number}' مسجل بالفعل لشركة الفحص: '{existing_name}'."
                )

        if norm_type == PartnerType.CUSTOMS_BROKER.value and data.clearance_license_number:
            existing_name = self._find_partner_name_by_code(
                ExternalServiceProvider.clearance_license_number,
                data.clearance_license_number,
            )
            if existing_name is not None:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"عفواً! رقم رخصة مزاولة التخليص الجمركي '{data.clearance_license_number}' مسجل بالفعل للمخلص الجمركي: '{existing_name}'."
                )

        if norm_type == PartnerType.INLAND_TRANSPORT.value and data.transport_license_number:
            existing_name = self._find_partner_name_by_code(
                ExternalServiceProvider.transport_license_number,
                data.transport_license_number,
            )
            if existing_name is not None:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"عفواً! رقم ترخيص النقل البري '{data.transport_license_number}' مسجل بالفعل لشركة النقل: '{existing_name}'."
                )

        if norm_type == PartnerType.INSURANCE_COMPANY.value and data.insurance_license_number:
            existing_name = self._find_partner_name_by_code(
                ExternalServiceProvider.insurance_license_number,
                data.insurance_license_number,
            )
            if existing_name is not None:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"عفواً! رقم ترخيص شركة التأمين (FRA) '{data.insurance_license_number}' مسجل بالفعل لشركة التأمين: '{existing_name}'."
                )

        if data.default_free_days is not None and data.default_free_days < 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="فترة السماح الافتراضية (Free Days) يجب أن تكون رقماً موجباً أو صفراً."
            )