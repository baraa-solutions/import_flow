"""
Smart Alerts & Expiry Checker Engine
Comprehensive proactive monitoring for Egyptian Customs, Freight Logistics, and Import Finance Operations.
"""

import logging
from datetime import date, datetime, timezone, timedelta
from decimal import Decimal, ROUND_HALF_UP
from typing import List, Optional
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

from modules.common.decimal_money import to_decimal, q_money

from modules.import_companies.model import ImportCompany
from modules.import_documentation.model import AcidRegistrationSession, BankingDocumentSession
from modules.import_files.model import ImportFile
from modules.cargox.model import CargoXEnvelope
from modules.original_documents_collection.model import OriginalDocumentsCollectionSession
from modules.import_requirements.model import ImportRequirementAssessment
from modules.demurrage_detention.model import DemurrageTracking
from modules.financial_settlement.model import LandedCostSettlementRecord
from modules.currencies.model import Currency, ExchangeRate
from modules.common import enum_codes
from modules.common.system_messages import SysMsg, msg
from .repository import NotificationRepository
from .schemas import NotificationCreate


def _iso(value) -> Optional[str]:
    """ISO date string for a ``*_date`` message param (params must be JSON primitives)."""
    if value is None:
        return None
    return value.isoformat() if hasattr(value, "isoformat") else str(value)


def _coded_notification(
    m: SysMsg,
    *,
    severity: str,
    category: str,
    entity_type: str,
    entity_id: int,
    target_role: str = "ALL",
) -> NotificationCreate:
    """System notification stored as a message code; title/message get the English render."""
    return NotificationCreate(
        msg_code=m.code,
        msg_params=m.params,
        severity=severity,
        category=category,
        entity_type=entity_type,
        entity_id=entity_id,
        target_role=target_role,
    )


class ExpiryCheckerService:
    """
    Unified Proactive Alert & Expiry Checker Engine.
    Executes all 9 alert workflows across the ImportFlow ERP lifecycle.
    """

    def __init__(self, db: Session):
        self.db = db
        self.repo = NotificationRepository(db)

    def check_all_expiries(self) -> List[NotificationCreate]:
        """
        Runs all alert and expiry checks, generates notifications,
        and returns the list of newly created notifications.
        """
        new_notifications: List[NotificationCreate] = []

        # 1. Import Companies Master Expiries (Importer Card, Commercial Reg)
        new_notifications.extend(self._check_company_expiries())

        # 2. Nafeza ACID 30-Day Expiry Window
        new_notifications.extend(self._check_acid_expiries())

        # 3. CargoX Document Upload Watchdog
        new_notifications.extend(self._check_cargox_upload_alerts())

        # 4. Bank Form 4 Pending Watchdog
        new_notifications.extend(self._check_bank_form4_alerts())

        # 5. Empty Container Return / Detention Risk Watchdog
        new_notifications.extend(self._check_empty_container_detention_alerts())

        # 6. Original Documents Courier Tracking Watchdog
        new_notifications.extend(self._check_courier_tracking_alerts())

        # 7. Regulatory Inspection & Prior Approval Certificate Watchdog
        new_notifications.extend(self._check_regulatory_inspection_alerts())

        # 8. Budget & Landed Cost Variance Watchdog
        new_notifications.extend(self._check_budget_variance_alerts())

        # 9. Customs Exchange Rate Fluctuation Watchdog
        new_notifications.extend(self._check_currency_fluctuation_alerts())

        # CL-006 ── 10. Active Demurrage Charges Alert (غرامات أرضيات نشطة)
        new_notifications.extend(self._check_active_demurrage_alerts())

        # CL-006 ── 11. Demurrage Free-Time Warning (72-hour window)
        new_notifications.extend(self._check_demurrage_freetime_warning())

        # CL-006 ── 12. Incomplete Documents on Arrived Shipments
        new_notifications.extend(self._check_incomplete_docs_alerts())

        # CL-006 ── 13. ETA < 48 Hours without Open Customs Clearance
        new_notifications.extend(self._check_eta_customs_readiness_alerts())

        # 14. Checklist Gatekeeper & Pending Mandatory Items
        new_notifications.extend(self._check_checklist_gatekeeper_alerts())

        # 15. ETA vs Port Arrival Checklist Readiness
        new_notifications.extend(self._check_eta_checklist_readiness_alerts())

        # 16. Proactive COO Supplier Request Watchdog (WP-2C-2)
        new_notifications.extend(self._check_coo_request_alerts())

        # 17. Unified Certificates Expiry Watchdog (G-39)
        new_notifications.extend(self._check_certificate_expiries())

        # 18. PO Payment Installment Overdue Watchdog (D01)
        new_notifications.extend(self._check_po_installment_overdue_alerts())

        # 19. Pre-Shipment Inspection Daily Single-Slot Dedup Watchdog (D04)
        new_notifications.extend(self._check_preshipment_inspection_daily_alerts())

        # 20. 48-Hour Task Due Reminders & Idempotent Manager Morning Digest (D22/D23)
        try:
            from .morning_digest_service import (
                build_manager_morning_digest,
                check_48h_task_reminders,
            )

            new_notifications.extend(check_48h_task_reminders(self.db))
            build_manager_morning_digest(self.db, target_role="MANAGER")
        except Exception:  # noqa: BLE001
            self.db.rollback()
            logger.warning("Morning digest / 48h reminder hook failed during expiry check", exc_info=True)

        return new_notifications

    # ─── 1. Company Expiries ──────────────────────────────────────────────────

    def _check_company_expiries(self) -> List[NotificationCreate]:
        new_notifications = []
        today = date.today()

        companies = self.db.query(ImportCompany).filter(ImportCompany.is_active == True).all()
        for company in companies:
            # Importer ID Expiry
            if company.importer_id_expiry:
                days_left = (company.importer_id_expiry - today).days
                if days_left <= 30:
                    severity = "CRITICAL" if days_left <= 7 else "WARNING"
                    category = "COMPANY_EXPIRY_IMP_ID"
                    if not self.repo.exists_active_for_entity("ImportCompany", company.company_id, category):
                        schema = _coded_notification(
                            msg(
                                "NOTIF_COMPANY_IMPORTER_ID_EXPIRY",
                                company_name=company.importer_name,
                                importer_id=company.importer_id,
                                days_left=days_left,
                                expiry_date=_iso(company.importer_id_expiry),
                            ),
                            severity=severity,
                            category=category,
                            entity_type="ImportCompany",
                            entity_id=company.company_id,
                            target_role="ALL",
                        )
                        created = self.repo.create(schema)
                        new_notifications.append(created)

            # Commercial Registration Expiry
            if company.registration_expiry:
                days_left = (company.registration_expiry - today).days
                if days_left <= 30:
                    severity = "CRITICAL" if days_left <= 7 else "WARNING"
                    category = "COMPANY_EXPIRY_REG"
                    if not self.repo.exists_active_for_entity("ImportCompany", company.company_id, category):
                        schema = _coded_notification(
                            msg(
                                "NOTIF_COMPANY_REGISTRATION_EXPIRY",
                                company_name=company.importer_name,
                                registration_number=company.registration_number,
                                days_left=days_left,
                                expiry_date=_iso(company.registration_expiry),
                            ),
                            severity=severity,
                            category=category,
                            entity_type="ImportCompany",
                            entity_id=company.company_id,
                            target_role="ALL",
                        )
                        created = self.repo.create(schema)
                        new_notifications.append(created)

        return new_notifications

    # ─── 2. ACID Expiries ─────────────────────────────────────────────────────

    def _check_acid_expiries(self) -> List[NotificationCreate]:
        new_notifications = []
        today = date.today()

        acid_sessions = self.db.query(AcidRegistrationSession).filter(
            AcidRegistrationSession.is_active == True,
            AcidRegistrationSession.status.in_(["ACID Issued", "Issued", "Verified", "Generated", "Discrepancy_Accepted"])
        ).all()

        processed_file_ids = set()

        for acid in acid_sessions:
            if acid.expiry_date:
                days_left = (acid.expiry_date - today).days
                if days_left <= 14:
                    severity = "CRITICAL" if days_left <= 3 else "WARNING"
                    if not self.repo.exists_active_for_entity("AcidRegistrationSession", acid.acid_id, "ACID_EXPIRY"):
                        schema = _coded_notification(
                            msg(
                                "NOTIF_ACID_REQUEST_EXPIRY",
                                acid_number=acid.acid_number,
                                days_left=days_left,
                                expiry_date=_iso(acid.expiry_date),
                            ),
                            severity=severity,
                            category="ACID_EXPIRY",
                            entity_type="AcidRegistrationSession",
                            entity_id=acid.acid_id,
                            target_role="ALL",
                        )
                        created = self.repo.create(schema)
                        new_notifications.append(created)
            if acid.import_file_id:
                processed_file_ids.add(acid.import_file_id)

        # Also inspect active import files with acid_number not yet released
        files_with_acid = self.db.query(ImportFile).filter(
            ImportFile.is_active == True,
            ImportFile.is_customs_released == False,
            ImportFile.acid_number != None,
            ImportFile.acid_expiry_date != None,
        ).all()

        for imp in files_with_acid:
            if imp.import_file_id in processed_file_ids:
                continue
            days_left = (imp.acid_expiry_date - today).days
            if days_left <= 14:
                severity = "CRITICAL" if days_left <= 3 else "WARNING"
                if not self.repo.exists_active_for_entity("ImportFile", imp.import_file_id, "ACID_EXPIRY"):
                    file_code = imp.import_file_code or imp.custom_file_number or f"IMP-{imp.import_file_id}"
                    schema = _coded_notification(
                        msg(
                            "NOTIF_IMPORT_FILE_ACID_EXPIRY",
                            import_file_code=file_code,
                            acid_number=imp.acid_number,
                            days_left=days_left,
                            expiry_date=_iso(imp.acid_expiry_date),
                        ),
                        severity=severity,
                        category="ACID_EXPIRY",
                        entity_type="ImportFile",
                        entity_id=imp.import_file_id,
                        target_role="LOGISTICS_OFFICER",
                    )
                    created = self.repo.create(schema)
                    new_notifications.append(created)

        return new_notifications

    # ─── 3. CargoX Upload Watchdog ───────────────────────────────────────────

    def _check_cargox_upload_alerts(self) -> List[NotificationCreate]:
        """
        Alerts when shipment is in transit or approaching arrival (ETA <= 7 days)
        and no approved / transferred CargoX envelope exists.
        """
        new_notifications = []
        today = date.today()

        active_files = self.db.query(ImportFile).filter(
            ImportFile.status.in_(["Open", "In Progress"]),
            ImportFile.is_customs_released == False,
            ImportFile.required_eta != None,
        ).all()

        for file in active_files:
            days_to_eta = (file.required_eta - today).days
            if 0 <= days_to_eta <= 7:
                # Check if CargoX envelope uploaded or approved
                envelope = self.db.query(CargoXEnvelope).filter(
                    CargoXEnvelope.import_file_id == file.import_file_id,
                    CargoXEnvelope.status.in_(["UPLOADED_BY_SUPPLIER", "SEALED_AND_TRANSFERRED", "ACCEPTED_BY_CUSTOMS"]),
                ).first()

                if not envelope:
                    severity = "CRITICAL" if days_to_eta <= 3 else "WARNING"
                    category = "CARGOX_UPLOAD_PENDING"
                    if not self.repo.exists_active_for_entity("ImportFile", file.import_file_id, category):
                        file_code = file.custom_file_number or file.import_file_code
                        schema = _coded_notification(
                            msg(
                                "NOTIF_CARGOX_UPLOAD_DELAY",
                                import_file_code=file_code,
                                days_left=days_to_eta,
                                eta_date=_iso(file.required_eta),
                                supplier_name=file.supplier_name,
                            ),
                            severity=severity,
                            category=category,
                            entity_type="ImportFile",
                            entity_id=file.import_file_id,
                            target_role="ALL",
                        )
                        created = self.repo.create(schema)
                        new_notifications.append(created)

        return new_notifications

    # ─── 4. Bank Form 4 Pending Watchdog ─────────────────────────────────────

    def _check_bank_form4_alerts(self) -> List[NotificationCreate]:
        """
        Alerts when Bank Form 4 session has been pending for >= 7 days or shipment reached port.
        """
        new_notifications = []
        today = date.today()

        pending_docs = self.db.query(BankingDocumentSession).filter(
            BankingDocumentSession.is_active == True,
            BankingDocumentSession.status.in_(["Requested", "Draft", "Submitted to Bank"]),
        ).all()

        for doc in pending_docs:
            days_pending = (today - doc.request_date).days if doc.request_date else 0
            if days_pending >= 7:
                severity = "CRITICAL" if days_pending >= 14 else "WARNING"
                category = "BANK_FORM4_PENDING"
                if not self.repo.exists_active_for_entity("BankingDocumentSession", doc.bank_doc_id, category):
                    schema = _coded_notification(
                        msg(
                            "NOTIF_FORM4_DELAY",
                            bank_name=doc.bank_name,
                            pending_days=days_pending,
                            bank_doc_code=doc.bank_doc_code,
                        ),
                        severity=severity,
                        category=category,
                        entity_type="BankingDocumentSession",
                        entity_id=doc.bank_doc_id,
                        target_role="ALL",
                    )
                    created = self.repo.create(schema)
                    new_notifications.append(created)

        return new_notifications

    # ─── 5. Empty Container Return / Detention Risk Watchdog ───────────────────

    def _check_empty_container_detention_alerts(self) -> List[NotificationCreate]:
        """
        Alerts when container is gated out to warehouse and empty return deadline <= 2 days or past due.
        """
        new_notifications = []
        today = date.today()

        trackings = self.db.query(DemurrageTracking).filter(
            DemurrageTracking.is_active == True,
            DemurrageTracking.gate_out_date != None,
            DemurrageTracking.empty_return_date == None,
            DemurrageTracking.status != "Closed",
        ).all()

        for tr in trackings:
            detention_free_days = 7
            if tr.policy and tr.policy.detention_free_days:
                detention_free_days = tr.policy.detention_free_days

            deadline = tr.gate_out_date + timedelta(days=detention_free_days)
            days_left = (deadline - today).days

            if days_left <= 2:
                severity = "CRITICAL" if days_left <= 0 else "WARNING"
                category = "CONTAINER_DETENTION_RISK"
                if not self.repo.exists_active_for_entity("DemurrageTracking", tr.tracking_id, category):
                    schema = _coded_notification(
                        msg(
                            "NOTIF_DETENTION_RETURN_DEADLINE",
                            tracking_code=tr.tracking_code,
                            days_left=days_left,
                            carrier_name=tr.carrier_name,
                            bl_number=tr.bill_of_lading_no,
                        ),
                        severity=severity,
                        category=category,
                        entity_type="DemurrageTracking",
                        entity_id=tr.tracking_id,
                        target_role="ALL",
                    )
                    created = self.repo.create(schema)
                    new_notifications.append(created)

        return new_notifications

    # ─── 6. Original Documents Courier Tracking Watchdog ───────────────────────

    def _check_courier_tracking_alerts(self) -> List[NotificationCreate]:
        """
        Alerts when hard-copy original documents are in transit and shipment ETA <= 3 days.
        """
        new_notifications = []
        today = date.today()

        collections = self.db.query(OriginalDocumentsCollectionSession).filter(
            OriginalDocumentsCollectionSession.is_active == True,
            OriginalDocumentsCollectionSession.status.in_(["DRAFT", "IN_TRANSIT", "PARTIALLY_RECEIVED"]),
        ).all()

        for col in collections:
            linked_file = self.db.query(ImportFile).filter(
                ImportFile.import_file_id == col.import_file_id,
                ImportFile.required_eta != None,
            ).first()

            if linked_file:
                days_to_eta = (linked_file.required_eta - today).days
                if days_to_eta <= 3:
                    severity = "CRITICAL" if days_to_eta <= 1 else "WARNING"
                    category = "COURIER_DELAY"
                    if not self.repo.exists_active_for_entity("OriginalDocumentsCollectionSession", col.collection_id, category):
                        schema = _coded_notification(
                            msg(
                                "NOTIF_ORIGINALS_COLLECTION_DELAY",
                                import_file_code=col.import_file_code,
                                days_left=days_to_eta,
                                eta_date=_iso(linked_file.required_eta),
                            ),
                            severity=severity,
                            category=category,
                            entity_type="OriginalDocumentsCollectionSession",
                            entity_id=col.collection_id,
                            target_role="ALL",
                        )
                        created = self.repo.create(schema)
                        new_notifications.append(created)

        return new_notifications

    # ─── 7. Regulatory Inspection & Prior Approval Certificate Watchdog ────────

    def _check_regulatory_inspection_alerts(self) -> List[NotificationCreate]:
        """
        Alerts when shipment requires mandatory prior inspection / certificate and is pending during shipping.
        """
        new_notifications = []

        assessments = self.db.query(ImportRequirementAssessment).filter(
            (ImportRequirementAssessment.inspection_required == True) & (ImportRequirementAssessment.inspection_status == "Pending")
            | (ImportRequirementAssessment.import_permit_required == True) & (ImportRequirementAssessment.permit_status.in_(["Pending", "Applied"]))
            | (ImportRequirementAssessment.coo_required == True) & (ImportRequirementAssessment.coo_status == "Pending")
        ).all()

        for ass in assessments:
            category = "REGULATORY_INSPECTION_PENDING"
            if not self.repo.exists_active_for_entity("ImportRequirementAssessment", ass.assessment_id, category):
                file_code = ass.import_file_code or f"ASSESS-{ass.assessment_id}"
                schema = _coded_notification(
                    msg(
                        "NOTIF_REGULATORY_PENDING",
                        import_file_code=file_code,
                        hs_code=ass.hs_code or "-",
                        authority_enum_regulatory_body=enum_codes.normalize(
                            enum_codes.REGULATORY_BODY, ass.permit_issuing_authority or "GOEIC"
                        ),
                    ),
                    severity="WARNING",
                    category=category,
                    entity_type="ImportRequirementAssessment",
                    entity_id=ass.assessment_id,
                    target_role="ALL",
                )
                created = self.repo.create(schema)
                new_notifications.append(created)

        return new_notifications

    # ─── 8. Budget & Landed Cost Variance Watchdog ────────────────────────────

    def _check_budget_variance_alerts(self) -> List[NotificationCreate]:
        """
        Alerts when actual expenses exceed the initial estimated budget by >= 5%.
        """
        new_notifications = []

        records = self.db.query(LandedCostSettlementRecord).filter(
            LandedCostSettlementRecord.is_active == True,
            LandedCostSettlementRecord.total_expenses_egp > 0,
        ).all()

        for rec in records:
            file = self.db.query(ImportFile).filter(ImportFile.import_file_id == rec.import_file_id).first()
            if file and file.estimated_cost > 0:
                rate = Decimal("50") if file.estimated_cost_currency in ["USD", "EUR"] else Decimal("1")
                est_egp = to_decimal(file.estimated_cost) * rate
                actual_egp = to_decimal(rec.total_expenses_egp)

                if actual_egp > est_egp * Decimal("1.05"):
                    pct = float(q_money(((actual_egp - est_egp) / est_egp) * Decimal("100"), Decimal("0.1"), ROUND_HALF_UP))
                    severity = "CRITICAL" if pct >= 15 else "WARNING"
                    category = "BUDGET_VARIANCE"
                    if not self.repo.exists_active_for_entity("LandedCostSettlementRecord", rec.settlement_id, category):
                        file_code = file.custom_file_number or file.import_file_code
                        schema = _coded_notification(
                            msg(
                                "NOTIF_BUDGET_OVERRUN",
                                import_file_code=file_code,
                                overrun_pct=pct,
                                actual_amount=float(q_money(actual_egp)),
                                estimated_amount=float(q_money(est_egp)),
                            ),
                            severity=severity,
                            category=category,
                            entity_type="LandedCostSettlementRecord",
                            entity_id=rec.settlement_id,
                            target_role="ALL",
                        )
                        created = self.repo.create(schema)
                        new_notifications.append(created)

        return new_notifications

    # ─── 9. Customs Exchange Rate Fluctuation Watchdog ─────────────────────────

    def _check_currency_fluctuation_alerts(self) -> List[NotificationCreate]:
        """
        Alerts when active Egyptian Customs Exchange Rate has changed by >= 2%.
        """
        new_notifications = []

        usd_curr = self.db.query(Currency).filter(Currency.currency_code == "USD").first()
        if usd_curr:
            rates = self.db.query(ExchangeRate).filter(
                ExchangeRate.currency_id == usd_curr.currency_id,
                ExchangeRate.is_active == True,
            ).order_by(ExchangeRate.effective_date.desc()).limit(2).all()

            if len(rates) >= 2:
                current_rate = float(rates[0].customs_rate)
                prev_rate = float(rates[1].customs_rate)
                if prev_rate > 0 and abs(current_rate - prev_rate) / prev_rate >= 0.02:
                    pct = round(((current_rate - prev_rate) / prev_rate) * 100, 2)
                    category = "CURRENCY_FLUCTUATION"
                    if not self.repo.exists_active_for_entity("Currency", usd_curr.currency_id, category):
                        schema = _coded_notification(
                            msg(
                                "NOTIF_CUSTOMS_FX_RISE" if pct > 0 else "NOTIF_CUSTOMS_FX_DROP",
                                change_pct=abs(pct),
                                current_rate=round(current_rate, 2),
                                previous_rate=round(prev_rate, 2),
                            ),
                            severity="WARNING",
                            category=category,
                            entity_type="Currency",
                            entity_id=usd_curr.currency_id,
                            target_role="ALL",
                        )
                        created = self.repo.create(schema)
                        new_notifications.append(created)

        return new_notifications

    # ─── CL-006: 10. Active Demurrage Charges Alert ──────────────────────────

    def _check_active_demurrage_alerts(self) -> list:
        """Alert 10: شحنات بدأت باحتساب غرامات أرضيات فعلية (total_demurrage_fx > 0)."""
        from modules.demurrage_detention.model import DemurrageTracking as DT
        new_notifications = []

        active_sessions = self.db.query(DT).filter(
            DT.total_demurrage_fx > 0,
            DT.is_active == True,
        ).all()

        for session in active_sessions:
            category = "DEMURRAGE_ACTIVE"
            entity_id = getattr(session, 'tracking_id', getattr(session, 'id', 0))
            if not self.repo.exists_active_for_entity("DemurrageTracking", entity_id, category):
                total_fx = getattr(session, 'total_demurrage_fx', 0.0)
                total_egp = getattr(session, 'total_cost_egp', 0.0)
                schema = _coded_notification(
                    msg(
                        "NOTIF_DEMURRAGE_ACTIVE",
                        import_file_code=session.import_file_code,
                        fx_amount=round(float(total_fx or 0.0)),
                        egp_amount=round(float(total_egp or 0.0)),
                    ),
                    severity="CRITICAL",
                    category=category,
                    entity_type="DemurrageTracking",
                    entity_id=entity_id,
                    target_role="ALL",
                )
                created = self.repo.create(schema)
                new_notifications.append(created)

        return new_notifications

    # ─── CL-006: 11. Demurrage Free-Time 72-Hour Warning ─────────────────────

    def _check_demurrage_freetime_warning(self) -> list:
        """Alert 11: شحنات ستنتهي فترة سماحها خلال 72 ساعة (3 أيام أو أقل) أو في حالة Warning."""
        from modules.demurrage_detention.model import DemurrageTracking as DT
        new_notifications = []
        today = date.today()

        at_risk_sessions = self.db.query(DT).filter(
            DT.total_demurrage_fx == 0,
            DT.is_active == True,
        ).all()

        for session in at_risk_sessions:
            free_days_remaining = None
            if hasattr(session, 'free_days_remaining') and session.free_days_remaining is not None:
                free_days_remaining = session.free_days_remaining
            elif getattr(session, 'discharge_date', None):
                policy_days = getattr(getattr(session, 'policy', None), 'demurrage_free_days', 14) or 14
                used_days = (today - session.discharge_date).days
                free_days_remaining = policy_days - used_days

            is_warning = getattr(session, 'status', '') == 'Warning' or (
                free_days_remaining is not None and 0 <= free_days_remaining <= 3
            )

            if is_warning:
                category = "DEMURRAGE_WARNING"
                entity_id = getattr(session, 'tracking_id', getattr(session, 'id', 0))
                if not self.repo.exists_active_for_entity("DemurrageTracking", entity_id, category):
                    days_left = int(free_days_remaining if free_days_remaining is not None else 3)
                    schema = _coded_notification(
                        msg(
                            "NOTIF_DEMURRAGE_WARNING",
                            import_file_code=session.import_file_code,
                            days_left=days_left,
                        ),
                        severity="WARNING",
                        category=category,
                        entity_type="DemurrageTracking",
                        entity_id=entity_id,
                        target_role="ALL",
                    )
                    created = self.repo.create(schema)
                    new_notifications.append(created)

        return new_notifications

    # ─── CL-006: 12. Incomplete Documents on Arrived Shipments ───────────────

    def _check_incomplete_docs_alerts(self) -> list:
        """Alert 12: شحنات بها نقص مستندي (readiness < 60%)."""
        new_notifications = []

        arrived_files = self.db.query(ImportFile).filter(
            ImportFile.is_active == True,
            ImportFile.is_customs_released == False,
        ).all()

        for f in arrived_files:
            verified = 0
            if getattr(f, 'invoices_data', None) or getattr(f, 'invoice_value', None): verified += 1
            if getattr(f, 'packing_lists_data', None) or getattr(f, 'packing_list_value', None): verified += 1
            if getattr(f, 'acid_number', None): verified += 1
            if getattr(f, 'form4_no', None): verified += 1
            if getattr(f, 'custom_file_number', None): verified += 1
            if getattr(f, 'form46_no', None) or getattr(f, 'is_customs_released', False): verified += 1
            if getattr(f, 'pi_number', None) or getattr(f, 'bl_number', None): verified += 1

            readiness_pct = (verified / 7) * 100.0
            if readiness_pct >= 60.0:
                continue

            category = "INCOMPLETE_DOCS"
            entity_id = getattr(f, 'import_file_id', getattr(f, 'id', 0))
            if not self.repo.exists_active_for_entity("ImportFile", entity_id, category):
                schema = _coded_notification(
                    msg(
                        "NOTIF_DOCUMENT_SHORTAGE",
                        import_file_code=f.import_file_code,
                        readiness_pct=round(readiness_pct),
                        verified_count=verified,
                    ),
                    severity="WARNING",
                    category=category,
                    entity_type="ImportFile",
                    entity_id=entity_id,
                    target_role="ALL",
                )
                created = self.repo.create(schema)
                new_notifications.append(created)

        return new_notifications

    # ─── CL-006: 13. ETA < 48 Hours without Open Customs Clearance ───────────

    def _check_eta_customs_readiness_alerts(self) -> list:
        """Alert 13: شحنات ETA خلال 48 ساعة بدون ملف تخليص جمركي مفتوح."""
        new_notifications = []
        now = datetime.now(timezone.utc)
        threshold = now + timedelta(hours=48)

        try:
            from modules.freight_booking.model import ShipmentBooking
        except ImportError:
            return new_notifications

        bookings = self.db.query(ShipmentBooking).filter(
            ShipmentBooking.eta.isnot(None),
        ).all()

        for booking in bookings:
            try:
                b_eta = getattr(booking, 'eta', None)
                if isinstance(b_eta, datetime):
                    eta_dt = b_eta if b_eta.tzinfo else b_eta.replace(tzinfo=timezone.utc)
                elif isinstance(b_eta, date):
                    eta_dt = datetime.combine(b_eta, datetime.min.time(), tzinfo=timezone.utc)
                else:
                    continue
            except Exception:
                continue

            if not (now <= eta_dt <= threshold):
                continue

            import_file = None
            if getattr(booking, 'import_file_id', None):
                import_file = self.db.query(ImportFile).filter(
                    ImportFile.import_file_id == booking.import_file_id,
                    ImportFile.is_active == True,
                ).first()

            if not import_file:
                continue
            if getattr(import_file, 'form46_no', None) or getattr(import_file, 'custom_file_number', None) or getattr(import_file, 'is_customs_released', False):
                continue

            category = "ETA_CUSTOMS_ALERT"
            entity_id = getattr(import_file, 'import_file_id', getattr(import_file, 'id', 0))
            if not self.repo.exists_active_for_entity("ImportFile", entity_id, category):
                hours_left = max(0, int((eta_dt - now).total_seconds() / 3600))
                schema = _coded_notification(
                    msg(
                        "NOTIF_ETA_WITHOUT_CLEARANCE",
                        import_file_code=import_file.import_file_code,
                        hours=hours_left,
                    ),
                    severity="CRITICAL",
                    category=category,
                    entity_type="ImportFile",
                    entity_id=entity_id,
                    target_role="ALL",
                )
                created = self.repo.create(schema)
                new_notifications.append(created)

        return new_notifications

    def _check_checklist_gatekeeper_alerts(self) -> List[NotificationCreate]:
        """
        14. Checklist Gatekeeper Watchdog:
        Emits notification if an active shipment is in a phase where mandatory checklist
        requirements are blocking advancement.
        """
        new_notifications: List[NotificationCreate] = []
        try:
            from modules.smart_checklists.service import get_checklist_summary
        except ImportError:
            return new_notifications

        active_files = self.db.query(ImportFile).filter(
            ImportFile.is_active == True,
            ImportFile.status.in_(["Draft", "Open", "In Progress"]),
        ).all()

        for file_obj in active_files:
            try:
                summary = get_checklist_summary(self.db, file_obj.import_file_id)
                if summary.is_gate_blocked and summary.mandatory_pending_items > 0:
                    category = "CHECKLIST_GATE_BLOCKED"
                    if not self.repo.exists_active_for_entity("ImportFile", file_obj.import_file_id, category):
                        phase_label = file_obj.current_stage or "Pre-Shipment"
                        schema = _coded_notification(
                            msg(
                                "NOTIF_CHECKLIST_GATE_BLOCKED",
                                import_file_code=file_obj.import_file_code,
                                blocking_count=summary.mandatory_pending_items,
                                target_phase=phase_label,
                            ),
                            severity="CRITICAL" if summary.mandatory_pending_items >= 5 else "WARNING",
                            category=category,
                            entity_type="ImportFile",
                            entity_id=file_obj.import_file_id,
                            target_role="COORDINATOR",
                        )
                        created = self.repo.create(schema)
                        new_notifications.append(created)
            except Exception:
                continue

        return new_notifications

    # ─── 16. Proactive COO Supplier Request Alerts ─────────────────────────────

    def _check_coo_request_alerts(self) -> List[NotificationCreate]:
        """Alerts when a proactive COO request task is pending near vessel sailing (ETD)."""
        new_notifications: List[NotificationCreate] = []
        from modules.import_documentation.coo_request_task import coo_request_reminder
        from modules.import_files.model import ImportFile
        active_files = (
            self.db.query(ImportFile)
            .filter(ImportFile.is_active == True, ImportFile.status != "Closed")
            .all()
        )
        today = date.today()
        for f in active_files:
            try:
                finding = coo_request_reminder(self.db, f.import_file_id, today)
                if finding:
                    category = "COO_REQUEST_OVERDUE"
                    if not self.repo.exists_active_for_entity("ImportFile", f.import_file_id, category):
                        schema = _coded_notification(
                            msg("COO_REQUEST_OVERDUE", file_code=f.import_file_code or ""),
                            severity="WARNING",
                            category=category,
                            entity_type="ImportFile",
                            entity_id=f.import_file_id,
                            target_role="ALL",
                        )
                        created = self.repo.create(schema)
                        new_notifications.append(created)
            except Exception:
                continue

        return new_notifications

    def _check_eta_checklist_readiness_alerts(self) -> List[NotificationCreate]:
        """
        15. ETA vs Checklist Readiness Watchdog:
        Emits alert if vessel arrival is within 7 days and Port Arrival / Clearance
        checklist items are still unverified.
        """
        new_notifications: List[NotificationCreate] = []
        try:
            from modules.smart_checklists.service import get_checklist_summary
        except ImportError:
            return new_notifications

        today = date.today()
        threshold = today + timedelta(days=7)

        active_files = self.db.query(ImportFile).filter(
            ImportFile.is_active == True,
            ImportFile.status.in_(["Draft", "Open", "In Progress"]),
            ImportFile.required_eta.isnot(None),
        ).all()

        for file_obj in active_files:
            try:
                eta_val = file_obj.required_eta
                if isinstance(eta_val, str):
                    try:
                        eta_d = date.fromisoformat(eta_val[:10])
                    except ValueError:
                        continue
                elif isinstance(eta_val, datetime):
                    eta_d = eta_val.date()
                elif isinstance(eta_val, date):
                    eta_d = eta_val
                else:
                    continue

                if not (today <= eta_d <= threshold):
                    continue

                summary = get_checklist_summary(self.db, file_obj.import_file_id)
                # Count pending mandatory items for port arrival & clearance
                port_pending = sum(
                    1 for i in summary.items
                    if i.is_mandatory and i.status == "PENDING" and i.phase_code in ("PORT_ARRIVAL", "CLEARANCE")
                )
                if port_pending > 0:
                    category = "CHECKLIST_ETA_APPROACHING"
                    if not self.repo.exists_active_for_entity("ImportFile", file_obj.import_file_id, category):
                        days_left = (eta_d - today).days
                        schema = _coded_notification(
                            msg(
                                "NOTIF_CHECKLIST_ETA_APPROACHING",
                                import_file_code=file_obj.import_file_code,
                                days_left=days_left,
                                eta_date=_iso(eta_d),
                                blocking_count=port_pending,
                            ),
                            severity="CRITICAL" if days_left <= 3 else "WARNING",
                            category=category,
                            entity_type="ImportFile",
                            entity_id=file_obj.import_file_id,
                            target_role="ALL",
                        )
                        created = self.repo.create(schema)
                        new_notifications.append(created)
            except Exception:
                continue

        return new_notifications

    # ─── 17. Unified Certificates Expiry Watchdog (G-39) ───────────────────────

    def _check_certificate_expiries(self) -> List[NotificationCreate]:
        """
        Alerts when any unified certificate (ILAC, COO, EUR.1, ISO, GOEIC/Decree 43,
        White List, WIPO, EUIPO, Global Brand) is approaching expiry (<= 30 days) or expired.
        """
        from modules.certifications.service import get_unified_certificates_center_service

        new_notifications: List[NotificationCreate] = []
        source_entity_map = {
            "certificate_records": "CertificateRecord",
            "company_certifications": "CompanyCertifications",
            "import_companies": "ImportCompany",
            "suppliers": "Supplier",
            "inspection_certificate_review_sessions": "InspectionCertificateReviewSession",
        }

        center = get_unified_certificates_center_service(self.db)
        for item in center.items:
            if item.expiry_date is None or item.days_remaining is None:
                continue
            if item.source_table not in source_entity_map:
                continue
            if item.days_remaining > 30:
                continue

            entity_type = source_entity_map[item.source_table]
            entity_id = item.source_id
            category = f"CERT_EXPIRY_{item.certificate_type}"

            if self.repo.exists_active_for_entity(entity_type, entity_id, category):
                continue

            cert_num = item.certificate_number or "-"
            if item.days_remaining < 0:
                severity = "CRITICAL"
                sys_msg = msg(
                    "NOTIF_CERTIFICATE_EXPIRED",
                    cert_type=item.certificate_type,
                    cert_number=cert_num,
                    holder_name=item.holder_name,
                    overdue_days=abs(item.days_remaining),
                    expiry_date=_iso(item.expiry_date),
                )
            else:
                severity = "CRITICAL" if item.days_remaining <= 7 else "WARNING"
                sys_msg = msg(
                    "NOTIF_CERTIFICATE_EXPIRING",
                    cert_type=item.certificate_type,
                    cert_number=cert_num,
                    holder_name=item.holder_name,
                    days_left=item.days_remaining,
                    expiry_date=_iso(item.expiry_date),
                )

            schema = _coded_notification(
                sys_msg,
                severity=severity,
                category=category,
                entity_type=entity_type,
                entity_id=entity_id,
                target_role="ALL",
            )
            created = self.repo.create(schema)
            new_notifications.append(created)

        return new_notifications

    # ─── 18. PO Payment Installment Overdue Watchdog (D01) ─────────────────

    def _check_po_installment_overdue_alerts(self) -> List[NotificationCreate]:
        """Emit overdue alerts for active unwaived PO payment installments past their resolved due date."""
        from decimal import Decimal
        from modules.purchase_orders.installment_service import compute_due_date
        from modules.purchase_orders.model import POPaymentInstallment, PurchaseOrder

        new_notifications: List[NotificationCreate] = []
        today = date.today()

        rows = (
            self.db.query(POPaymentInstallment, PurchaseOrder)
            .join(PurchaseOrder, POPaymentInstallment.po_id == PurchaseOrder.po_id)
            .filter(
                POPaymentInstallment.is_active.is_(True),
                PurchaseOrder.is_active.is_(True),
                POPaymentInstallment.status.in_(["PENDING", "PARTIALLY_PAID"]),
            )
            .all()
        )
        for inst, po in rows:
            po_status = (enum_codes.normalize(enum_codes.PO_STATUS, po.status) or po.status or "").strip().upper()
            if po_status in ("CANCELLED", "CLOSED"):
                continue
            remaining = Decimal(str(inst.amount_fx or 0)) - Decimal(str(inst.paid_amount_fx or 0))
            if remaining <= Decimal("0.01"):
                continue
            due_date = compute_due_date(
                self.db, po, inst.trigger_event, inst.due_days, inst.fixed_due_date
            )
            if due_date is None or due_date >= today:
                continue
            overdue_days = (today - due_date).days
            category = "PO_INSTALLMENT_OVERDUE"
            if self.repo.exists_active_for_entity("POPaymentInstallment", inst.installment_id, category):
                continue

            schema = _coded_notification(
                msg(
                    "NOTIF_PO_INSTALLMENT_OVERDUE",
                    po_number=po.po_number,
                    installment_label=inst.label,
                    overdue_days=overdue_days,
                    remaining_amount=round(float(remaining), 2),
                    currency_code=inst.currency_code,
                ),
                severity="WARNING",
                category=category,
                entity_type="POPaymentInstallment",
                entity_id=inst.installment_id,
                target_role="FINANCE_OFFICER",
            )
            created = self.repo.create(schema)
            new_notifications.append(created)

        return new_notifications

    # ─── 19. Pre-Shipment Inspection Daily Single-Slot Dedup Watchdog (D04) ──

    def _upsert_psi_daily_slot(
        self,
        *,
        request_id: int,
        category: str,
        target_role: str,
        sys_msg: SysMsg,
        severity: str,
    ):
        """Maintain strictly at most 1 active unread alert per (request_id, category, target_role)."""
        from modules.common.system_messages import render_en
        from .model import SystemNotification

        now = datetime.now(timezone.utc)
        existing_rows = (
            self.db.query(SystemNotification)
            .filter(
                SystemNotification.entity_type == "InspectionRequest",
                SystemNotification.entity_id == request_id,
                SystemNotification.category == category,
                SystemNotification.target_role == target_role,
                SystemNotification.is_read == False,
            )
            .order_by(SystemNotification.notification_id.desc())
            .all()
        )
        rendered_title = render_en(sys_msg.code, sys_msg.params, "title")
        rendered_body = render_en(sys_msg.code, sys_msg.params, "body")
        if existing_rows:
            keep = existing_rows[0]
            keep.title = rendered_title
            keep.message = rendered_body
            keep.msg_code = sys_msg.code
            keep.msg_params = sys_msg.params
            keep.severity = severity
            keep.updated_at = now
            for stale in existing_rows[1:]:
                stale.is_read = True
                stale.updated_at = now
            self.db.commit()
            self.db.refresh(keep)
            return keep

        schema = _coded_notification(
            sys_msg,
            severity=severity,
            category=category,
            entity_type="InspectionRequest",
            entity_id=request_id,
            target_role=target_role,
        )
        return self.repo.create(schema)

    def _close_psi_slot(self, request_id: int, category: str) -> None:
        from .model import SystemNotification

        now = datetime.now(timezone.utc)
        self.db.query(SystemNotification).filter(
            SystemNotification.entity_type == "InspectionRequest",
            SystemNotification.entity_id == request_id,
            SystemNotification.category == category,
            SystemNotification.is_read == False,
        ).update(
            {SystemNotification.is_read: True, SystemNotification.updated_at: now},
            synchronize_session=False,
        )
        self.db.commit()

    def _check_preshipment_inspection_daily_alerts(
        self, today: Optional[date] = None
    ) -> List[NotificationCreate]:
        """D04 daily single-slot dedup alert state machine (uses Cairo business date)."""
        from modules.common.clock import cairo_today
        from modules.freight_booking.model import ShipmentBooking
        from modules.inspection_requests.d04_service import (
            PSI_DAILY_CATEGORY,
            PSI_ETD_45D_CATEGORY,
        )
        from modules.inspection_requests.model import InspectionRequest

        ref_today = today or cairo_today()
        alert_date_str = ref_today.isoformat()
        target_roles = ("OPERATIONS_MANAGER", "LOGISTICS_OPERATOR")
        emitted: List[NotificationCreate] = []

        requests = (
            self.db.query(InspectionRequest)
            .join(ImportFile, InspectionRequest.import_file_id == ImportFile.import_file_id)
            .filter(
                InspectionRequest.is_active == True,
                InspectionRequest.status != "Cancelled",
                ImportFile.is_active.is_(True),
            )
            .all()
        )

        for req in requests:
            file_code = req.import_file_code or f"IMP-{req.import_file_id}"
            actual_dt = req.actual_inspection_date
            agreed_dt = req.agreed_inspection_date

            # State 3: actual_inspection_date recorded -> close PSI_DAILY_FOLLOWUP
            if actual_dt is not None:
                self._close_psi_slot(req.request_id, PSI_DAILY_CATEGORY)

                # Check State 4: ETD > 45 days after actual_inspection_date with no ATD yet
                booking = (
                    self.db.query(ShipmentBooking)
                    .filter(
                        ShipmentBooking.import_file_id == req.import_file_id,
                        ShipmentBooking.is_active == True,
                    )
                    .order_by(ShipmentBooking.booking_id.desc())
                    .first()
                )
                etd_raw = getattr(booking, "etd", None) if booking else None
                atd_raw = getattr(booking, "atd", None) if booking else None
                etd_date = etd_raw.date() if isinstance(etd_raw, datetime) else etd_raw
                if atd_raw is None and isinstance(etd_date, date):
                    gap_days = (etd_date - actual_dt).days
                    if gap_days > 45:
                        sys_msg = msg(
                            "NOTIF_PSI_ETD_OVER_45D",
                            request_code=req.request_code,
                            import_file_code=file_code,
                            gap_days=gap_days,
                            actual_date=actual_dt.isoformat(),
                            etd_date=etd_date.isoformat(),
                            alert_date=alert_date_str,
                        )
                        for role in target_roles:
                            emitted.append(
                                self._upsert_psi_daily_slot(
                                    request_id=req.request_id,
                                    category=PSI_ETD_45D_CATEGORY,
                                    target_role=role,
                                    sys_msg=sys_msg,
                                    severity="WARNING",
                                )
                            )
                        continue

                self._close_psi_slot(req.request_id, PSI_ETD_45D_CATEGORY)
                continue

            # actual_inspection_date is None -> ETD > 45d warning does not apply yet
            self._close_psi_slot(req.request_id, PSI_ETD_45D_CATEGORY)

            # State 1: no agreed date -> "Set inspection date"
            if agreed_dt is None:
                sys_msg = msg(
                    "NOTIF_PSI_SET_AGREED_DATE",
                    request_code=req.request_code,
                    import_file_code=file_code,
                    alert_date=alert_date_str,
                )
                for role in target_roles:
                    emitted.append(
                        self._upsert_psi_daily_slot(
                            request_id=req.request_id,
                            category=PSI_DAILY_CATEGORY,
                            target_role=role,
                            sys_msg=sys_msg,
                            severity="WARNING",
                        )
                    )
            # State 2: today >= agreed_inspection_date -> "Confirm inspection with supplier"
            elif ref_today >= agreed_dt:
                sys_msg = msg(
                    "NOTIF_PSI_CONFIRM_INSPECTION",
                    request_code=req.request_code,
                    import_file_code=file_code,
                    agreed_date=agreed_dt.isoformat(),
                    alert_date=alert_date_str,
                )
                for role in target_roles:
                    emitted.append(
                        self._upsert_psi_daily_slot(
                            request_id=req.request_id,
                            category=PSI_DAILY_CATEGORY,
                            target_role=role,
                            sys_msg=sys_msg,
                            severity="WARNING",
                        )
                    )
            else:
                # Scheduled for a future date -> keep alert slot clean
                self._close_psi_slot(req.request_id, PSI_DAILY_CATEGORY)

        return emitted


