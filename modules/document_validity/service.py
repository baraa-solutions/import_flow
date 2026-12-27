"""Service layer for document validity rules, GAFTA engine, reporting, and Excel export."""

from __future__ import annotations

import io
from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from sqlalchemy.orm import Session

from modules.audit_logs.service import AuditLogService

from .model import DocumentValidityRule, GaftaMemberCountry
from .repository import DocumentValidityRepository
from .schemas import (
    DocumentValidityReportItem,
    DocumentValidityReportResponse,
    DocumentValidityReportSummary,
    DocumentValidityRuleCreate,
    DocumentValidityRuleUpdate,
    GaftaEvaluateRequest,
    GaftaEvaluateResponse,
    GaftaMemberUpdate,
)
from .seed import seed_document_validity
from .validators import (
    DEFAULT_WARNING_DAYS,
    LEGACY_UNSPECIFIED_AR,
    NEWS_SOURCE_TAG,
    compute_expiry_from_duration,
    dv_error,
    ensure_owner_approved_for_confirmation,
    evaluate_validity_status,
    normalize_country_code,
)

STATUS_LABELS_AR = {
    "VALID": "ساري",
    "EXPIRING_SOON": "قارب على الانتهاء",
    "EXPIRED": "منتهي الصلاحية",
    "MISSING_DATE": "تاريخ مفقود",
}

DOC_TYPE_LABELS_AR = {
    "COO": "شهادة منشأ",
    "INSURANCE": "تأمين البضائع",
    "INSPECTION": "شهادة فحص ومطابقة",
}


def _iso(value: Any) -> Any:
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return value


def _rule_snapshot(rule: DocumentValidityRule) -> Dict[str, Any]:
    return {
        "rule_id": rule.rule_id,
        "rule_code": rule.rule_code,
        "document_type": rule.document_type,
        "rule_name_ar": rule.rule_name_ar,
        "rule_name_en": rule.rule_name_en,
        "validity_days": rule.validity_days,
        "validity_months": rule.validity_months,
        "basis_event": rule.basis_event,
        "warning_days_before": rule.warning_days_before,
        "source_reference": rule.source_reference,
        "effective_date": _iso(rule.effective_date),
        "verification_status": rule.verification_status,
        "notes": rule.notes,
        "is_active": rule.is_active,
    }


def _gafta_snapshot(member: GaftaMemberCountry) -> Dict[str, Any]:
    return {
        "id": member.id,
        "country_code": member.country_code,
        "country_name_ar": member.country_name_ar,
        "country_name_en": member.country_name_en,
        "application_status": member.application_status,
        "effective_date": _iso(member.effective_date),
        "source": member.source,
        "source_tag": member.source_tag,
        "verified_at": _iso(member.verified_at),
        "rule_status": member.rule_status,
        "free_zone_warning": member.free_zone_warning,
        "requires_arab_coo_and_roo": member.requires_arab_coo_and_roo,
        "notes": member.notes,
        "is_active": member.is_active,
    }


class DocumentValidityService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = DocumentValidityRepository(db)
        self.audit = AuditLogService(db)

    # ── Document Validity Rules ──────────────────────────────────────────────

    def list_rules(self, *, include_inactive: bool = False) -> Dict[str, Any]:
        items = self.repo.list_rules(include_inactive=include_inactive)
        return {"items": items, "total": len(items)}

    def create_rule(
        self,
        payload: DocumentValidityRuleCreate,
        *,
        performed_by: str,
        is_owner: bool = False,
    ) -> DocumentValidityRule:
        if self.repo.get_rule_by_code(payload.rule_code) is not None:
            raise dv_error(409, "DOC_VALIDITY_RULE_EXISTS")

        ensure_owner_approved_for_confirmation(
            current_status=None,
            target_status=payload.verification_status,
            owner_approved=payload.owner_approved,
            is_owner=is_owner,
        )

        rule = DocumentValidityRule(
            rule_code=payload.rule_code,
            document_type=payload.document_type,
            rule_name_ar=payload.rule_name_ar,
            rule_name_en=payload.rule_name_en,
            validity_days=payload.validity_days,
            validity_months=payload.validity_months,
            basis_event=payload.basis_event,
            warning_days_before=payload.warning_days_before,
            source_reference=payload.source_reference,
            effective_date=payload.effective_date,
            verification_status=payload.verification_status,
            notes=payload.notes,
            is_active=payload.is_active,
            created_by=performed_by,
            updated_by=performed_by,
        )
        rule = self.repo.add_rule(rule)
        self.audit.log_activity(
            entity_type="DocumentValidityRule",
            entity_id=int(rule.rule_id),
            entity_code=rule.rule_code,
            action="CREATE",
            performed_by=performed_by,
            old_data=None,
            new_data=_rule_snapshot(rule),
        )
        return rule

    def update_rule(
        self,
        rule_id: int,
        payload: DocumentValidityRuleUpdate,
        *,
        performed_by: str,
        is_owner: bool = False,
    ) -> DocumentValidityRule:
        rule = self.repo.get_rule_by_id(rule_id)
        if rule is None:
            raise dv_error(404, "DOC_VALIDITY_RULE_NOT_FOUND")

        update_data = payload.model_dump(exclude_unset=True)
        owner_approved = bool(update_data.pop("owner_approved", False))

        new_code = update_data.get("rule_code")
        if new_code and new_code != rule.rule_code:
            existing = self.repo.get_rule_by_code(new_code)
            if existing is not None and existing.rule_id != rule.rule_id:
                raise dv_error(409, "DOC_VALIDITY_RULE_EXISTS")

        target_status = update_data.get("verification_status", rule.verification_status)
        ensure_owner_approved_for_confirmation(
            current_status=rule.verification_status,
            target_status=target_status,
            owner_approved=owner_approved,
            is_owner=is_owner,
            mutating_confirmed=True,
        )

        old_data = _rule_snapshot(rule)
        for field_name, field_value in update_data.items():
            setattr(rule, field_name, field_value)
        rule.updated_by = performed_by
        rule = self.repo.save_rule(rule)

        self.audit.log_activity(
            entity_type="DocumentValidityRule",
            entity_id=int(rule.rule_id),
            entity_code=rule.rule_code,
            action="UPDATE",
            performed_by=performed_by,
            old_data=old_data,
            new_data=_rule_snapshot(rule),
        )
        return rule

    def soft_delete_rule(
        self,
        rule_id: int,
        *,
        performed_by: str,
        is_owner: bool = False,
        owner_approved: bool = False,
    ) -> DocumentValidityRule:
        rule = self.repo.get_rule_by_id(rule_id)
        if rule is None:
            raise dv_error(404, "DOC_VALIDITY_RULE_NOT_FOUND")

        ensure_owner_approved_for_confirmation(
            current_status=rule.verification_status,
            target_status=rule.verification_status,
            owner_approved=owner_approved,
            is_owner=is_owner,
            mutating_confirmed=True,
        )

        old_data = _rule_snapshot(rule)
        rule.is_active = False
        rule.updated_by = performed_by
        rule = self.repo.save_rule(rule)

        self.audit.log_activity(
            entity_type="DocumentValidityRule",
            entity_id=int(rule.rule_id),
            entity_code=rule.rule_code,
            action="DELETE",
            performed_by=performed_by,
            old_data=old_data,
            new_data=_rule_snapshot(rule),
        )
        return rule

    # ── GAFTA Member Countries & Evaluator ───────────────────────────────────

    def list_gafta_members(self, *, include_inactive: bool = False) -> Dict[str, Any]:
        items = self.repo.list_gafta_members(include_inactive=include_inactive)
        return {"items": items, "total": len(items)}

    def update_gafta_member(
        self,
        country_code: str,
        payload: GaftaMemberUpdate,
        *,
        performed_by: str,
        is_owner: bool = False,
    ) -> GaftaMemberCountry:
        norm_code = normalize_country_code(country_code)
        member = self.repo.get_gafta_member_by_code(norm_code)
        if member is None:
            raise dv_error(404, "GAFTA_COUNTRY_NOT_FOUND")

        update_data = payload.model_dump(exclude_unset=True)
        owner_approved = bool(update_data.pop("owner_approved", False))

        target_status = update_data.get("rule_status", member.rule_status)
        ensure_owner_approved_for_confirmation(
            current_status=member.rule_status,
            target_status=target_status,
            owner_approved=owner_approved,
            is_owner=is_owner,
            mutating_confirmed=True,
        )
        if (
            member.rule_status == "TEMPORARY"
            and target_status == "CONFIRMED"
            and "verified_at" not in update_data
        ):
            update_data["verified_at"] = datetime.now(timezone.utc)

        old_data = _gafta_snapshot(member)
        for field_name, field_value in update_data.items():
            setattr(member, field_name, field_value)
        member.updated_by = performed_by
        member = self.repo.save_gafta_member(member)

        self.audit.log_activity(
            entity_type="GaftaMemberCountry",
            entity_id=int(member.id if member.id is not None else 0),
            entity_code=member.country_code,
            action="UPDATE",
            performed_by=performed_by,
            old_data=old_data,
            new_data=_gafta_snapshot(member),
        )
        return member

    def evaluate_gafta(self, payload: GaftaEvaluateRequest) -> GaftaEvaluateResponse:
        norm_code = normalize_country_code(payload.country_code)
        member = self.repo.get_gafta_member_by_code(norm_code)
        if member is None:
            raise dv_error(404, "GAFTA_COUNTRY_NOT_FOUND")

        warnings: List[str] = []
        eligible = True

        if member.application_status == "NOT_APPLIED":
            eligible = False
            warnings.append(
                f"اتفاقية منطقة التجارة الحرة العربية الكبرى (GAFTA) غير مطبقة مع {member.country_name_ar}."
            )
        elif member.application_status == "SPECIAL_TREATMENT":
            warnings.append(
                f"{member.country_name_ar} تخضع لمعاملة خاصة (تفضيل أحادي الجانب)؛ يجب التحقق من الضوابط الجمركية السارية قبل الإعفاء."
            )

        if member.source_tag == NEWS_SOURCE_TAG:
            warnings.append(
                f"حالة التطبيق لدولة {member.country_name_ar} تحمل وسم ({NEWS_SOURCE_TAG}) وتستلزم تحققاً رسمياً من المنشورات الجمركية."
            )
        elif member.source_tag:
            warnings.append(
                f"وسم المصدر لدولة {member.country_name_ar}: {member.source_tag}."
            )

        if member.rule_status == "TEMPORARY":
            warnings.append(
                "قاعدة الدولة لا تزال بحالة TEMPORARY وتنتظر اعتماد المالك قبل الاعتماد النهائي."
            )

        if payload.is_free_zone:
            eligible = False
            warnings.append(
                "الشحنة واردة من/عبر منطقة حرة: لا يُطبق الإعفاء الجمركي التلقائي ويلزم التحقق من عدم فقدان شرط المنشأ المباشر."
            )

        if not payload.has_valid_arab_coo:
            eligible = False
            warnings.append(
                "لا توجد شهادة منشأ عربية سارية ومعتمدة؛ لا يجوز منح إعفاء GAFTA."
            )

        if not payload.meets_rules_of_origin:
            eligible = False
            warnings.append(
                "شروط وقواعد المنشأ العربية غير مستوفاة؛ لا يجوز منح إعفاء GAFTA."
            )

        if member.application_status == "NOT_APPLIED":
            reason_ar = f"غير مؤهلة للإعفاء: اتفاقية GAFTA غير مطبقة مع {member.country_name_ar}."
        elif member.application_status == "SPECIAL_TREATMENT":
            if eligible:
                reason_ar = (
                    f"{member.country_name_ar} تخضع لمعاملة خاصة (تفضيل أحادي الجانب)؛ "
                    "الشروط الأساسية مستوفاة مبدئياً ويلزم مراجعة الاعتماد الجمركي."
                )
            else:
                reason_ar = (
                    f"{member.country_name_ar} تخضع لمعاملة خاصة (تفضيل أحادي الجانب)، "
                    "وغير مؤهلة للإعفاء حالياً بسبب التحذيرات المذكورة."
                )
        elif eligible:
            reason_ar = f"مؤهلة مبدئياً للإعفاء ضمن اتفاقية GAFTA لدولة {member.country_name_ar}."
        else:
            reason_ar = (
                f"غير مؤهلة للإعفاء ضمن اتفاقية GAFTA لدولة {member.country_name_ar} "
                "بسبب عدم استيفاء أحد الشروط الإلزامية."
            )

        return GaftaEvaluateResponse(
            country_code=member.country_code,
            application_status=member.application_status,
            rule_status=member.rule_status,
            source_tag=member.source_tag,
            effective_date=member.effective_date,
            eligible_for_exemption=eligible,
            warnings=warnings,
            reason_ar=reason_ar,
        )

    # ── Validity Report & Excel Export ───────────────────────────────────────

    def _active_rule_map(self) -> Dict[str, DocumentValidityRule]:
        rules = self.repo.list_rules(include_inactive=False)
        rule_map: Dict[str, DocumentValidityRule] = {}
        for rule in rules:
            rule_map.setdefault(rule.rule_code.upper(), rule)
            rule_map.setdefault(rule.document_type.upper(), rule)
        return rule_map

    def _pick_coo_rule(
        self,
        certificate_type: Optional[str],
        rule_map: Dict[str, DocumentValidityRule],
    ) -> Optional[DocumentValidityRule]:
        ctype = (certificate_type or "").upper()
        if "EUR" in ctype and "COO_PREFERENTIAL_EUR1" in rule_map:
            return rule_map["COO_PREFERENTIAL_EUR1"]
        if ("GAFTA" in ctype or "ARAB" in ctype) and "COO_GAFTA_ARAB" in rule_map:
            return rule_map["COO_GAFTA_ARAB"]
        return rule_map.get("COO_STANDARD") or rule_map.get("COO")

    def build_report(
        self,
        *,
        status_filter: Optional[str] = None,
        document_type_filter: Optional[str] = None,
        search: Optional[str] = None,
        today: Optional[date] = None,
    ) -> DocumentValidityReportResponse:
        ref_today = today or date.today()
        rule_map = self._active_rule_map()
        items: List[DocumentValidityReportItem] = []

        # 1. Certificate of Origin review sessions
        for coo, imp in self.repo.list_active_coo_sessions():
            rule = self._pick_coo_rule(coo.certificate_type, rule_map)
            warning_days = (
                rule.warning_days_before
                if rule and rule.warning_days_before is not None
                else DEFAULT_WARNING_DAYS
            )
            reference_date = (
                coo.certification_date
                or coo.invoice_date
                or coo.exporter_declaration_date
            )
            expiry_date = (
                compute_expiry_from_duration(
                    reference_date,
                    rule.validity_days if rule else None,
                    rule.validity_months if rule else None,
                )
                if rule
                else None
            )
            v_status, days_remaining = evaluate_validity_status(
                expiry_date, today=ref_today, warning_days=warning_days
            )
            warnings: List[str] = []
            if expiry_date is None:
                warnings.append("مدة/تاريخ انتهاء شهادة المنشأ غير محدد؛ تحقق من القاعدة المعتمدة.")
            if (coo.certificate_type or "").upper().startswith("EUR") and coo.eur1_revised_rules is None:
                warnings.append("حقل القواعد المعدلة لـ EUR.1 غير محدد.")

            items.append(
                DocumentValidityReportItem(
                    import_file_id=coo.import_file_id,
                    import_file_code=imp.import_file_code if imp else None,
                    document_type="COO",
                    document_number=coo.certificate_number or coo.coo_review_code,
                    stage_code=imp.current_step_code if imp else None,
                    reference_date=reference_date,
                    expiry_date=expiry_date,
                    days_remaining=days_remaining,
                    validity_status=v_status,
                    originating_request_code=None,
                    is_legacy_unlinked_inspection=False,
                    verification_status=rule.verification_status if rule else None,
                    warnings=warnings,
                )
            )

        # 2. Cargo Insurance certificates (open policy & policy issue date)
        ins_rule = rule_map.get("CARGO_INSURANCE_OPEN_POLICY") or rule_map.get("INSURANCE")
        ins_warning_days = (
            ins_rule.warning_days_before
            if ins_rule and ins_rule.warning_days_before is not None
            else DEFAULT_WARNING_DAYS
        )
        for cert, imp in self.repo.list_active_insurance_certificates():
            reference_date = (
                cert.policy_issue_date
                or cert.open_policy_valid_from
                or (cert.issued_at.date() if cert.issued_at else None)
            )
            expiry_date = cert.open_policy_valid_to
            if expiry_date is None and ins_rule is not None:
                expiry_date = compute_expiry_from_duration(
                    reference_date,
                    ins_rule.validity_days,
                    ins_rule.validity_months,
                )
            v_status, days_remaining = evaluate_validity_status(
                expiry_date, today=ref_today, warning_days=ins_warning_days
            )
            warnings = []
            if cert.open_policy_valid_from and cert.open_policy_valid_to and cert.open_policy_valid_to < cert.open_policy_valid_from:
                warnings.append("تاريخ انتهاء الوثيقة المفتوحة يسبق تاريخ بدايتها.")
            if expiry_date is None:
                warnings.append("تاريخ انتهاء وثيقة التأمين غير محدد.")

            items.append(
                DocumentValidityReportItem(
                    import_file_id=cert.import_file_id,
                    import_file_code=imp.import_file_code if imp else None,
                    document_type="INSURANCE",
                    document_number=cert.policy_number or cert.certificate_code,
                    stage_code=imp.current_step_code if imp else None,
                    reference_date=reference_date,
                    expiry_date=expiry_date,
                    days_remaining=days_remaining,
                    validity_status=v_status,
                    originating_request_code=None,
                    is_legacy_unlinked_inspection=False,
                    verification_status=ins_rule.verification_status if ins_rule else None,
                    warnings=warnings,
                )
            )

        # 3. Inspection certificate review sessions
        insp_rule = rule_map.get("INSPECTION_CERTIFICATE") or rule_map.get("INSPECTION")
        insp_warning_days = (
            insp_rule.warning_days_before
            if insp_rule and insp_rule.warning_days_before is not None
            else DEFAULT_WARNING_DAYS
        )
        for insp, imp in self.repo.list_active_inspection_sessions():
            reference_date = insp.issue_date
            expiry_date = insp.expiry_date
            if expiry_date is None and insp_rule is not None:
                expiry_date = compute_expiry_from_duration(
                    reference_date,
                    insp_rule.validity_days,
                    insp_rule.validity_months,
                )
            v_status, days_remaining = evaluate_validity_status(
                expiry_date, today=ref_today, warning_days=insp_warning_days
            )
            warnings = []
            if insp.inspection_request_id is None:
                originating_code = LEGACY_UNSPECIFIED_AR
                warnings.append("جلسة فحص قديمة غير مرتبطة بطلب فحص أصلي (غير محدد).")
            else:
                originating_code = insp.originating_request_code or LEGACY_UNSPECIFIED_AR
            if expiry_date is None:
                warnings.append("تاريخ انتهاء شهادة الفحص غير محدد.")

            items.append(
                DocumentValidityReportItem(
                    import_file_id=insp.import_file_id,
                    import_file_code=imp.import_file_code if imp else None,
                    document_type="INSPECTION",
                    document_number=insp.certificate_number or insp.inspection_review_code,
                    stage_code=imp.current_step_code if imp else None,
                    reference_date=reference_date,
                    expiry_date=expiry_date,
                    days_remaining=days_remaining,
                    validity_status=v_status,
                    originating_request_code=originating_code,
                    is_legacy_unlinked_inspection=(insp.inspection_request_id is None),
                    verification_status=insp_rule.verification_status if insp_rule else None,
                    warnings=warnings,
                )
            )

        # Apply optional filters
        norm_status = (status_filter or "").strip().upper()
        norm_doc_type = (document_type_filter or "").strip().upper()
        norm_search = (search or "").strip().lower()

        filtered: List[DocumentValidityReportItem] = []
        for item in items:
            if norm_status and item.validity_status.upper() != norm_status:
                continue
            if norm_doc_type and item.document_type.upper() != norm_doc_type:
                continue
            if norm_search:
                haystack = " ".join(
                    part
                    for part in (
                        item.import_file_code or "",
                        item.document_number or "",
                        item.document_type or "",
                        item.stage_code or "",
                        item.originating_request_code or "",
                    )
                    if part
                ).lower()
                if norm_search not in haystack:
                    continue
            filtered.append(item)

        summary = DocumentValidityReportSummary(
            total=len(filtered),
            valid=sum(1 for i in filtered if i.validity_status == "VALID"),
            expiring_soon=sum(1 for i in filtered if i.validity_status == "EXPIRING_SOON"),
            expired=sum(1 for i in filtered if i.validity_status == "EXPIRED"),
            missing_date=sum(1 for i in filtered if i.validity_status == "MISSING_DATE"),
            unspecified_legacy_inspection=sum(
                1
                for i in filtered
                if i.document_type == "INSPECTION"
                and i.originating_request_code == LEGACY_UNSPECIFIED_AR
            ),
        )
        return DocumentValidityReportResponse(summary=summary, items=filtered)

    def export_report_excel(
        self,
        *,
        status_filter: Optional[str] = None,
        document_type_filter: Optional[str] = None,
        search: Optional[str] = None,
        today: Optional[date] = None,
    ) -> bytes:
        ref_today = today or date.today()
        report = self.build_report(
            status_filter=status_filter,
            document_type_filter=document_type_filter,
            search=search,
            today=ref_today,
        )

        wb = Workbook()
        header_fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
        header_font = Font(bold=True, color="FFFFFF")
        center = Alignment(horizontal="center", vertical="center")
        right = Alignment(horizontal="right", vertical="center", wrap_text=True)

        # Summary Sheet
        ws_summary = wb.active
        ws_summary.title = "الملخص"
        ws_summary.sheet_view.rightToLeft = True
        ws_summary.append(["المؤشر", "القيمة"])
        for cell in ws_summary[1]:
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = center

        summary_rows = [
            ("تاريخ التقرير", ref_today.isoformat()),
            ("إجمالي المستندات", report.summary.total),
            ("ساري", report.summary.valid),
            ("قارب على الانتهاء", report.summary.expiring_soon),
            ("منتهي الصلاحية", report.summary.expired),
            ("تاريخ مفقود", report.summary.missing_date),
            ("فحص قديم بدون طلب (غير محدد)", report.summary.unspecified_legacy_inspection),
        ]
        for label, value in summary_rows:
            ws_summary.append([label, value])
            ws_summary.cell(row=ws_summary.max_row, column=1).alignment = right
            ws_summary.cell(row=ws_summary.max_row, column=2).alignment = center

        ws_summary.column_dimensions["A"].width = 34
        ws_summary.column_dimensions["B"].width = 20

        # Details Sheet
        ws_details = wb.create_sheet(title="تقرير الصلاحية")
        ws_details.sheet_view.rightToLeft = True
        headers = [
            "كود ملف الاستيراد",
            "نوع المستند",
            "رقم المستند",
            "المرحلة",
            "تاريخ المرجع",
            "تاريخ الانتهاء",
            "الأيام المتبقية",
            "حالة الصلاحية",
            "كود طلب الفحص",
            "التنبيهات",
        ]
        ws_details.append(headers)
        for col_idx in range(1, len(headers) + 1):
            cell = ws_details.cell(row=1, column=col_idx)
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = center

        def _sanitize_excel_cell(value: Any) -> Any:
            if isinstance(value, str) and value and value[0] in ("=", "+", "-", "@", "\t", "\r"):
                return "'" + value
            return value

        for item in report.items:
            ws_details.append(
                [
                    _sanitize_excel_cell(item.import_file_code or ""),
                    DOC_TYPE_LABELS_AR.get(item.document_type, item.document_type),
                    _sanitize_excel_cell(item.document_number or ""),
                    _sanitize_excel_cell(item.stage_code or ""),
                    item.reference_date.isoformat() if item.reference_date else "",
                    item.expiry_date.isoformat() if item.expiry_date else "",
                    item.days_remaining if item.days_remaining is not None else "",
                    STATUS_LABELS_AR.get(item.validity_status, item.validity_status),
                    _sanitize_excel_cell(item.originating_request_code or ""),
                    _sanitize_excel_cell(" | ".join(item.warnings)),
                ]
            )

        widths = [20, 18, 22, 16, 15, 15, 14, 18, 18, 48]
        for idx, width in enumerate(widths, start=1):
            ws_details.column_dimensions[get_column_letter(idx)].width = width

        buffer = io.BytesIO()
        wb.save(buffer)
        return buffer.getvalue()

    # ── Seeding ──────────────────────────────────────────────────────────────

    def seed(self, *, performed_by: str) -> Dict[str, int]:
        return seed_document_validity(self.db, actor=performed_by)
