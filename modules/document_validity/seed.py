"""Idempotent seed data for document validity rules and GAFTA member countries."""

from __future__ import annotations

from typing import Any, Dict, List

from sqlalchemy.orm import Session

from .model import DocumentValidityRule, GaftaMemberCountry
from .validators import NEWS_SOURCE_TAG

# All legal validity durations and effective dates remain NULL until verified by the owner.
DEFAULT_DOCUMENT_VALIDITY_RULES: List[Dict[str, Any]] = [
    {
        "rule_code": "COO_PREFERENTIAL_EUR1",
        "document_type": "COO",
        "rule_name_ar": "شهادة منشأ تفضيلية EUR.1",
        "rule_name_en": "EUR.1 Preferential Certificate of Origin",
        "validity_days": None,
        "validity_months": None,
        "basis_event": "ISSUE_DATE",
        "warning_days_before": None,
        "source_reference": "PENDING_OWNER_VERIFICATION",
        "effective_date": None,
        "verification_status": "TEMPORARY",
        "notes": "Pending owner verification of legal validity duration and effective date.",
    },
    {
        "rule_code": "COO_GAFTA_ARAB",
        "document_type": "COO",
        "rule_name_ar": "شهادة منشأ عربية (اتفاقية تيسير وتنمية التبادل التجاري)",
        "rule_name_en": "GAFTA Arab Certificate of Origin",
        "validity_days": None,
        "validity_months": None,
        "basis_event": "ISSUE_DATE",
        "warning_days_before": None,
        "source_reference": "PENDING_OWNER_VERIFICATION",
        "effective_date": None,
        "verification_status": "TEMPORARY",
        "notes": "Pending owner verification of legal validity duration and effective date.",
    },
    {
        "rule_code": "COO_STANDARD",
        "document_type": "COO",
        "rule_name_ar": "شهادة منشأ عادية",
        "rule_name_en": "Standard Certificate of Origin",
        "validity_days": None,
        "validity_months": None,
        "basis_event": "ISSUE_DATE",
        "warning_days_before": None,
        "source_reference": "PENDING_OWNER_VERIFICATION",
        "effective_date": None,
        "verification_status": "TEMPORARY",
        "notes": "Pending owner verification of legal validity duration and effective date.",
    },
    {
        "rule_code": "CARGO_INSURANCE_OPEN_POLICY",
        "document_type": "INSURANCE",
        "rule_name_ar": "وثيقة تأمين مفتوحة على البضائع",
        "rule_name_en": "Cargo Insurance Open Policy",
        "validity_days": None,
        "validity_months": None,
        "basis_event": "POLICY_ISSUE_DATE",
        "warning_days_before": None,
        "source_reference": "PENDING_OWNER_VERIFICATION",
        "effective_date": None,
        "verification_status": "TEMPORARY",
        "notes": "Uses explicit open_policy_valid_from / open_policy_valid_to; default warning window pending verification.",
    },
    {
        "rule_code": "INSPECTION_CERTIFICATE",
        "document_type": "INSPECTION",
        "rule_name_ar": "شهادة الفحص والمطابقة قبل الشحن",
        "rule_name_en": "Pre-Shipment Inspection & Conformity Certificate",
        "validity_days": None,
        "validity_months": None,
        "basis_event": "ISSUE_DATE",
        "warning_days_before": None,
        "source_reference": "PENDING_OWNER_VERIFICATION",
        "effective_date": None,
        "verification_status": "TEMPORARY",
        "notes": "Uses explicit expiry_date on the inspection certificate review session; default period pending verification.",
    },
]

# Exactly 20 GAFTA countries per owner specification (effective_date=None everywhere unknown).
DEFAULT_GAFTA_MEMBERS: List[Dict[str, Any]] = [
    {"country_code": "AE", "country_name_ar": "الإمارات العربية المتحدة", "country_name_en": "United Arab Emirates", "application_status": "APPLIED", "source_tag": None, "notes": None},
    {"country_code": "BH", "country_name_ar": "البحرين", "country_name_en": "Bahrain", "application_status": "APPLIED", "source_tag": None, "notes": None},
    {"country_code": "DZ", "country_name_ar": "الجزائر", "country_name_en": "Algeria", "application_status": "APPLIED", "source_tag": NEWS_SOURCE_TAG, "notes": "News source tag applied; requires official verification."},
    {"country_code": "EG", "country_name_ar": "مصر", "country_name_en": "Egypt", "application_status": "APPLIED", "source_tag": None, "notes": None},
    {"country_code": "IQ", "country_name_ar": "العراق", "country_name_en": "Iraq", "application_status": "APPLIED", "source_tag": None, "notes": None},
    {"country_code": "JO", "country_name_ar": "الأردن", "country_name_en": "Jordan", "application_status": "APPLIED", "source_tag": None, "notes": None},
    {"country_code": "KW", "country_name_ar": "الكويت", "country_name_en": "Kuwait", "application_status": "APPLIED", "source_tag": None, "notes": None},
    {"country_code": "LB", "country_name_ar": "لبنان", "country_name_en": "Lebanon", "application_status": "APPLIED", "source_tag": None, "notes": None},
    {"country_code": "LY", "country_name_ar": "ليبيا", "country_name_en": "Libya", "application_status": "APPLIED", "source_tag": None, "notes": None},
    {"country_code": "MA", "country_name_ar": "المغرب", "country_name_en": "Morocco", "application_status": "APPLIED", "source_tag": None, "notes": None},
    {"country_code": "MR", "country_name_ar": "موريتانيا", "country_name_en": "Mauritania", "application_status": "NOT_APPLIED", "source_tag": None, "notes": "Not applied under current owner baseline."},
    {"country_code": "OM", "country_name_ar": "عُمان", "country_name_en": "Oman", "application_status": "APPLIED", "source_tag": None, "notes": None},
    {"country_code": "PS", "country_name_ar": "فلسطين", "country_name_en": "Palestine", "application_status": "SPECIAL_TREATMENT", "source_tag": None, "notes": "Special treatment / unilateral preference; verify applicable customs rules."},
    {"country_code": "QA", "country_name_ar": "قطر", "country_name_en": "Qatar", "application_status": "APPLIED", "source_tag": None, "notes": None},
    {"country_code": "SA", "country_name_ar": "المملكة العربية السعودية", "country_name_en": "Saudi Arabia", "application_status": "APPLIED", "source_tag": None, "notes": None},
    {"country_code": "SD", "country_name_ar": "السودان", "country_name_en": "Sudan", "application_status": "APPLIED", "source_tag": None, "notes": None},
    {"country_code": "SO", "country_name_ar": "الصومال", "country_name_en": "Somalia", "application_status": "NOT_APPLIED", "source_tag": None, "notes": "Not applied under current owner baseline."},
    {"country_code": "SY", "country_name_ar": "سوريا", "country_name_en": "Syria", "application_status": "APPLIED", "source_tag": NEWS_SOURCE_TAG, "notes": "News source tag applied; requires official verification."},
    {"country_code": "TN", "country_name_ar": "تونس", "country_name_en": "Tunisia", "application_status": "APPLIED", "source_tag": None, "notes": None},
    {"country_code": "YE", "country_name_ar": "اليمن", "country_name_en": "Yemen", "application_status": "APPLIED", "source_tag": None, "notes": None},
]


def seed_document_validity(db: Session, *, actor: str = "system") -> Dict[str, int]:
    """Idempotently seed baseline document validity rules and 20 GAFTA countries.

    Never overwrites existing records so user edits and owner approvals are preserved.
    """
    existing_rule_codes = {
        row[0] for row in db.query(DocumentValidityRule.rule_code).all()
    }
    rules_created = 0
    rules_existing = 0
    for spec in DEFAULT_DOCUMENT_VALIDITY_RULES:
        if spec["rule_code"] in existing_rule_codes:
            rules_existing += 1
            continue
        db.add(
            DocumentValidityRule(
                **spec,
                is_active=True,
                created_by=actor,
                updated_by=actor,
            )
        )
        rules_created += 1

    existing_country_codes = {
        row[0] for row in db.query(GaftaMemberCountry.country_code).all()
    }
    gafta_created = 0
    gafta_existing = 0
    for spec in DEFAULT_GAFTA_MEMBERS:
        if spec["country_code"] in existing_country_codes:
            gafta_existing += 1
            continue
        db.add(
            GaftaMemberCountry(
                country_code=spec["country_code"],
                country_name_ar=spec["country_name_ar"],
                country_name_en=spec["country_name_en"],
                application_status=spec["application_status"],
                effective_date=None,
                source=None,
                source_tag=spec["source_tag"],
                verified_at=None,
                rule_status="TEMPORARY",
                free_zone_warning=True,
                requires_arab_coo_and_roo=True,
                notes=spec["notes"],
                is_active=True,
                created_by=actor,
                updated_by=actor,
            )
        )
        gafta_created += 1

    if rules_created > 0 or gafta_created > 0:
        db.commit()

    return {
        "rules_created": rules_created,
        "rules_existing": rules_existing,
        "gafta_created": gafta_created,
        "gafta_existing": gafta_existing,
    }
