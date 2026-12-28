from __future__ import annotations

from datetime import date
import json
import re
from typing import Any, List, Optional, Tuple
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from modules.common.registration_validity import (
    RegistrationValidityStatus,
    evaluate_registration_validity,
)
from modules.compliance.schemas import (
    ComplianceAlert,
    PreAcidCheckRequest,
    PreAcidCheckResponse,
)
from modules.customs_tariff.model import CustomsTariff
from modules.goeic.model import (
    CompanyGoeicRegistration,
    canonical_country as _canonical_country,
    evaluate_whitelist_item_scope,
    match_hs_code as _match_hs_code,
    normalize_factory_name as _normalize_factory_name,
)
from modules.import_companies.model import ImportCompany


# =========================================================================
# Helpers for JSON Parsing & Normalization
# =========================================================================

def _parse_json_list(value: Any) -> list:
    """Parses JSON text, python list, or fallback comma-separated string into a list."""
    if value is None:
        return []
    if isinstance(value, list):
        return value
    if isinstance(value, str):
        val_str = value.strip()
        if not val_str:
            return []
        try:
            parsed = json.loads(val_str)
            if isinstance(parsed, list):
                return parsed
            if isinstance(parsed, dict):
                return [parsed]
            return [str(parsed)]
        except Exception:
            return [p.strip() for p in val_str.split(",") if p.strip()]
    return []


def _evaluate_origin_and_factory(
    approved_items: list,
    country_of_origin: str,
    manufacturer_name: Optional[str] = None,
) -> Tuple[bool, str]:
    """
    Evaluates strict normalized `(factory, country)` pair matching.
    Returns `(matched, status)` where `status` is one of:
      - `MATCHED`: exact normalized `(factory, country)` pair matched
      - `ENTRY_COUNTRY_ONLY`: approved entry has country only with no factory specified
      - `FACTORY_NOT_SPECIFIED`: request lacks manufacturer_name against factory-listed entry for that country
      - `MISMATCH`: no valid pair or country match
    """
    if not approved_items:
        return (False, "MISMATCH")

    req_country = _canonical_country(country_of_origin)
    req_mfg = _normalize_factory_name(manufacturer_name)
    if not req_country:
        return (False, "MISMATCH")

    country_only_matched = False
    country_matched_missing_req_mfg = False

    for item in approved_items:
        if isinstance(item, dict):
            item_country = _canonical_country(item.get("country") or item.get("origin"))
            raw_factory = item.get("factory") or item.get("manufacturer") or item.get("name")
            item_factory = _normalize_factory_name(raw_factory)

            if not item_country or req_country != item_country:
                continue

            if not item_factory:
                country_only_matched = True
                continue

            if not req_mfg:
                country_matched_missing_req_mfg = True
                continue

            if req_mfg == item_factory:
                return (True, "MATCHED")

        elif isinstance(item, str):
            item_country = _canonical_country(item)
            if item_country and req_country == item_country:
                country_only_matched = True

    if country_only_matched:
        return (True, "ENTRY_COUNTRY_ONLY")
    if country_matched_missing_req_mfg:
        return (False, "FACTORY_NOT_SPECIFIED")
    return (False, "MISMATCH")


def _match_origin_and_factory(
    approved_items: list,
    country_of_origin: str,
    manufacturer_name: Optional[str] = None,
) -> bool:
    """
    Strict `(normalized_factory, canonical_country)` pair check.
    Preserves legacy `True` only for country-only approved entries without factory names.
    """
    matched, _ = _evaluate_origin_and_factory(approved_items, country_of_origin, manufacturer_name)
    return matched


def _resolve_company_wl_industries(
    company: Optional[ImportCompany],
    white_list_reg: Optional[CompanyGoeicRegistration],
) -> list:
    """Company master White List scope first, falling back to the GOEIC WHITE_LIST_770 register."""
    if company is not None and company.parsed_white_list_registered_industries:
        return company.parsed_white_list_registered_industries
    if white_list_reg is not None:
        approved_hs = white_list_reg.parsed_hs_codes
        factories = white_list_reg.parsed_factories_and_origins
        return [
            {
                "factory": item.get("factory") or item.get("name") or "",
                "country": item.get("country") or item.get("origin"),
                "industry": item.get("industry"),
                "hs_codes": item.get("hs_codes") or approved_hs,
            }
            for item in factories
            if isinstance(item, dict)
        ]
    return []


def _find_tariff(db: Session, hs_code: str) -> Optional[CustomsTariff]:
    """Finds CustomsTariff by exact match, nodots match, or prefix match."""
    clean = hs_code.strip()
    nodots = clean.replace(".", "")

    # 1. Exact match
    tariff = db.query(CustomsTariff).filter(
        or_(
            CustomsTariff.hs_code == clean,
            func.replace(CustomsTariff.hs_code, ".", "") == nodots,
        )
    ).first()
    if tariff:
        return tariff

    # 2. Prefix match
    tariff = db.query(CustomsTariff).filter(
        or_(
            CustomsTariff.hs_code.startswith(clean),
            func.replace(CustomsTariff.hs_code, ".", "").startswith(nodots),
        )
    ).first()
    return tariff


# =========================================================================
# Pre-ACID Compliance Check Engine
# =========================================================================

def pre_acid_compliance_check(
    db: Session,
    request: PreAcidCheckRequest,
    reference_date: Optional[date] = None,
) -> PreAcidCheckResponse:
    """
    Evaluates Pre-ACID regulatory compliance for an import declaration.
    Verifies Ministerial Decree 43/2016 factory registration and GOEIC White List 770/2005
    using source-of-truth ImportCompany validity columns alongside CompanyGoeicRegistration.
    """
    alerts: List[ComplianceAlert] = []
    is_commercial = (request.import_purpose == "COMMERCIAL")

    company: Optional[ImportCompany] = db.query(ImportCompany).filter(
        ImportCompany.company_id == request.company_id
    ).first()

    d43_col = evaluate_registration_validity(
        bool(company and company.registered_decree_43),
        getattr(company, "decree_43_expiry", None) if company else None,
        reference_date=reference_date,
        registration_type="DECREE_43",
    )
    wl_col = evaluate_registration_validity(
        bool(company and company.white_list_registered),
        getattr(company, "white_list_expiry", None) if company else None,
        reference_date=reference_date,
        registration_type="WHITE_LIST_770",
    )
    iso_enabled = bool(company and (company.has_iso or company.has_iso_9001))
    iso_expiry = (company.iso_expiry or company.iso_9001_expiry) if company else None
    iso_val = evaluate_registration_validity(
        iso_enabled,
        iso_expiry,
        reference_date=reference_date,
        registration_type="ISO",
    )
    is_iso_valid = bool(iso_enabled and iso_val.is_valid)

    # Fetch legacy company registrations (kept alongside columns until Stage C unification)
    decree_43_reg: Optional[CompanyGoeicRegistration] = db.query(CompanyGoeicRegistration).filter(
        CompanyGoeicRegistration.company_id == request.company_id,
        CompanyGoeicRegistration.registration_type == "DECREE_43",
        CompanyGoeicRegistration.is_active == True,
    ).first()

    white_list_reg: Optional[CompanyGoeicRegistration] = db.query(CompanyGoeicRegistration).filter(
        CompanyGoeicRegistration.company_id == request.company_id,
        CompanyGoeicRegistration.registration_type == "WHITE_LIST_770",
        CompanyGoeicRegistration.is_active == True,
    ).first()
    wl_industries = _resolve_company_wl_industries(company, white_list_reg) if company else []

    # Detect conflicts between ImportCompany columns and CompanyGoeicRegistration
    d43_reg_active = bool(decree_43_reg and decree_43_reg.status in ("ACTIVE", "GRACE_PERIOD"))
    if decree_43_reg is not None:
        if d43_reg_active and d43_col.status == RegistrationValidityStatus.EXPIRED:
            alerts.append(
                ComplianceAlert(
                    level="WARNING",
                    code="REGISTRATION_SOURCE_CONFLICT",
                    hs_code=None,
                    message="Conflict: ImportCompany Decree 43 expiry date is EXPIRED while company_goeic_registrations marks it active.",
                    message_ar="تعارض مصادر: تاريخ انتهاء القرار 43 بالشركة منتهٍ بينما السجل القديم يظهره نشطاً.",
                )
            )
        elif d43_reg_active and d43_col.status == RegistrationValidityStatus.NOT_REGISTERED:
            alerts.append(
                ComplianceAlert(
                    level="INFO",
                    code="REGISTRATION_SOURCE_CONFLICT",
                    hs_code=None,
                    message="Conflict: company_goeic_registrations has an active Decree 43 row while ImportCompany.registered_decree_43 is False.",
                    message_ar="تعارض مصادر: يوجد قيد قرار 43 نشط بالجدول القديم بينما خانة الشركة غير مفعّلة.",
                )
            )
        elif not d43_reg_active and d43_col.is_valid:
            alerts.append(
                ComplianceAlert(
                    level="INFO",
                    code="REGISTRATION_SOURCE_CONFLICT",
                    hs_code=None,
                    message="Conflict: ImportCompany Decree 43 is registered while company_goeic_registrations row is inactive/expired.",
                    message_ar="تعارض مصادر: قيد القرار 43 مفعّل بالشركة بينما السجل القديم غير نشط/منتهٍ.",
                )
            )

    wl_reg_active = bool(white_list_reg and white_list_reg.status == "ACTIVE")
    if white_list_reg is not None:
        if wl_reg_active and wl_col.status == RegistrationValidityStatus.EXPIRED:
            alerts.append(
                ComplianceAlert(
                    level="WARNING",
                    code="REGISTRATION_SOURCE_CONFLICT",
                    hs_code=None,
                    message="Conflict: ImportCompany White List expiry date is EXPIRED while company_goeic_registrations marks it ACTIVE.",
                    message_ar="تعارض مصادر: تاريخ انتهاء القائمة البيضاء بالشركة منتهٍ بينما السجل القديم يظهره نشطاً.",
                )
            )
        elif wl_reg_active and wl_col.status == RegistrationValidityStatus.NOT_REGISTERED:
            alerts.append(
                ComplianceAlert(
                    level="INFO",
                    code="REGISTRATION_SOURCE_CONFLICT",
                    hs_code=None,
                    message="Conflict: company_goeic_registrations has an ACTIVE White List row while ImportCompany.white_list_registered is False.",
                    message_ar="تعارض مصادر: يوجد قيد قائمة بيضاء نشط بالجدول القديم بينما خانة الشركة غير مفعّلة.",
                )
            )
        elif not wl_reg_active and wl_col.is_valid:
            alerts.append(
                ComplianceAlert(
                    level="INFO",
                    code="REGISTRATION_SOURCE_CONFLICT",
                    hs_code=None,
                    message="Conflict: ImportCompany White List is registered while company_goeic_registrations row is inactive/expired.",
                    message_ar="تعارض مصادر: القائمة البيضاء مفعّلة بالشركة بينما السجل القديم غير نشط/منتهٍ.",
                )
            )

    # Effective validity combines columns (source of truth for expiry/validity) with transitional fallback when column flag is unset
    if d43_col.status == RegistrationValidityStatus.EXPIRED:
        d43_effective_valid = False
    elif d43_col.is_valid:
        d43_effective_valid = True
    else:
        d43_effective_valid = d43_reg_active

    if wl_col.status == RegistrationValidityStatus.EXPIRED:
        wl_effective_valid = False
    elif wl_col.is_valid:
        wl_effective_valid = True
    else:
        wl_effective_valid = wl_reg_active

    # Track overall regulatory coverage
    decree_43_needed_by_any = False
    decree_43_failed = False
    goeic_inspection_needed = False
    wl_scope_satisfied = False

    # Check non-commercial exemption notification
    if not is_commercial:
        alerts.append(
            ComplianceAlert(
                level="INFO",
                code="DECREE_43_EXEMPT",
                hs_code=None,
                message=f"Import purpose '{request.import_purpose}' is legally exempt from Decree 43/2016 foreign factory registration (private/factory use).",
                message_ar=f"الغرض من الاستيراد '{request.import_purpose}' معفى قانوناً من قيود القرار 43 لسنة 2016 لتسجيل المصانع المؤهلة (استخدام خاص أو مستلزمات إنتاج ومصانع).",
            )
        )

    for hs_code in request.hs_codes:
        tariff = _find_tariff(db, hs_code)
        if not tariff:
            alerts.append(
                ComplianceAlert(
                    level="WARNING",
                    code="TARIFF_NOT_FOUND",
                    hs_code=hs_code,
                    message=f"Tariff item '{hs_code}' was not found in the official customs tariff registry.",
                    message_ar=f"لم يتم العثور على البند الجمركي '{hs_code}' في جدول التعريفة الجمركية الرسمي.",
                )
            )
            continue

        # ─── A) Decree 43/2016 Check ──────────────────────────────────────
        if tariff.requires_decree_43:
            decree_43_needed_by_any = True

            if is_commercial:
                if d43_col.status == RegistrationValidityStatus.EXPIRED:
                    decree_43_failed = True
                    alerts.append(
                        ComplianceAlert(
                            level="ERROR",
                            code="REGISTRATION_EXPIRED",
                            hs_code=hs_code,
                            message=f"Tariff item {hs_code}: {d43_col.message}",
                            message_ar=f"البند الجمركي {hs_code}: {d43_col.message_ar}",
                        )
                    )
                elif not d43_effective_valid:
                    decree_43_failed = True
                    alerts.append(
                        ComplianceAlert(
                            level="ERROR",
                            code="DECREE_43_NOT_REGISTERED",
                            hs_code=hs_code,
                            message=f"Tariff item {hs_code} is subject to Decree 43/2016 qualified factory registration. Company {request.company_id} has no active or grace period registration.",
                            message_ar=f"البند الجمركي {hs_code} خاضع للقرار 43 لسنة 2016 لتسجيل المصانع المؤهلة، ولا يوجد تسجيل سارٍ أو في مهلة السماح للشركة/المورد.",
                        )
                    )
                else:
                    origin_matches = True
                    hs_matches = True
                    if decree_43_reg is not None:
                        approved_origins = (
                            decree_43_reg.parsed_factories_and_origins
                            if hasattr(decree_43_reg, "parsed_factories_and_origins") and decree_43_reg.parsed_factories_and_origins
                            else _parse_json_list(decree_43_reg.approved_factories_and_origins)
                        )
                        origin_matches, origin_status = _evaluate_origin_and_factory(
                            approved_origins,
                            request.country_of_origin,
                            request.manufacturer_name,
                        )
                        origin_proceeds = origin_matches or origin_status == "FACTORY_NOT_SPECIFIED"
                        if not origin_proceeds:
                            decree_43_failed = True
                            alerts.append(
                                ComplianceAlert(
                                    level="ERROR",
                                    code="ORIGIN_MISMATCH",
                                    hs_code=hs_code,
                                    message=f"Country of origin '{request.country_of_origin}' and manufacturer '{request.manufacturer_name}' do not match any approved (factory, country) pair under Decree 43.",
                                    message_ar=f"بلد المنشأ '{request.country_of_origin}' مع المصنع '{request.manufacturer_name or '-'}' غير مدرج كزوج مطابق بقائمة المصانع والمناشئ المعتمدة بالقرار 43 للشركة.",
                                )
                            )
                        else:
                            approved_hs = (
                                decree_43_reg.parsed_hs_codes
                                if hasattr(decree_43_reg, "parsed_hs_codes") and decree_43_reg.parsed_hs_codes
                                else _parse_json_list(decree_43_reg.approved_hs_codes)
                            )
                            hs_matches = _match_hs_code(approved_hs, hs_code)
                            if not hs_matches:
                                decree_43_failed = True
                                alerts.append(
                                    ComplianceAlert(
                                        level="ERROR",
                                        code="HS_MISMATCH",
                                        hs_code=hs_code,
                                        message=f"Tariff item {hs_code} is not among the approved HS codes in Decree 43 registration.",
                                        message_ar=f"البند الجمركي {hs_code} غير مدرج ضمن بنود التعريفة المعتمدة في تسجيل القرار 43.",
                                    )
                                )

                    if (origin_matches or (decree_43_reg is not None and origin_status == "FACTORY_NOT_SPECIFIED")) and hs_matches:
                        if d43_col.status == RegistrationValidityStatus.GRACE:
                            alerts.append(
                                ComplianceAlert(
                                    level="WARNING",
                                    code="REGISTRATION_IN_GRACE",
                                    hs_code=hs_code,
                                    message=d43_col.message,
                                    message_ar=d43_col.message_ar,
                                )
                            )
                        elif d43_col.status == RegistrationValidityStatus.NO_EXPIRY_DATE:
                            alerts.append(
                                ComplianceAlert(
                                    level="WARNING",
                                    code="REGISTRATION_EXPIRY_MISSING",
                                    hs_code=hs_code,
                                    message=d43_col.message,
                                    message_ar=d43_col.message_ar,
                                )
                            )
                        elif d43_col.status == RegistrationValidityStatus.EXPIRING_SOON:
                            alerts.append(
                                ComplianceAlert(
                                    level="INFO",
                                    code="REGISTRATION_EXPIRING_SOON",
                                    hs_code=hs_code,
                                    message=d43_col.message,
                                    message_ar=d43_col.message_ar,
                                )
                            )
                            alerts.append(
                                ComplianceAlert(
                                    level="SUCCESS",
                                    code="DECREE_43_COMPLIANT",
                                    hs_code=hs_code,
                                    message=f"Tariff item {hs_code} is compliant with Decree 43/2016 registration requirements (expiring soon).",
                                    message_ar=f"البند الجمركي {hs_code} مستوفٍ لمتطلبات القيد بالقرار 43 لسنة 2016 (قارب على الانتهاء).",
                                )
                            )
                        elif decree_43_reg is not None and decree_43_reg.status == "GRACE_PERIOD":
                            alerts.append(
                                ComplianceAlert(
                                    level="WARNING",
                                    code="GRACE_PERIOD",
                                    hs_code=hs_code,
                                    message=f"Decree 43 registration is within legal grace period. Immediate renewal of underlying certificate is required before expiry.",
                                    message_ar=f"تسجيل القرار 43 في مهلة السماح القانونية (Grace Period). يرجى سرعة تجديد الشهادات الداعمة قبل انقضاء المهلة.",
                                )
                            )
                        else:
                            alerts.append(
                                ComplianceAlert(
                                    level="SUCCESS",
                                    code="DECREE_43_COMPLIANT",
                                    hs_code=hs_code,
                                    message=f"Tariff item {hs_code} is fully compliant with Decree 43/2016 registration requirements.",
                                    message_ar=f"البند الجمركي {hs_code} مستوفٍ بالكامل لمتطلبات القيد بالقرار 43 لسنة 2016.",
                                )
                            )
                        if decree_43_reg is not None and origin_status == "FACTORY_NOT_SPECIFIED":
                            alerts.append(
                                ComplianceAlert(
                                    level="WARNING",
                                    code="FACTORY_NOT_SPECIFIED",
                                    hs_code=hs_code,
                                    message=f"Manufacturer name not specified for country '{request.country_of_origin}': manual review required against Decree 43 factory list.",
                                    message_ar=f"لم يُحدد اسم المصنع لبلد المنشأ '{request.country_of_origin}': يلزم مراجعة يدوية مقابل قائمة مصانع القرار 43.",
                                )
                            )
                        elif decree_43_reg is not None and origin_status == "ENTRY_COUNTRY_ONLY":
                            alerts.append(
                                ComplianceAlert(
                                    level="WARNING",
                                    code="ORIGIN_COUNTRY_ONLY_ENTRY",
                                    hs_code=hs_code,
                                    message=f"Decree 43 approved entry for '{request.country_of_origin}' specifies country without factory name: verify manufacturer manually.",
                                    message_ar=f"إدخال القرار 43 لبلد '{request.country_of_origin}' مسجل بالدولة فقط بدون اسم مصنع: يرجى التحقق من المصنع يدوياً.",
                                )
                            )

        # ─── B) GOEIC Inspection & White List 770 Check ────────────────────
        if tariff.subject_to_goeic_inspection:
            goeic_inspection_needed = True

            if wl_col.status == RegistrationValidityStatus.EXPIRED:
                alerts.append(
                    ComplianceAlert(
                        level="WARNING",
                        code="REGISTRATION_EXPIRED",
                        hs_code=hs_code,
                        message=f"White List 770 expired: ILAC/lab inspection exemption denied. {wl_col.message}",
                        message_ar=f"انتهت القائمة البيضاء (770): لا يُمنح إعفاء الفحص الظاهري وتلزم شهادة ILAC/الفحص المعملي. {wl_col.message_ar}",
                    )
                )
                alerts.append(
                    ComplianceAlert(
                        level="INFO",
                        code="WHITE_LIST_INACTIVE",
                        hs_code=hs_code,
                        message=f"Tariff item {hs_code} is subject to GOEIC inspection and company White List registration is expired: requires full laboratory testing or accredited ILAC certificate.",
                        message_ar=f"البند الجمركي {hs_code} خاضع لرقابة GOEIC والقائمة البيضاء منتهية: خاضع للفحص المعملي الكامل أو شهادة فحص ILAC معتمدة.",
                    )
                )
            elif wl_effective_valid:
                if iso_enabled and not is_iso_valid:
                    wl_scope_satisfied = False
                    alerts.append(
                        ComplianceAlert(
                            level="WARNING",
                            code="ISO_EXPIRED",
                            hs_code=hs_code,
                            message=f"Tariff item {hs_code}: company ISO certificate has expired: whitelist visual inspection exemption denied, accredited ILAC certificate required. {iso_val.message}",
                            message_ar=f"البند الجمركي {hs_code}: شهادة الآيزو الخاصة بالشركة منتهية الصلاحية: لا يُمنح إعفاء الفحص الظاهري وتلزم شهادة ILAC معتمدة. {iso_val.message_ar}",
                        )
                    )
                    alerts.append(
                        ComplianceAlert(
                            level="INFO",
                            code="WHITE_LIST_INACTIVE",
                            hs_code=hs_code,
                            message=f"Tariff item {hs_code}: expired ISO certificate requires full laboratory testing or accredited ILAC certificate.",
                            message_ar=f"البند الجمركي {hs_code} انتهاء شهادة الآيزو يستوجب الفحص المعملي الكامل أو شهادة فحص ILAC معتمدة.",
                        )
                    )
                else:
                    in_scope, scope_code = evaluate_whitelist_item_scope(
                        wl_industries,
                        hs_code,
                        factory_name=request.manufacturer_name,
                        country_of_origin=request.country_of_origin,
                        brand_name=request.brand_name,
                        approved_brands=getattr(white_list_reg, "approved_brands", None) if white_list_reg is not None else None,
                    )
                    if in_scope:
                        wl_scope_satisfied = True
                        alerts.append(
                            ComplianceAlert(
                                level="INFO",
                                code="WHITE_LIST_ACTIVE",
                                hs_code=hs_code,
                                message=f"Company is registered on GOEIC White List (Decree 770/2005): item is within registered factory/industry scope and eligible for visual inspection release without routine laboratory sampling.",
                                message_ar=f"الشركة مدرجة بالقائمة البيضاء (قرار 770/2005): البند داخل نطاق المصانع والصناعات المسجلة ويستحق إفراج بفحص ظاهري فقط دون سحب عينات معملية روتينية.",
                            )
                        )
                        if wl_col.alert_code:
                            alerts.append(
                                ComplianceAlert(
                                    level=wl_col.alert_level,
                                    code=wl_col.alert_code,
                                    hs_code=hs_code,
                                    message=wl_col.message,
                                    message_ar=wl_col.message_ar,
                                )
                            )
                    elif scope_code == "BRAND_MISMATCH":
                        wl_scope_satisfied = False
                        alerts.append(
                            ComplianceAlert(
                                level="WARNING",
                                code="WHITE_LIST_BRAND_MISMATCH",
                                hs_code=hs_code,
                                message=f"Tariff item {hs_code}: brand '{request.brand_name or '-'}' is not listed in the company's White List approved brands (warning only; does not block processing).",
                                message_ar=f"البند الجمركي {hs_code}: العلامة التجارية '{request.brand_name or '-'}' غير مدرجة ضمن العلامات المعتمدة بالقائمة البيضاء للشركة (تحذير فقط؛ لا يمنع المتابعة).",
                            )
                        )
                    else:
                        wl_scope_satisfied = False
                        alerts.append(
                            ComplianceAlert(
                                level="WARNING",
                                code="WHITE_LIST_OUT_OF_SCOPE",
                                hs_code=hs_code,
                                message=f"Tariff item {hs_code} (factory '{request.manufacturer_name or '-'}', origin '{request.country_of_origin}') is outside the company's White List decree registered industries/factories ({scope_code}): an accredited ILAC certificate is required even though the company is whitelisted.",
                                message_ar=f"البند الجمركي {hs_code} (المصنع '{request.manufacturer_name or '-'}'، بلد المنشأ '{request.country_of_origin}') خارج الصناعات والمصانع المسجلة بقرار القائمة البيضاء للشركة ({scope_code}): يلزم شهادة فحص ILAC معتمدة رغم تسجيل الشركة بالقائمة البيضاء.",
                            )
                        )
            else:
                alerts.append(
                    ComplianceAlert(
                        level="INFO",
                        code="WHITE_LIST_INACTIVE",
                        hs_code=hs_code,
                        message=f"Tariff item {hs_code} is subject to GOEIC inspection and company is not on White List: requires full laboratory testing or accredited ILAC certificate.",
                        message_ar=f"البند الجمركي {hs_code} خاضع لرقابة GOEIC والشركة غير مدرجة بالقائمة البيضاء: خاضع للفحص المعملي الكامل أو شهادة فحص ILAC معتمدة.",
                    )
                )

    # ─── Compute Overall Response Status ──────────────────────────────────
    has_error = any(alert.level == "ERROR" for alert in alerts)
    has_warning = any(alert.level == "WARNING" for alert in alerts)

    can_issue_acid = not has_error
    if has_error:
        overall_status = "BLOCKED"
    elif has_warning:
        overall_status = "WARNING"
    else:
        overall_status = "COMPLIANT"

    # Decree 43 coverage determination
    if not is_commercial:
        decree_43_covered = True
    elif decree_43_needed_by_any:
        decree_43_covered = not decree_43_failed
    else:
        decree_43_covered = d43_effective_valid

    # White List privilege determination
    white_list_benefited = bool(
        goeic_inspection_needed
        and wl_effective_valid
        and wl_scope_satisfied
    )

    return PreAcidCheckResponse(
        overall_status=overall_status,
        can_issue_acid=can_issue_acid,
        alerts=alerts,
        decree_43_covered=decree_43_covered,
        white_list_benefited=white_list_benefited,
    )
