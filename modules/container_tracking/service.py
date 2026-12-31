"""
Service for Container Tracking & Demurrage Charges
"""

from datetime import date, datetime, timedelta, timezone
from typing import Dict, Any, List, Optional, Tuple
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from modules.common.decimal_money import MONEY_QUANTUM, q_money, to_decimal
from modules.common.errors import CodedHTTPException
from modules.common.record_version import (
    bump_version_only,
    check_version_conflict,
    verify_and_bump_version_or_409,
)
from modules.common.secrets_config import sanitize_log_message
from modules.integrations.nafeza_client import (
    ExternalTrackingInterface,
    get_external_tracking_client,
)

from modules.container_tracking.model import (
    ContainerLifecycleUnit,
    ContainerDemurrageCharge,
)
from modules.container_tracking.repository import ContainerTrackingRepository
from modules.container_tracking.schemas import (
    ContainerLifecycleUnitCreate,
    ContainerLifecycleUnitUpdate,
    ContainerDemurrageCreate,
    ContainerDemurrageUpdate,
    DemurrageCalculationResult,
    ContainerStatus,
)
from modules.container_tracking.validators import (
    validate_container_number,
    validate_container_dates,
    validate_container_weights,
)


class ContainerTrackingService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = ContainerTrackingRepository(db)

    def _assert_no_duplicate_tracked_demurrage(
        self,
        shipment_id: Optional[int],
        container_number: str,
        current_charge_id: Optional[int] = None,
    ) -> None:
        """D18: Block manual ContainerDemurrageCharge when an active tracked DemurrageTracking exists."""
        if not shipment_id or not container_number:
            return
        from modules.demurrage_detention.model import DemurrageTracking

        target_no = container_number.strip().upper()
        active_trackings = (
            self.db.query(DemurrageTracking)
            .filter(
                DemurrageTracking.import_file_id == shipment_id,
                DemurrageTracking.is_active == True,
            )
            .all()
        )
        for trk in active_trackings:
            if current_charge_id is not None and trk.linked_container_charge_id == current_charge_id:
                continue
            for item in (trk.containers or []):
                if isinstance(item, dict) and (item.get("container_no") or "").strip().upper() == target_no:
                    raise CodedHTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        code="DEMURRAGE_DUPLICATE_MANUAL_AND_TRACKED",
                        message_ar=(
                            f"توجد جلسة تتبع أرضيات نشطة ({trk.tracking_code}) "
                            f"للحاوية {target_no}؛ لا يمكن تسجيل قيد يدوي مكرر."
                        ),
                        tracking_code=trk.tracking_code,
                        container_number=target_no,
                    )

    def create_container(
        self,
        payload: ContainerLifecycleUnitCreate,
        user_id: Optional[int] = None,
    ) -> ContainerLifecycleUnit:
        # 1. Validation
        clean_number = validate_container_number(payload.container_number)
        existing = self.repo.get_by_number(payload.shipment_id, clean_number)
        if existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Container {clean_number} already exists for shipment #{payload.shipment_id}.",
            )

        validate_container_dates(
            payload.discharge_date,
            payload.gate_out_held_date,
            payload.empty_returned_date,
        )
        validate_container_weights(
            payload.tare_weight,
            payload.payload_weight,
            payload.gross_weight,
            payload.vgm_weight,
        )

        # D18: Prevent manual demurrage entry when active tracked DemurrageTracking already exists
        # (checked before inserting/flushing the container unit so no orphan row remains on 409).
        if (payload.daily_demurrage_rate or 0.0) > 0:
            self._assert_no_duplicate_tracked_demurrage(payload.shipment_id, clean_number)

        # 2. Derive status automatically if not explicitly given or changed
        computed_status = payload.status
        if payload.empty_returned_date:
            computed_status = ContainerStatus.RETURNED_EMPTY
        elif payload.gate_out_held_date:
            computed_status = ContainerStatus.GATE_OUT_HELD
        elif payload.discharge_date:
            computed_status = ContainerStatus.DISCHARGED

        unit = ContainerLifecycleUnit(
            container_number=clean_number,
            seal_number=payload.seal_number.strip() if payload.seal_number else None,
            iso_type=payload.iso_type.strip().upper(),
            tare_weight=payload.tare_weight,
            payload_weight=payload.payload_weight,
            gross_weight=payload.gross_weight,
            vgm_weight=payload.vgm_weight,
            discharge_date=payload.discharge_date,
            gate_out_held_date=payload.gate_out_held_date,
            empty_returned_date=payload.empty_returned_date,
            status=computed_status.value if isinstance(computed_status, ContainerStatus) else computed_status,
            shipment_id=payload.shipment_id,
            notes=payload.notes,
            created_by_user_id=user_id,
            updated_by_user_id=user_id,
        )
        self.repo.create(unit)

        # 3. Create initial demurrage charge tracking if free_time or rate configured
        free_days = payload.initial_free_time_days or 14
        rate = payload.daily_demurrage_rate or 0.0
        free_end = None
        if payload.discharge_date:
            free_end = payload.discharge_date + timedelta(days=free_days)

        demurrage = ContainerDemurrageCharge(
            container_id=unit.id,
            free_time_days=free_days,
            free_time_end_date=free_end,
            daily_demurrage_rate=rate,
            actual_return_date=payload.empty_returned_date,
            currency=payload.currency or "USD",
            created_by_user_id=user_id,
            updated_by_user_id=user_id,
        )
        self.repo.create_demurrage(demurrage)
        self._recalculate_demurrage_charge(demurrage, unit)

        self.db.commit()
        return self.repo.get_by_id(unit.id)

    def update_container(
        self,
        container_id: int,
        payload: ContainerLifecycleUnitUpdate,
        user_id: Optional[int] = None,
    ) -> ContainerLifecycleUnit:
        unit = self.repo.get_by_id(container_id)
        if not unit:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Container unit #{container_id} not found.",
            )

        check_version_conflict(unit, expected_version=payload.version, table_name="container_lifecycle_units")

        if payload.container_number is not None:
            clean_num = validate_container_number(payload.container_number)
            if clean_num != unit.container_number:
                existing = self.repo.get_by_number(unit.shipment_id, clean_num)
                if existing and existing.id != container_id:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail=f"Container {clean_num} already exists in this shipment.",
                    )
                demurrage = self.repo.get_demurrage_by_container_id(container_id)
                if demurrage and (demurrage.daily_demurrage_rate or 0.0) > 0:
                    self._assert_no_duplicate_tracked_demurrage(
                        unit.shipment_id, clean_num, current_charge_id=demurrage.id
                    )
                unit.container_number = clean_num

        if payload.seal_number is not None:
            unit.seal_number = payload.seal_number.strip() if payload.seal_number else None
        if payload.iso_type is not None:
            unit.iso_type = payload.iso_type.strip().upper()

        new_tare = payload.tare_weight if payload.tare_weight is not None else unit.tare_weight
        new_payload = payload.payload_weight if payload.payload_weight is not None else unit.payload_weight
        new_gross = payload.gross_weight if payload.gross_weight is not None else unit.gross_weight
        new_vgm = payload.vgm_weight if payload.vgm_weight is not None else unit.vgm_weight
        validate_container_weights(new_tare, new_payload, new_gross, new_vgm)

        unit.tare_weight = new_tare
        unit.payload_weight = new_payload
        unit.gross_weight = new_gross
        unit.vgm_weight = new_vgm

        new_discharge = payload.discharge_date if payload.discharge_date is not None else unit.discharge_date
        new_gate_out = payload.gate_out_held_date if payload.gate_out_held_date is not None else unit.gate_out_held_date
        new_empty = payload.empty_returned_date if payload.empty_returned_date is not None else unit.empty_returned_date
        validate_container_dates(new_discharge, new_gate_out, new_empty)

        verify_and_bump_version_or_409(
            unit, expected_version=payload.version, table_name="container_lifecycle_units", db=self.db
        )

        unit.discharge_date = new_discharge
        unit.gate_out_held_date = new_gate_out
        unit.empty_returned_date = new_empty

        # Dynamic state progression
        if payload.status is not None:
            unit.status = payload.status.value if isinstance(payload.status, ContainerStatus) else payload.status
        else:
            if unit.status != ContainerStatus.DAMAGED.value:
                if unit.empty_returned_date:
                    unit.status = ContainerStatus.RETURNED_EMPTY.value
                elif unit.gate_out_held_date:
                    unit.status = ContainerStatus.GATE_OUT_HELD.value
                elif unit.discharge_date:
                    unit.status = ContainerStatus.DISCHARGED.value

        if payload.notes is not None:
            unit.notes = payload.notes

        unit.updated_by_user_id = user_id
        unit.updated_at = datetime.now(timezone.utc)

        # Synchronize demurrage charges
        demurrage = self.repo.get_demurrage_by_container_id(unit.id)
        if demurrage:
            if payload.empty_returned_date is not None:
                demurrage.actual_return_date = new_empty
            self._recalculate_demurrage_charge(demurrage, unit)
            bump_version_only(demurrage, table_name="container_demurrage_charges", db=self.db)

        self.db.commit()
        return self.repo.get_by_id(unit.id)

    def soft_delete_container(
        self, container_id: int, user_id: Optional[int] = None, expected_version: Optional[int] = None
    ) -> bool:
        unit = self.repo.get_by_id(container_id)
        if not unit:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Container unit #{container_id} not found.",
            )
        verify_and_bump_version_or_409(
            unit, expected_version=expected_version, table_name="container_lifecycle_units", db=self.db
        )
        unit.is_deleted = True
        unit.updated_by_user_id = user_id
        unit.updated_at = datetime.now(timezone.utc)

        demurrage = self.repo.get_demurrage_by_container_id(container_id)
        if demurrage:
            demurrage.is_deleted = True
            demurrage.updated_by_user_id = user_id
            demurrage.updated_at = datetime.now(timezone.utc)
            bump_version_only(demurrage, table_name="container_demurrage_charges", db=self.db)

        self.db.commit()
        return True

    def calculate_demurrage(
        self,
        container_id: int,
        user_id: Optional[int] = None,
    ) -> DemurrageCalculationResult:
        unit = self.repo.get_by_id(container_id)
        if not unit:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Container unit #{container_id} not found.",
            )

        demurrage = self.repo.get_demurrage_by_container_id(container_id)
        # D18: Block manual demurrage charge updates if an unlinked active tracked session exists.
        self._assert_no_duplicate_tracked_demurrage(
            unit.shipment_id,
            unit.container_number,
            current_charge_id=demurrage.id if demurrage else None,
        )
        if not demurrage:
            demurrage = ContainerDemurrageCharge(
                container_id=unit.id,
                free_time_days=14,
                daily_demurrage_rate=0.0,
                created_by_user_id=user_id,
            )
            self.repo.create_demurrage(demurrage)
        else:
            bump_version_only(demurrage, table_name="container_demurrage_charges", db=self.db)

        self._recalculate_demurrage_charge(demurrage, unit)
        self.db.commit()

        effective_return = demurrage.actual_return_date or unit.empty_returned_date
        return DemurrageCalculationResult(
            container_id=unit.id,
            free_time_days=demurrage.free_time_days,
            free_time_end_date=demurrage.free_time_end_date,
            effective_return_date=effective_return,
            days_overdue=demurrage.days_overdue,
            daily_demurrage_rate=demurrage.daily_demurrage_rate,
            total_demurrage_amount=demurrage.total_demurrage_amount,
            currency=demurrage.currency,
        )

    def update_demurrage_settings(
        self,
        container_id: int,
        payload: ContainerDemurrageUpdate,
        user_id: Optional[int] = None,
    ) -> ContainerDemurrageCharge:
        unit = self.repo.get_by_id(container_id)
        if not unit:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Container unit #{container_id} not found.",
            )

        demurrage = self.repo.get_demurrage_by_container_id(container_id)
        # D18: Block manual demurrage charge updates if an unlinked active tracked session exists.
        self._assert_no_duplicate_tracked_demurrage(
            unit.shipment_id,
            unit.container_number,
            current_charge_id=demurrage.id if demurrage else None,
        )
        if not demurrage:
            demurrage = ContainerDemurrageCharge(
                container_id=unit.id,
                created_by_user_id=user_id,
            )
            self.repo.create_demurrage(demurrage)
        else:
            verify_and_bump_version_or_409(
                demurrage, expected_version=payload.version, table_name="container_demurrage_charges", db=self.db
            )

        if payload.free_time_days is not None:
            demurrage.free_time_days = payload.free_time_days
        if payload.free_time_end_date is not None:
            demurrage.free_time_end_date = payload.free_time_end_date
        if payload.daily_demurrage_rate is not None:
            demurrage.daily_demurrage_rate = payload.daily_demurrage_rate
        if payload.actual_return_date is not None:
            demurrage.actual_return_date = payload.actual_return_date
        if payload.currency is not None:
            demurrage.currency = payload.currency.upper()
        if payload.notes is not None:
            demurrage.notes = payload.notes

        demurrage.updated_by_user_id = user_id
        demurrage.updated_at = datetime.now(timezone.utc)

        self._recalculate_demurrage_charge(demurrage, unit)
        self.db.commit()
        return demurrage

    def _recalculate_demurrage_charge(
        self,
        demurrage: ContainerDemurrageCharge,
        unit: ContainerLifecycleUnit,
    ) -> None:
        """Internal helper for calculating demurrage accruals."""
        # 1. Calculate free_time_end_date from discharge_date if available
        if unit.discharge_date and demurrage.free_time_days:
            demurrage.free_time_end_date = unit.discharge_date + timedelta(days=demurrage.free_time_days)

        effective_return = demurrage.actual_return_date or unit.empty_returned_date
        # If returned, use actual return date. If not returned and free time expired, use today.
        comparison_date = effective_return or date.today()

        if demurrage.free_time_end_date and comparison_date > demurrage.free_time_end_date:
            days_over = (comparison_date - demurrage.free_time_end_date).days
            demurrage.days_overdue = max(0, days_over)
        else:
            demurrage.days_overdue = 0

        demurrage.total_demurrage_amount = q_money(
            to_decimal(demurrage.days_overdue) * to_decimal(demurrage.daily_demurrage_rate),
            MONEY_QUANTUM,
        )

    def sync_container_from_external_source(
        self,
        container_id: int,
        *,
        carrier_name: Optional[str] = None,
        bl_number: Optional[str] = None,
        client: Optional[ExternalTrackingInterface] = None,
        user_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        """
        Sync container lifecycle milestones using the unified ExternalTrackingInterface (MOCK by default).
        Degrades gracefully on external failures without breaking existing container data or screens.
        """
        unit = self.repo.get_by_id(container_id)
        if not unit:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Container unit #{container_id} not found.",
            )

        resolved_client = client or get_external_tracking_client(db=self.db)
        result = resolved_client.fetch_container_tracking(
            unit.container_number,
            carrier_name=carrier_name,
            bl_number=bl_number,
        )

        if not result.ok:
            safe_err = sanitize_log_message(result.error_message or "")
            return {
                "container_id": unit.id,
                "container_number": unit.container_number,
                "ok": False,
                "source_mode": result.source_mode,
                "sync_status": result.status,
                "error_code": result.error_code,
                "error_message": safe_err,
                "synced_at": result.synced_at.isoformat(),
                "updated": False,
            }

        updated = False
        if result.source_mode == "LIVE":
            if result.discharge_date and unit.discharge_date is None:
                unit.discharge_date = result.discharge_date
                updated = True
            if result.gate_out_date and unit.gate_out_held_date is None:
                unit.gate_out_held_date = result.gate_out_date
                updated = True
            if result.empty_returned_date and unit.empty_returned_date is None:
                unit.empty_returned_date = result.empty_returned_date
                updated = True

            new_status = unit.status
            if unit.empty_returned_date:
                new_status = ContainerStatus.RETURNED_EMPTY.value
            elif unit.gate_out_held_date:
                new_status = ContainerStatus.GATE_OUT_HELD.value
            elif unit.discharge_date:
                new_status = ContainerStatus.DISCHARGED.value
            if new_status != unit.status:
                unit.status = new_status
                updated = True

            if updated:
                bump_version_only(unit, table_name="container_lifecycle_units", db=self.db)
                note_marker = f"[{result.source_name}] {result.synced_at.strftime('%Y-%m-%d %H:%M')}"
                if note_marker not in (unit.notes or ""):
                    unit.notes = f"{unit.notes}\n{note_marker}".strip() if unit.notes else note_marker
                unit.updated_by_user_id = user_id
                unit.updated_at = datetime.now(timezone.utc)
                demurrage = self.repo.get_demurrage_by_container_id(container_id)
                if demurrage:
                    if unit.empty_returned_date and not demurrage.actual_return_date:
                        demurrage.actual_return_date = unit.empty_returned_date
                    self._recalculate_demurrage_charge(demurrage, unit)
                    bump_version_only(demurrage, table_name="container_demurrage_charges", db=self.db)
                self.db.commit()

        return {
            "container_id": unit.id,
            "container_number": unit.container_number,
            "ok": True,
            "source_mode": result.source_mode,
            "sync_status": result.status,
            "status": unit.status,
            "current_location": result.current_location,
            "latest_move": result.latest_move,
            "synced_at": result.synced_at.isoformat(),
            "updated": updated,
        }
