from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from decimal import Decimal

from modules.common.decimal_money import MONEY_QUANTUM, q_money, to_decimal
from modules.common.record_version import check_version_conflict, verify_and_bump_version_or_409
from modules.bank_form4.model import BankForm4Record
from modules.bank_form4.repository import BankForm4Repository
from modules.bank_form4.schemas import (
    BankForm4Create,
    BankForm4Response,
    BankForm4Update,
    BankPackageChecklistResponse,
    DelayCostCalculation,
    Form4AdvanceRequest,
    Form4ValueMatchSummary,
    NafezaTransmissionUpdate,
    SupplierInvoiceSwiftExceptionSummary,
)
from modules.bank_form4.bank_package_service import (
    enforce_bank_package_for_form4_advance,
    evaluate_bank_package_checklist,
    record_bank_package_override,
)
from modules.bank_form4.sequence_rules import build_form4_timeline, validate_form4_sequence
from modules.bank_form4.validators import (
    evaluate_form4_value_match,
    validate_bank_form4_create,
    validate_bank_form4_update,
    validate_form4_invoice_transfer_match,
    validate_nafeza_transmission_status,
)
from modules.common.validators import not_found
from modules.import_files.model import ImportFile


class BankForm4Service:
    def __init__(self, db: Session):
        self.db = db
        self.repo = BankForm4Repository(db)

    def create_record(
        self,
        data: BankForm4Create,
        current_user: str = "system",
        actor: Optional[Any] = None,
    ) -> BankForm4Record:
        validate_bank_form4_create(data)

        # Ensure import file exists and obtain file code if not supplied
        file_code = data.import_file_code
        if not file_code:
            imp_file = self.db.query(ImportFile).filter(ImportFile.import_file_id == data.import_file_id).first()
            if not imp_file:
                raise not_found("ملف الشحنة", data.import_file_id)
            file_code = imp_file.import_file_code

        validate_form4_invoice_transfer_match(
            self.db,
            data.import_file_id,
            data.fx_amount,
            data.currency,
            target_status=data.nafeza_transmission_status,
        )

        # Check unique form4_number BEFORE staging any AuditLog override (R7 atomicity)
        if data.form4_number:
            existing = self.repo.get_by_form4_number(data.form4_number)
            if existing:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"رقم استمارة 4 ({data.form4_number}) مسجل بالفعل بالمنظومة.",
                )

        # Batch 3 Stage 2 (PR-3B / D17): enforce pre-send attestation when creating directly
        # in TRANSMITTED/ACCEPTED on an enforced file (before any AuditLog staging or ORM mutation).
        if (data.nafeza_transmission_status or "").strip().upper() in ("TRANSMITTED", "ACCEPTED"):
            from modules.bank_form4.attestation_service import validate_pre_send_attestation_for_send

            validate_pre_send_attestation_for_send(
                self.db,
                data.import_file_id,
                actor_username=current_user,
            )

        enforce_bank_package_for_form4_advance(
            self.db,
            import_file_id=data.import_file_id,
            target_status=data.nafeza_transmission_status,
            actor=actor,
            user=current_user,
            override_exception=bool(data.override_exception),
            exception_reason=data.exception_reason,
            notes=data.notes,
            strict_always=True,
            commit_override=False,
        )

        # Calculate initial total financing delay cost if provided or computable
        total_delay_cost = (
            q_money(to_decimal(data.total_financing_delay_cost), MONEY_QUANTUM)
            if data.total_financing_delay_cost is not None
            else q_money(to_decimal(data.bank_delay_days) * to_decimal(data.daily_financing_cost), MONEY_QUANTUM)
        )

        record = BankForm4Record(
            import_file_id=data.import_file_id,
            import_file_code=file_code,
            bank_id=data.bank_id,
            bank_name=data.bank_name.strip(),
            bank_branch=data.bank_branch.strip() if data.bank_branch else None,
            bank_officer_name=data.bank_officer_name.strip() if data.bank_officer_name else None,
            financing_mode=data.financing_mode.strip().upper(),
            currency=data.currency.strip().upper(),
            fx_amount=data.fx_amount,
            fx_allotment_status=data.fx_allotment_status.strip().upper(),
            swift_reference=data.swift_reference.strip() if data.swift_reference else None,
            form4_number=data.form4_number.strip() if data.form4_number else None,
            form4_issue_date=data.form4_issue_date,
            nafeza_transmission_status=data.nafeza_transmission_status.strip().upper(),
            bank_delay_days=data.bank_delay_days,
            daily_financing_cost=data.daily_financing_cost,
            total_financing_delay_cost=total_delay_cost,
            notes=data.notes,
            created_by=current_user,
            updated_by=current_user,
        )

        self.repo.add(record)
        try:
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        self.db.refresh(record)
        return record

    def get_record(self, form4_id: int) -> BankForm4Record:
        record = self.repo.get_by_id(form4_id)
        if not record:
            raise not_found("سجل استمارة 4 البنكية", form4_id)
        return record

    def get_records_by_file(self, import_file_id: int) -> List[BankForm4Record]:
        return self.repo.get_by_import_file_id(import_file_id)

    def get_record_by_form4_number(self, form4_number: str) -> BankForm4Record:
        record = self.repo.get_by_form4_number(form4_number)
        if not record:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"استمارة 4 برقم {form4_number} غير موجودة.",
            )
        return record

    def list_records(
        self,
        skip: int = 0,
        limit: int = 50,
        import_file_id: Optional[int] = None,
        nafeza_status: Optional[str] = None,
        search: Optional[str] = None,
    ) -> Tuple[List[BankForm4Record], int]:
        return self.repo.list(
            skip=skip,
            limit=limit,
            import_file_id=import_file_id,
            nafeza_status=nafeza_status,
            search=search,
        )

    def update_record(
        self,
        form4_id: int,
        data: BankForm4Update,
        current_user: str = "system",
        actor: Optional[Any] = None,
    ) -> BankForm4Record:
        record = self.get_record(form4_id)
        check_version_conflict(record, data.version, table_name="bank_form4_records")
        updates = validate_bank_form4_update(data)
        updates.pop("version", None)

        old_status = (record.nafeza_transmission_status or "").strip().upper()
        target_st = updates.get("nafeza_transmission_status", record.nafeza_transmission_status)
        norm_target = (target_st or "").strip().upper()
        validate_form4_invoice_transfer_match(
            self.db,
            record.import_file_id,
            updates.get("fx_amount", record.fx_amount),
            updates.get("currency", record.currency),
            target_status=target_st,
        )

        if "form4_number" in updates and updates["form4_number"]:
            f4_num = updates["form4_number"].strip()
            existing = self.repo.get_by_form4_number(f4_num)
            if existing and existing.form4_id != form4_id:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"رقم استمارة 4 ({f4_num}) مسجل بالفعل بالمنظومة لسجل آخر.",
                )
            updates["form4_number"] = f4_num

        if "nafeza_transmission_status" in updates:
            already_accepted = old_status == "ACCEPTED" and norm_target == "ACCEPTED"
            # Batch 3 Stage 2 (PR-3B / D17): enforce pre-send attestation before any ORM mutation
            # or AuditLog staging when transitioning into TRANSMITTED/ACCEPTED on an enforced file.
            if norm_target in ("TRANSMITTED", "ACCEPTED") and not already_accepted:
                from modules.bank_form4.attestation_service import validate_pre_send_attestation_for_send

                validate_pre_send_attestation_for_send(
                    self.db,
                    record.import_file_id,
                    form4_id=record.form4_id,
                    actor_username=current_user,
                )
            enforce_bank_package_for_form4_advance(
                self.db,
                import_file_id=record.import_file_id,
                target_status=target_st,
                actor=actor,
                user=current_user,
                override_exception=bool(data.override_exception),
                exception_reason=data.exception_reason,
                notes=updates.get("notes"),
                strict_always=True,
                already_advanced=already_accepted,
                commit_override=False,
            )

        updates.pop("override_exception", None)
        updates.pop("exception_reason", None)
        verify_and_bump_version_or_409(record, data.version, table_name="bank_form4_records", db=self.db)
        for key, value in updates.items():
            setattr(record, key, value)

        # Automatically recalculate total delay cost if days or daily cost were updated
        if "bank_delay_days" in updates or "daily_financing_cost" in updates:
            if "total_financing_delay_cost" not in updates:
                record.total_financing_delay_cost = q_money(
                    to_decimal(record.bank_delay_days) * to_decimal(record.daily_financing_cost),
                    MONEY_QUANTUM,
                )

        record.updated_by = current_user
        record.updated_at = datetime.now(timezone.utc)
        try:
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        self.db.refresh(record)
        return record

    def calculate_delay_costs(
        self,
        form4_id: int,
        calc_input: DelayCostCalculation,
        current_user: str = "system",
    ) -> BankForm4Record:
        """
        Business logic to calculate financing delay costs based on daily cost or annual interest rate.
        """
        record = self.get_record(form4_id)
        check_version_conflict(record, calc_input.version, table_name="bank_form4_records")

        # 1. Determine daily cost
        if calc_input.annual_interest_rate is not None and calc_input.annual_interest_rate > 0:
            daily_cost = q_money(
                (to_decimal(record.fx_amount) * (to_decimal(calc_input.annual_interest_rate) / Decimal("100")))
                / Decimal("365"),
                MONEY_QUANTUM,
            )
        elif calc_input.daily_financing_cost is not None:
            daily_cost = q_money(to_decimal(calc_input.daily_financing_cost), MONEY_QUANTUM)
        else:
            daily_cost = to_decimal(record.daily_financing_cost)

        # 2. Determine delay days
        delay_days = calc_input.bank_delay_days if calc_input.bank_delay_days is not None else record.bank_delay_days

        # 3. Calculate total delay cost
        total_delay_cost = q_money(to_decimal(delay_days) * daily_cost, MONEY_QUANTUM)

        # Update record
        verify_and_bump_version_or_409(record, calc_input.version, table_name="bank_form4_records", db=self.db)
        record.bank_delay_days = delay_days
        record.daily_financing_cost = daily_cost
        record.total_financing_delay_cost = total_delay_cost
        record.updated_by = current_user
        record.updated_at = datetime.now(timezone.utc)

        self.db.commit()
        self.db.refresh(record)
        return record

    def update_nafeza_transmission(
        self,
        form4_id: int,
        update_data: NafezaTransmissionUpdate,
        current_user: str = "system",
        actor: Optional[Any] = None,
        strict_package_check: bool = False,
    ) -> BankForm4Record:
        """
        Business logic to update Nafeza transmission state (AWAITING_BANK, TRANSMITTED, VALUE_MISMATCH, ACCEPTED).
        """
        record = self.get_record(form4_id)
        check_version_conflict(record, update_data.version, table_name="bank_form4_records")
        old_status = (record.nafeza_transmission_status or "").strip().upper()
        status_val = validate_nafeza_transmission_status(update_data.nafeza_transmission_status)
        validate_form4_invoice_transfer_match(
            self.db,
            record.import_file_id,
            record.fx_amount,
            record.currency,
            target_status=status_val,
        )

        # Check form4_number uniqueness BEFORE staging any AuditLog override (R7 atomicity)
        cleaned_form4_number: Optional[str] = None
        if update_data.form4_number:
            f4_num = update_data.form4_number.strip()
            existing = self.repo.get_by_form4_number(f4_num)
            if existing and existing.form4_id != form4_id:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"رقم استمارة 4 ({f4_num}) مسجل بالفعل لسجل آخر.",
                )
            cleaned_form4_number = f4_num

        already_accepted = old_status == "ACCEPTED" and status_val == "ACCEPTED"

        # Batch 3 Stage 2 (PR-3B / D17): pre-send 3-way match & operator attestation gate,
        # strictly scoped to files with form4_classification_enforced=True so legacy flows stay unblocked.
        # Runs before staging any AuditLog override so committing a stale-attestation invalidation
        # cannot accidentally commit an orphaned override row.
        if status_val in ("TRANSMITTED", "ACCEPTED") and not already_accepted:
            from modules.bank_form4.attestation_service import validate_pre_send_attestation_for_send

            validate_pre_send_attestation_for_send(
                self.db,
                record.import_file_id,
                form4_id=record.form4_id,
                actor_username=current_user,
            )

        enforce_bank_package_for_form4_advance(
            self.db,
            import_file_id=record.import_file_id,
            target_status=status_val,
            actor=actor,
            user=current_user,
            override_exception=bool(update_data.override_exception),
            exception_reason=update_data.exception_reason,
            notes=update_data.notes,
            strict_always=True,
            already_advanced=already_accepted,
            commit_override=False,
        )

        verify_and_bump_version_or_409(record, update_data.version, table_name="bank_form4_records", db=self.db)
        record.nafeza_transmission_status = status_val

        if cleaned_form4_number:
            record.form4_number = cleaned_form4_number

        if update_data.form4_issue_date:
            record.form4_issue_date = update_data.form4_issue_date

        if update_data.notes:
            if record.notes:
                record.notes = f"{record.notes}\n[{status_val}]: {update_data.notes}"
            else:
                record.notes = f"[{status_val}]: {update_data.notes}"

        record.updated_by = current_user
        record.updated_at = datetime.now(timezone.utc)
        try:
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        self.db.refresh(record)
        return record

    def delete_record(
        self,
        form4_id: int,
        current_user: str = "system",
        expected_version: Optional[int] = None,
    ) -> None:
        record = self.get_record(form4_id)
        verify_and_bump_version_or_409(record, expected_version, table_name="bank_form4_records", db=self.db)
        record.updated_by = current_user
        self.repo.soft_delete(record)
        self.db.commit()

    def get_record_timeline(self, form4_id: int) -> Dict[str, Any]:
        """
        Retrieve read-only milestone timeline and sequence validation for a Form 4 record.
        Includes milestones: final docs approved -> submitted to bank -> Form 4 issued,
        with shipped on-board date as reference.
        """
        record = self.get_record(form4_id)
        return build_form4_timeline(
            db=self.db,
            import_file_id=record.import_file_id,
            form4_record=record,
            form4_issue_date=record.form4_issue_date,
        )

    def get_file_timeline(self, import_file_id: int) -> Dict[str, Any]:
        """
        Retrieve read-only milestone timeline and sequence validation for an import file.
        """
        return build_form4_timeline(
            db=self.db,
            import_file_id=import_file_id,
        )

    def get_file_value_match(
        self,
        import_file_id: int,
        form4_amount: Optional[float] = None,
        form4_currency: Optional[str] = None,
    ) -> Form4ValueMatchSummary:
        return Form4ValueMatchSummary(
            **evaluate_form4_value_match(self.db, import_file_id, form4_amount, form4_currency)
        )

    def get_bank_package_checklist(self, import_file_id: int) -> BankPackageChecklistResponse:
        return BankPackageChecklistResponse(**evaluate_bank_package_checklist(self.db, import_file_id))

    def override_bank_package_checklist(
        self,
        import_file_id: int,
        reason: Optional[str],
        current_user: str = "system",
        actor: Optional[Any] = None,
        notes: Optional[str] = None,
    ) -> BankPackageChecklistResponse:
        res = record_bank_package_override(
            self.db,
            import_file_id=import_file_id,
            reason=reason,
            actor=actor,
            user=current_user,
            notes=notes,
        )
        return BankPackageChecklistResponse(**res)

    def advance_form4(
        self,
        form4_id: int,
        payload: Form4AdvanceRequest,
        current_user: str = "system",
        actor: Optional[Any] = None,
    ) -> BankForm4Record:
        """Strictly advance Form 4 only when Bank Package is COMPLETE or has a valid manager AuditLog override."""
        return self.update_nafeza_transmission(
            form4_id,
            NafezaTransmissionUpdate(
                version=payload.version,
                nafeza_transmission_status=payload.target_status,
                form4_number=payload.form4_number,
                form4_issue_date=payload.form4_issue_date,
                notes=payload.notes,
                override_exception=payload.override_exception,
                exception_reason=payload.exception_reason,
            ),
            current_user=current_user,
            actor=actor,
            strict_package_check=True,
        )

    def _list_swift_exceptions_for_file(
        self, import_file_id: Optional[int]
    ) -> List[SupplierInvoiceSwiftExceptionSummary]:
        if import_file_id is None:
            return []
        from modules.supplier_invoices.model import (
            SupplierInvoice,
            SupplierInvoiceSwiftException,
        )

        rows = (
            self.db.query(SupplierInvoiceSwiftException, SupplierInvoice)
            .join(
                SupplierInvoice,
                SupplierInvoice.invoice_id == SupplierInvoiceSwiftException.invoice_id,
            )
            .filter(
                SupplierInvoiceSwiftException.import_file_id == import_file_id,
                SupplierInvoiceSwiftException.is_active.is_(True),
            )
            .order_by(SupplierInvoiceSwiftException.exception_id.desc())
            .all()
        )
        return [
            SupplierInvoiceSwiftExceptionSummary(
                exception_id=exc.exception_id,
                invoice_id=exc.invoice_id,
                invoice_number=inv.invoice_number,
                invoice_role=inv.invoice_role,
                invoice_amount_fx=float(exc.invoice_amount_fx or 0.0),
                swift_amount_fx=float(exc.swift_amount_fx or 0.0),
                difference_fx=float(exc.difference_fx or 0.0),
                currency_code=exc.currency_code,
                reason=exc.reason,
                attachment_path=exc.attachment_path,
                invoice_created_by=exc.invoice_created_by,
                approved_by=exc.approved_by,
                approved_at=exc.approved_at,
                alert_notification_id=exc.alert_notification_id,
            )
            for exc, inv in rows
        ]

    def to_response(self, record: BankForm4Record) -> BankForm4Response:
        res = BankForm4Response.model_validate(record)
        res.value_match_summary = self.get_file_value_match(
            record.import_file_id,
            form4_amount=record.fx_amount,
            form4_currency=record.currency,
        )
        res.supplier_invoice_swift_exceptions = self._list_swift_exceptions_for_file(
            record.import_file_id
        )
        return res

