from __future__ import annotations

import json
from typing import Any, List, Optional
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from modules.compliance.schemas import (
    ComplianceAlert,
    PreAcidCheckRequest,
    PreAcidCheckResponse,
)
from modules.customs_tariff.model import CustomsTariff
from modules.goeic.model import CompanyGoeicRegistration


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


_COUNTRY_ALIASES = {
    "cn": "china",
    "china": "cn",
    "de": "germany",
    "germany": "de",
    "eg": "egypt",
    "egypt": "eg",
    "it": "italy",
    "italy": "it",
    "tr": "turkey",
    "turkey": "tr",
    "us": "usa",
    "usa": "us",
    "united states": "us",
    "uk": "united kingdom",
    "gb": "united kingdom",
    "es": "spain",
    "spain": "es",
    "fr": "france",
    "france": "fr",
    "jp": "japan",
    "japan": "jp",
    "kr": "korea",
    "korea": "kr",
    "in": "india",
    "india": "in",
}


def _match_origin_and_factory(
    approved_items: list,
    country_of_origin: str,
    manufacturer_name: Optional[str] = None,
) -> bool:
    """
    Checks if country_of_origin or manufacturer_name matches any approved origin/factory.
    Matches against dicts: {'country': '...', 'factory': '...'} or plain strings.
    """
    if not approved_items:
        return False

    req_country = (country_of_origin or "").strip().lower()
    req_mfg = (manufacturer_name or "").strip().lower() if manufacturer_name else None
    req_alias = _COUNTRY_ALIASES.get(req_country)

    for item in approved_items:
        if isinstance(item, dict):
            item_country = str(item.get("country") or item.get("origin") or "").strip().lower()
            item_factory = str(item.get("factory") or item.get("manufacturer") or item.get("name") or "").strip().lower()

            # Country matching
            if req_country and item_country:
                if (
                    req_country == item_country
                    or (req_alias and req_alias == item_country)
                    or (_COUNTRY_ALIASES.get(item_country) == req_country)
                    or req_country in item_country
                    or item_country in req_country
                ):
                    return True

            # Manufacturer matching
            if req_mfg and item_factory:
                if (
                    req_mfg == item_factory
                    or req_mfg in item_factory
                    or item_factory in req_mfg
                ):
                    return True

        elif isinstance(item, str):
            item_str = item.strip().lower()
            if req_country and (
                req_country == item_str
                or (req_alias and req_alias == item_str)
                or (_COUNTRY_ALIASES.get(item_str) == req_country)
                or req_country in item_str
                or item_str in req_country
            ):
                return True
            if req_mfg and (
                req_mfg == item_str
                or req_mfg in item_str
                or item_str in req_mfg
            ):
                return True

    return False


def _match_hs_code(approved_hs_list: list, target_hs: str) -> bool:
    """Checks whether the target HS code or its prefix exists within approved HS codes."""
    if not approved_hs_list:
        return False
    clean_target = str(target_hs).replace(".", "").strip()
    for app in approved_hs_list:
        clean_app = str(app).replace(".", "").strip()
        if not clean_app:
            continue
        if clean_target == clean_app or clean_target.startswith(clean_app) or clean_app.startswith(clean_target):
            return True
    return False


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

def pre_acid_compliance_check(db: Session, request: PreAcidCheckRequest) -> PreAcidCheckResponse:
    """
    Evaluates Pre-ACID regulatory compliance for an import declaration.
    Verifies Ministerial Decree 43/2016 factory registration and GOEIC White List 770/2005.
    """
    alerts: List[ComplianceAlert] = []
    is_commercial = (request.import_purpose == "COMMERCIAL")

    # Fetch company registrations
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

    # Track overall regulatory coverage
    decree_43_needed_by_any = False
    decree_43_failed = False
    goeic_inspection_needed = False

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
                # Must have an active registration or grace period
                if not decree_43_reg or decree_43_reg.status not in ("ACTIVE", "GRACE_PERIOD"):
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
                    # Registration exists: Check origin / factory match
                    approved_origins = (
                        decree_43_reg.parsed_factories_and_origins
                        if hasattr(decree_43_reg, "parsed_factories_and_origins") and decree_43_reg.parsed_factories_and_origins
                        else _parse_json_list(decree_43_reg.approved_factories_and_origins)
                    )

                    origin_matches = _match_origin_and_factory(
                        approved_origins,
                        request.country_of_origin,
                        request.manufacturer_name,
                    )

                    if not origin_matches:
                        decree_43_failed = True
                        alerts.append(
                            ComplianceAlert(
                                level="ERROR",
                                code="ORIGIN_MISMATCH",
                                hs_code=hs_code,
                                message=f"Country of origin '{request.country_of_origin}' or manufacturer '{request.manufacturer_name}' is not approved under Decree 43 registration.",
                                message_ar=f"بلد المنشأ '{request.country_of_origin}' أو المصنع غير مدرج بقائمة المصانع والمناشئ المعتمدة بالقرار 43 للشركة.",
                            )
                        )
                    else:
                        # Check HS code match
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
                        else:
                            # Both origin and HS code match!
                            if decree_43_reg.status == "GRACE_PERIOD":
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

        # ─── B) GOEIC Inspection & White List 770 Check ────────────────────
        if tariff.subject_to_goeic_inspection:
            goeic_inspection_needed = True

            if white_list_reg and white_list_reg.status == "ACTIVE":
                alerts.append(
                    ComplianceAlert(
                        level="INFO",
                        code="WHITE_LIST_ACTIVE",
                        hs_code=hs_code,
                        message=f"Company is registered on GOEIC White List (Decree 770/2005): eligible for visual inspection release without routine laboratory sampling.",
                        message_ar=f"الشركة مدرجة بالقائمة البيضاء (قرار 770/2005): إفراج بفحص ظاهري فقط دون سحب عينات معملية روتينية.",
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
        decree_43_covered = bool(
            decree_43_reg and decree_43_reg.status in ("ACTIVE", "GRACE_PERIOD")
        )

    # White List privilege determination
    white_list_benefited = bool(
        goeic_inspection_needed
        and white_list_reg
        and white_list_reg.status == "ACTIVE"
    )

    return PreAcidCheckResponse(
        overall_status=overall_status,
        can_issue_acid=can_issue_acid,
        alerts=alerts,
        decree_43_covered=decree_43_covered,
        white_list_benefited=white_list_benefited,
    )
