"""Service layer for DEC-EXT-06/07 Stage 3 (PR-1C) packing lists, handling units & lot evidence."""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from modules.audit_logs.service import AuditLogService
from modules.common.concurrency import begin_write_tx, cas_update

from .model import (
    HandlingUnit,
    HandlingUnitContent,
    PackingList,
    PackingLotRecord,
)
from .repository import PackingListsRepository
from .schemas import (
    HandlingUnitContentCreate,
    HandlingUnitContentUpdate,
    HandlingUnitCreate,
    HandlingUnitUpdate,
    PackingListCreate,
    PackingListUpdate,
    PackingLotRecordCreate,
    PackingLotRecordUpdate,
)
from .validators import (
    compute_volume_cbm_from_dims,
    ensure_lot_evidence_consistency,
    ensure_net_le_gross,
    pl_error,
    round_4dp,
)

_ZERO = Decimal("0.0000")
_EDITABLE_STATUSES = frozenset({"DRAFT"})
_LOCKED_STATUSES = frozenset({"CONFIRMED", "SUPERSEDED", "CANCELLED"})


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _is_unique_violation(exc: IntegrityError) -> bool:
    return "unique" in str(getattr(exc, "orig", exc)).lower()


def _iso(val: Any) -> Any:
    if isinstance(val, (datetime, date)):
        return val.isoformat()
    if isinstance(val, Decimal):
        return str(val)
    return val


def _packing_list_snapshot(row: PackingList) -> Dict[str, Any]:
    return {
        "packing_list_id": row.packing_list_id,
        "document_id": row.document_id,
        "source_version_id": row.source_version_id,
        "supplier_id": row.supplier_id,
        "import_file_id": row.import_file_id,
        "invoice_id": row.invoice_id,
        "packing_list_number": row.packing_list_number,
        "packing_date": _iso(row.packing_date),
        "declared_package_count": row.declared_package_count,
        "computed_package_count": row.computed_package_count,
        "declared_gross_weight_kg": _iso(row.declared_gross_weight_kg),
        "computed_gross_weight_kg": _iso(row.computed_gross_weight_kg),
        "declared_net_weight_kg": _iso(row.declared_net_weight_kg),
        "computed_net_weight_kg": _iso(row.computed_net_weight_kg),
        "declared_parcel_volume_cbm": _iso(row.declared_parcel_volume_cbm),
        "declared_loading_volume_cbm": _iso(row.declared_loading_volume_cbm),
        "computed_parcel_volume_cbm": _iso(row.computed_parcel_volume_cbm),
        "status": row.status,
        "version": row.version,
        "is_active": row.is_active,
    }


def _aggregate_unit_metric(
    unit: HandlingUnit,
    attr: str,
    children_by_parent: Dict[Optional[int], List[HandlingUnit]],
    visited: set[int],
) -> Decimal:
    """Return unit's declared metric if present (avoiding double-counting children);
    otherwise recursively sum descendants that actually declare the metric.
    Never fabricates or prorates missing values.
    """
    if unit.handling_unit_id in visited:
        return _ZERO
    visited.add(unit.handling_unit_id)
    own = getattr(unit, attr)
    if own is not None:
        return Decimal(str(own))
    total = _ZERO
    for child in children_by_parent.get(unit.handling_unit_id, ()):
        total += _aggregate_unit_metric(child, attr, children_by_parent, visited)
    return total


def compute_packing_list_aggregates(active_units: List[HandlingUnit]) -> Dict[str, Any]:
    """Recompute packing list totals strictly from active handling units with real values.

    - `computed_package_count`: count of active top-level units (`parent_unit_id IS NULL`).
    - `computed_gross_weight_kg`, `computed_net_weight_kg`, `computed_parcel_volume_cbm`:
      sum across top-level trees (using the unit's own value when non-null, else descending
      to children that carry real values — preventing double-counting and never fabricating).
    """
    children_by_parent: Dict[Optional[int], List[HandlingUnit]] = defaultdict(list)
    active_ids = {u.handling_unit_id for u in active_units}
    top_level: List[HandlingUnit] = []
    for unit in active_units:
        if unit.parent_unit_id is None or unit.parent_unit_id not in active_ids:
            top_level.append(unit)
        else:
            children_by_parent[unit.parent_unit_id].append(unit)

    gross_total = _ZERO
    net_total = _ZERO
    vol_total = _ZERO
    for root in top_level:
        gross_total += _aggregate_unit_metric(root, "gross_weight_kg", children_by_parent, set())
        net_total += _aggregate_unit_metric(root, "net_weight_kg", children_by_parent, set())
        vol_total += _aggregate_unit_metric(root, "volume_cbm", children_by_parent, set())

    return {
        "computed_package_count": len(top_level),
        "computed_gross_weight_kg": round_4dp(gross_total),
        "computed_net_weight_kg": round_4dp(net_total),
        "computed_parcel_volume_cbm": round_4dp(vol_total),
    }


def _serialize_packing_list(row: PackingList) -> Dict[str, Any]:
    """Return dict with only active handling units for clean API presentation."""
    active_units = [u for u in (row.handling_units or []) if u.is_active]
    return {
        "packing_list_id": row.packing_list_id,
        "document_id": row.document_id,
        "source_version_id": row.source_version_id,
        "supplier_id": row.supplier_id,
        "import_file_id": row.import_file_id,
        "invoice_id": row.invoice_id,
        "packing_list_number": row.packing_list_number,
        "packing_date": row.packing_date,
        "declared_package_count": row.declared_package_count,
        "computed_package_count": row.computed_package_count,
        "declared_gross_weight_kg": row.declared_gross_weight_kg,
        "computed_gross_weight_kg": row.computed_gross_weight_kg,
        "declared_net_weight_kg": row.declared_net_weight_kg,
        "computed_net_weight_kg": row.computed_net_weight_kg,
        "declared_parcel_volume_cbm": row.declared_parcel_volume_cbm,
        "declared_loading_volume_cbm": row.declared_loading_volume_cbm,
        "computed_parcel_volume_cbm": row.computed_parcel_volume_cbm,
        "status": row.status,
        "notes": row.notes,
        "version": row.version,
        "is_active": bool(row.is_active),
        "created_at": row.created_at,
        "created_by": row.created_by,
        "updated_at": row.updated_at,
        "updated_by": row.updated_by,
        "handling_units": active_units,
        "lot_records": list(row.lot_records or []),
    }


class PackingListsService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = PackingListsRepository(db)
        self.audit = AuditLogService(db)

    # ── Reference & lifecycle guards ─────────────────────────────────────────

    def _validate_header_refs(
        self,
        *,
        document_id: Optional[int] = None,
        source_version_id: Optional[int] = None,
        supplier_id: Optional[int] = None,
        import_file_id: Optional[int] = None,
        invoice_id: Optional[int] = None,
    ) -> None:
        if document_id is not None and not self.repo.document_exists(document_id):
            raise pl_error(404, "PACKING_LIST_INVALID_REF")
        if source_version_id is not None and not self.repo.document_version_exists(source_version_id):
            raise pl_error(404, "PACKING_LIST_INVALID_REF")
        if supplier_id is not None and not self.repo.supplier_exists(supplier_id):
            raise pl_error(404, "PACKING_LIST_INVALID_REF")
        if import_file_id is not None and not self.repo.import_file_exists(import_file_id):
            raise pl_error(404, "PACKING_LIST_INVALID_REF")
        if invoice_id is not None and not self.repo.invoice_exists(invoice_id):
            raise pl_error(404, "PACKING_LIST_INVALID_REF")

    def _validate_content_refs(
        self,
        *,
        invoice_line_id: Optional[int] = None,
        po_line_item_id: Optional[int] = None,
        master_item_id: Optional[int] = None,
    ) -> None:
        if invoice_line_id is not None and not self.repo.invoice_line_exists(invoice_line_id):
            raise pl_error(404, "PACKING_LIST_INVALID_REF")
        if po_line_item_id is not None and not self.repo.po_line_item_exists(po_line_item_id):
            raise pl_error(404, "PACKING_LIST_INVALID_REF")
        if master_item_id is not None and not self.repo.master_item_exists(master_item_id):
            raise pl_error(404, "PACKING_LIST_INVALID_REF")

    def _validate_unit_parent(
        self,
        *,
        packing_list_id: int,
        parent_unit_id: Optional[int],
        self_unit_id: Optional[int] = None,
    ) -> None:
        if parent_unit_id is None:
            return
        if self_unit_id is not None and parent_unit_id == self_unit_id:
            raise pl_error(422, "HANDLING_UNIT_CYCLE_DETECTED")
        parent = self.repo.get_unit(parent_unit_id)
        if parent is None or not parent.is_active or parent.packing_list_id != packing_list_id:
            raise pl_error(422, "HANDLING_UNIT_PARENT_INVALID")
        # Walk ancestor chain to prevent cycles when re-parenting an existing unit.
        if self_unit_id is not None:
            seen = {self_unit_id}
            cursor: Optional[HandlingUnit] = parent
            while cursor is not None:
                if cursor.handling_unit_id in seen:
                    raise pl_error(422, "HANDLING_UNIT_CYCLE_DETECTED")
                seen.add(cursor.handling_unit_id)
                if cursor.parent_unit_id is None:
                    break
                cursor = self.repo.get_unit(cursor.parent_unit_id)

    def _validate_lot_unit(
        self,
        *,
        packing_list_id: int,
        handling_unit_id: Optional[int],
        linkage_evidence_type: str,
    ) -> None:
        ensure_lot_evidence_consistency(handling_unit_id, linkage_evidence_type)
        if handling_unit_id is not None:
            unit = self.repo.get_unit(handling_unit_id)
            if unit is None or not unit.is_active or unit.packing_list_id != packing_list_id:
                raise pl_error(422, "PACKING_LOT_UNIT_INVALID")

    def _require_active_packing_list(self, packing_list_id: int) -> PackingList:
        pl = self.repo.get_packing_list(packing_list_id)
        if pl is None or not pl.is_active:
            raise pl_error(404, "PACKING_LIST_NOT_FOUND")
        return pl

    def _ensure_editable(self, pl: PackingList) -> None:
        if pl.status not in _EDITABLE_STATUSES:
            raise pl_error(409, "PACKING_LIST_LOCKED")

    def _cas_bump_pl(
        self,
        packing_list_id: int,
        *,
        expected_version: Optional[int],
        actor: str,
        extra_values: Optional[Dict[str, Any]] = None,
    ) -> int:
        values: Dict[str, Any] = {
            **(extra_values or {}),
            "updated_at": _now(),
            "updated_by": actor,
        }
        return cas_update(
            self.db,
            PackingList,
            packing_list_id,
            values,
            expected_version=expected_version,
            extra_where=[PackingList.is_active.is_(True)],
            entity_name="PackingList",
            pk_column=PackingList.packing_list_id,
            current_user_name=actor,
            not_found_detail={"code": "PACKING_LIST_NOT_FOUND", "message": "Packing list not found."},
        )

    def _recompute_and_bump_tx(
        self,
        packing_list_id: int,
        *,
        expected_version: int,
        actor: str,
    ) -> int:
        active_units = self.repo.list_active_units(packing_list_id)
        agg = compute_packing_list_aggregates(active_units)
        return self._cas_bump_pl(
            packing_list_id,
            expected_version=expected_version,
            actor=actor,
            extra_values=agg,
        )

    def _build_content_orm(
        self,
        handling_unit_id: Optional[int],
        payload: HandlingUnitContentCreate,
        actor: str,
    ) -> HandlingUnitContent:
        self._validate_content_refs(
            invoice_line_id=payload.invoice_line_id,
            po_line_item_id=payload.po_line_item_id,
            master_item_id=payload.master_item_id,
        )
        return HandlingUnitContent(
            handling_unit_id=handling_unit_id,
            invoice_line_id=payload.invoice_line_id,
            po_line_item_id=payload.po_line_item_id,
            master_item_id=payload.master_item_id,
            supplier_item_code_raw=payload.supplier_item_code_raw,
            description_en=payload.description_en,
            quantity=payload.quantity,
            uom_code=payload.uom_code.upper(),
            color_label=payload.color_label,
            net_weight_kg=payload.net_weight_kg,
            created_by=actor,
            updated_by=actor,
        )

    def _build_unit_orm(
        self,
        packing_list_id: Optional[int],
        payload: HandlingUnitCreate,
        actor: str,
    ) -> HandlingUnit:
        if payload.container_id is not None and not self.repo.container_exists(payload.container_id):
            raise pl_error(404, "PACKING_LIST_INVALID_REF")
        ensure_net_le_gross(payload.net_weight_kg, payload.gross_weight_kg)
        volume = (
            payload.volume_cbm
            if payload.volume_cbm is not None
            else compute_volume_cbm_from_dims(payload.length_cm, payload.width_cm, payload.height_cm)
        )
        unit = HandlingUnit(
            packing_list_id=packing_list_id,
            parent_unit_id=payload.parent_unit_id,
            container_id=payload.container_id,
            unit_code=payload.unit_code,
            unit_type=payload.unit_type,
            marks_and_numbers=payload.marks_and_numbers,
            length_cm=payload.length_cm,
            width_cm=payload.width_cm,
            height_cm=payload.height_cm,
            volume_cbm=volume,
            gross_weight_kg=payload.gross_weight_kg,
            net_weight_kg=payload.net_weight_kg,
            is_active=True,
            created_by=actor,
            updated_by=actor,
        )
        unit.contents = [self._build_content_orm(None, c, actor) for c in payload.contents]
        return unit

    def _build_lot_orm(
        self,
        packing_list_id: Optional[int],
        payload: PackingLotRecordCreate,
        actor: str,
    ) -> PackingLotRecord:
        self._validate_content_refs(
            invoice_line_id=payload.invoice_line_id,
            master_item_id=payload.master_item_id,
        )
        ensure_lot_evidence_consistency(payload.handling_unit_id, payload.linkage_evidence_type)
        return PackingLotRecord(
            packing_list_id=packing_list_id,
            handling_unit_id=payload.handling_unit_id,
            invoice_line_id=payload.invoice_line_id,
            master_item_id=payload.master_item_id,
            lot_number=payload.lot_number,
            dye_lot_number=payload.dye_lot_number,
            quantity=payload.quantity,
            uom_code=payload.uom_code.upper() if payload.uom_code else None,
            linkage_evidence_type=payload.linkage_evidence_type,
            evidence_reference=payload.evidence_reference,
            notes=payload.notes,
            created_by=actor,
            updated_by=actor,
        )

    # ── Packing Lists CRUD & Confirm ─────────────────────────────────────────

    def list_packing_lists(
        self,
        *,
        supplier_id: Optional[int] = None,
        import_file_id: Optional[int] = None,
        invoice_id: Optional[int] = None,
        status: Optional[str] = None,
        include_inactive: bool = False,
    ) -> Dict[str, Any]:
        rows = self.repo.list_packing_lists(
            supplier_id=supplier_id,
            import_file_id=import_file_id,
            invoice_id=invoice_id,
            status=status,
            include_inactive=include_inactive,
        )
        return {"items": [_serialize_packing_list(r) for r in rows], "total": len(rows)}

    def get_packing_list(self, packing_list_id: int) -> PackingList:
        pl = self.repo.get_packing_list(packing_list_id)
        if pl is None:
            raise pl_error(404, "PACKING_LIST_NOT_FOUND")
        return pl

    def get_packing_list_response(self, packing_list_id: int) -> Dict[str, Any]:
        return _serialize_packing_list(self.get_packing_list(packing_list_id))

    def create_packing_list(self, payload: PackingListCreate, *, actor: str) -> Dict[str, Any]:
        self._validate_header_refs(
            document_id=payload.document_id,
            source_version_id=payload.source_version_id,
            supplier_id=payload.supplier_id,
            import_file_id=payload.import_file_id,
            invoice_id=payload.invoice_id,
        )
        ensure_net_le_gross(payload.declared_net_weight_kg, payload.declared_gross_weight_kg)

        seen_codes = set()
        for unit_p in payload.handling_units:
            if unit_p.unit_code in seen_codes:
                raise pl_error(409, "HANDLING_UNIT_DUPLICATE_CODE")
            seen_codes.add(unit_p.unit_code)
            if unit_p.parent_unit_id is not None:
                # New packing list has no existing parent units yet.
                raise pl_error(422, "HANDLING_UNIT_PARENT_INVALID")

        for lot_p in payload.lot_records:
            if lot_p.handling_unit_id is not None:
                # New packing list has no existing handling unit IDs yet.
                raise pl_error(422, "PACKING_LOT_UNIT_INVALID")

        pl = PackingList(
            document_id=payload.document_id,
            source_version_id=payload.source_version_id,
            supplier_id=payload.supplier_id,
            import_file_id=payload.import_file_id,
            invoice_id=payload.invoice_id,
            packing_list_number=payload.packing_list_number,
            packing_date=payload.packing_date,
            declared_package_count=payload.declared_package_count,
            declared_gross_weight_kg=payload.declared_gross_weight_kg,
            declared_net_weight_kg=payload.declared_net_weight_kg,
            declared_parcel_volume_cbm=payload.declared_parcel_volume_cbm,
            declared_loading_volume_cbm=payload.declared_loading_volume_cbm,
            status="DRAFT",
            notes=payload.notes,
            version=1,
            is_active=True,
            created_by=actor,
            updated_by=actor,
        )
        pl.handling_units = [self._build_unit_orm(None, u, actor) for u in payload.handling_units]
        pl.lot_records = [self._build_lot_orm(None, lr, actor) for lr in payload.lot_records]

        try:
            self.db.add(pl)
            self.db.flush()
            agg = compute_packing_list_aggregates([u for u in pl.handling_units if u.is_active])
            for k, v in agg.items():
                setattr(pl, k, v)
            if pl.import_file_id:
                from modules.import_documentation.readiness_clearance_service import (
                    invalidate_readiness_clearance_for_file,
                )
                invalidate_readiness_clearance_for_file(
                    self.db,
                    pl.import_file_id,
                    reason=f"Packing list {pl.packing_list_number or pl.packing_list_id} created",
                    actor=actor,
                    commit=False,
                )
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            if _is_unique_violation(exc):
                raise pl_error(409, "HANDLING_UNIT_DUPLICATE_CODE") from exc
            raise

        created = self.get_packing_list(pl.packing_list_id)
        self.audit.log_activity(
            entity_type="PackingList",
            entity_id=int(created.packing_list_id),
            entity_code=created.packing_list_number or f"PL-{created.packing_list_id}",
            action="CREATE",
            performed_by=actor,
            old_data=None,
            new_data=_packing_list_snapshot(created),
        )
        return _serialize_packing_list(created)

    def update_packing_list(
        self,
        packing_list_id: int,
        payload: PackingListUpdate,
        *,
        actor: str,
    ) -> Dict[str, Any]:
        begin_write_tx(self.db)
        try:
            pl = self._require_active_packing_list(packing_list_id)
            self._ensure_editable(pl)

            data = payload.model_dump(exclude_unset=True)
            expected_version = data.pop("expected_version", None)

            self._validate_header_refs(
                document_id=data.get("document_id"),
                source_version_id=data.get("source_version_id"),
                supplier_id=data.get("supplier_id"),
                import_file_id=data.get("import_file_id"),
                invoice_id=data.get("invoice_id"),
            )

            eff_net = data["declared_net_weight_kg"] if "declared_net_weight_kg" in data else pl.declared_net_weight_kg
            eff_gross = (
                data["declared_gross_weight_kg"] if "declared_gross_weight_kg" in data else pl.declared_gross_weight_kg
            )
            ensure_net_le_gross(eff_net, eff_gross)

            old_data = _packing_list_snapshot(pl)
            old_import_file_id = pl.import_file_id
            self._cas_bump_pl(
                packing_list_id,
                expected_version=expected_version,
                actor=actor,
                extra_values=data,
            )
            eff_file_id = data.get("import_file_id") if "import_file_id" in data else old_import_file_id
            for fid in {old_import_file_id, eff_file_id}:
                if fid:
                    from modules.import_documentation.readiness_clearance_service import (
                        invalidate_readiness_clearance_for_file,
                    )
                    invalidate_readiness_clearance_for_file(
                        self.db,
                        fid,
                        reason=f"Packing list {pl.packing_list_number or pl.packing_list_id} updated",
                        actor=actor,
                        commit=False,
                    )
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise

        updated = self.get_packing_list(packing_list_id)
        self.audit.log_activity(
            entity_type="PackingList",
            entity_id=int(updated.packing_list_id),
            entity_code=updated.packing_list_number or f"PL-{updated.packing_list_id}",
            action="UPDATE",
            performed_by=actor,
            old_data=old_data,
            new_data=_packing_list_snapshot(updated),
        )
        return _serialize_packing_list(updated)

    def confirm_packing_list(
        self,
        packing_list_id: int,
        *,
        actor: str,
        expected_version: Optional[int] = None,
    ) -> Dict[str, Any]:
        begin_write_tx(self.db)
        try:
            pl = self._require_active_packing_list(packing_list_id)
            if pl.status != "DRAFT":
                raise pl_error(409, "PACKING_LIST_LOCKED")

            old_data = _packing_list_snapshot(pl)
            active_units = self.repo.list_active_units(packing_list_id)
            agg = compute_packing_list_aggregates(active_units)
            self._cas_bump_pl(
                packing_list_id,
                expected_version=expected_version if expected_version is not None else int(pl.version),
                actor=actor,
                extra_values={**agg, "status": "CONFIRMED"},
            )
            if pl.import_file_id:
                from modules.import_documentation.readiness_clearance_service import (
                    invalidate_readiness_clearance_for_file,
                )
                invalidate_readiness_clearance_for_file(
                    self.db,
                    pl.import_file_id,
                    reason=f"Packing list {pl.packing_list_number or pl.packing_list_id} confirmed",
                    actor=actor,
                    commit=False,
                )
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise

        updated = self.get_packing_list(packing_list_id)
        self.audit.log_activity(
            entity_type="PackingList",
            entity_id=int(updated.packing_list_id),
            entity_code=updated.packing_list_number or f"PL-{updated.packing_list_id}",
            action="APPROVE",
            performed_by=actor,
            old_data=old_data,
            new_data=_packing_list_snapshot(updated),
        )
        return _serialize_packing_list(updated)

    def soft_delete_packing_list(
        self,
        packing_list_id: int,
        *,
        actor: str,
        expected_version: Optional[int] = None,
    ) -> Dict[str, Any]:
        begin_write_tx(self.db)
        try:
            pl = self._require_active_packing_list(packing_list_id)
            if pl.status in _LOCKED_STATUSES:
                raise pl_error(409, "PACKING_LIST_LOCKED")

            old_data = _packing_list_snapshot(pl)
            self._cas_bump_pl(
                packing_list_id,
                expected_version=expected_version,
                actor=actor,
                extra_values={"is_active": False},
            )
            if pl.import_file_id:
                from modules.import_documentation.readiness_clearance_service import (
                    invalidate_readiness_clearance_for_file,
                )
                invalidate_readiness_clearance_for_file(
                    self.db,
                    pl.import_file_id,
                    reason=f"Packing list {pl.packing_list_number or pl.packing_list_id} deleted",
                    actor=actor,
                    commit=False,
                )
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise

        updated = self.get_packing_list(packing_list_id)
        self.audit.log_activity(
            entity_type="PackingList",
            entity_id=int(updated.packing_list_id),
            entity_code=updated.packing_list_number or f"PL-{updated.packing_list_id}",
            action="DELETE",
            performed_by=actor,
            old_data=old_data,
            new_data=_packing_list_snapshot(updated),
        )
        return _serialize_packing_list(updated)

    # ── Handling Units CRUD ──────────────────────────────────────────────────

    def add_unit(
        self, packing_list_id: int, payload: HandlingUnitCreate, *, actor: str
    ) -> HandlingUnit:
        begin_write_tx(self.db)
        try:
            pl = self._require_active_packing_list(packing_list_id)
            self._ensure_editable(pl)
            expected_version = int(pl.version)

            if self.repo.find_unit_by_code(packing_list_id, payload.unit_code) is not None:
                raise pl_error(409, "HANDLING_UNIT_DUPLICATE_CODE")
            self._validate_unit_parent(
                packing_list_id=packing_list_id,
                parent_unit_id=payload.parent_unit_id,
            )

            unit = self._build_unit_orm(packing_list_id, payload, actor)
            self.db.add(unit)
            self.db.flush()
            self._recompute_and_bump_tx(packing_list_id, expected_version=expected_version, actor=actor)
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            if _is_unique_violation(exc):
                raise pl_error(409, "HANDLING_UNIT_DUPLICATE_CODE") from exc
            raise
        except Exception:
            self.db.rollback()
            raise
        self.db.refresh(unit)
        return unit

    def update_unit(
        self, handling_unit_id: int, payload: HandlingUnitUpdate, *, actor: str
    ) -> HandlingUnit:
        begin_write_tx(self.db)
        try:
            unit = self.repo.get_unit(handling_unit_id)
            if unit is None or not unit.is_active:
                raise pl_error(404, "HANDLING_UNIT_NOT_FOUND")
            pl = self._require_active_packing_list(unit.packing_list_id)
            self._ensure_editable(pl)
            expected_version = int(pl.version)

            data = payload.model_dump(exclude_unset=True)
            if "unit_code" in data:
                if (
                    self.repo.find_unit_by_code(
                        unit.packing_list_id, data["unit_code"], exclude_unit_id=handling_unit_id
                    )
                    is not None
                ):
                    raise pl_error(409, "HANDLING_UNIT_DUPLICATE_CODE")
            if "parent_unit_id" in data:
                self._validate_unit_parent(
                    packing_list_id=unit.packing_list_id,
                    parent_unit_id=data["parent_unit_id"],
                    self_unit_id=handling_unit_id,
                )
            if "container_id" in data and data["container_id"] is not None:
                if not self.repo.container_exists(data["container_id"]):
                    raise pl_error(404, "PACKING_LIST_INVALID_REF")

            eff_net = data["net_weight_kg"] if "net_weight_kg" in data else unit.net_weight_kg
            eff_gross = data["gross_weight_kg"] if "gross_weight_kg" in data else unit.gross_weight_kg
            ensure_net_le_gross(eff_net, eff_gross)

            for k, v in data.items():
                setattr(unit, k, v)

            dims_touched = any(f in data for f in ("length_cm", "width_cm", "height_cm"))
            if "volume_cbm" not in data and dims_touched:
                unit.volume_cbm = compute_volume_cbm_from_dims(unit.length_cm, unit.width_cm, unit.height_cm)

            unit.updated_at = _now()
            unit.updated_by = actor
            self.db.flush()
            self._recompute_and_bump_tx(unit.packing_list_id, expected_version=expected_version, actor=actor)
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            if _is_unique_violation(exc):
                raise pl_error(409, "HANDLING_UNIT_DUPLICATE_CODE") from exc
            raise
        except Exception:
            self.db.rollback()
            raise
        self.db.refresh(unit)
        return unit

    def delete_unit(self, handling_unit_id: int, *, actor: str) -> Dict[str, Any]:
        begin_write_tx(self.db)
        try:
            unit = self.repo.get_unit(handling_unit_id)
            if unit is None or not unit.is_active:
                raise pl_error(404, "HANDLING_UNIT_NOT_FOUND")
            pl = self._require_active_packing_list(unit.packing_list_id)
            self._ensure_editable(pl)
            if self.repo.has_active_child_units(handling_unit_id):
                raise pl_error(409, "HANDLING_UNIT_HAS_ACTIVE_CHILDREN")
            if self.repo.has_lot_records_for_unit(handling_unit_id):
                raise pl_error(409, "HANDLING_UNIT_HAS_ACTIVE_CHILDREN")
            if self.repo.has_delivery_note_lines_for_unit(handling_unit_id):
                raise pl_error(409, "HANDLING_UNIT_HAS_ACTIVE_CHILDREN")
            expected_version = int(pl.version)
            unit.is_active = False
            unit.updated_at = _now()
            unit.updated_by = actor
            self.db.flush()
            self._recompute_and_bump_tx(unit.packing_list_id, expected_version=expected_version, actor=actor)
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        return {"deleted": True, "handling_unit_id": handling_unit_id}

    # ── Handling Unit Contents CRUD ──────────────────────────────────────────

    def add_content(
        self, handling_unit_id: int, payload: HandlingUnitContentCreate, *, actor: str
    ) -> HandlingUnitContent:
        begin_write_tx(self.db)
        try:
            unit = self.repo.get_unit(handling_unit_id)
            if unit is None or not unit.is_active:
                raise pl_error(404, "HANDLING_UNIT_NOT_FOUND")
            pl = self._require_active_packing_list(unit.packing_list_id)
            self._ensure_editable(pl)
            expected_version = int(pl.version)

            content = self._build_content_orm(handling_unit_id, payload, actor)
            self.db.add(content)
            self.db.flush()
            self._cas_bump_pl(unit.packing_list_id, expected_version=expected_version, actor=actor)
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        self.db.refresh(content)
        return content

    def update_content(
        self, content_id: int, payload: HandlingUnitContentUpdate, *, actor: str
    ) -> HandlingUnitContent:
        begin_write_tx(self.db)
        try:
            content = self.repo.get_content(content_id)
            if content is None:
                raise pl_error(404, "HANDLING_UNIT_CONTENT_NOT_FOUND")
            unit = self.repo.get_unit(content.handling_unit_id)
            if unit is None or not unit.is_active:
                raise pl_error(404, "HANDLING_UNIT_NOT_FOUND")
            pl = self._require_active_packing_list(unit.packing_list_id)
            self._ensure_editable(pl)
            expected_version = int(pl.version)

            data = payload.model_dump(exclude_unset=True)
            self._validate_content_refs(
                invoice_line_id=data.get("invoice_line_id"),
                po_line_item_id=data.get("po_line_item_id"),
                master_item_id=data.get("master_item_id"),
            )
            for k, v in data.items():
                setattr(content, k, v)
            content.updated_at = _now()
            content.updated_by = actor
            self.db.flush()
            self._cas_bump_pl(unit.packing_list_id, expected_version=expected_version, actor=actor)
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        self.db.refresh(content)
        return content

    def delete_content(self, content_id: int, *, actor: str) -> Dict[str, Any]:
        begin_write_tx(self.db)
        try:
            content = self.repo.get_content(content_id)
            if content is None:
                raise pl_error(404, "HANDLING_UNIT_CONTENT_NOT_FOUND")
            unit = self.repo.get_unit(content.handling_unit_id)
            if unit is None or not unit.is_active:
                raise pl_error(404, "HANDLING_UNIT_NOT_FOUND")
            pl = self._require_active_packing_list(unit.packing_list_id)
            self._ensure_editable(pl)
            expected_version = int(pl.version)
            self.db.delete(content)
            self.db.flush()
            self._cas_bump_pl(unit.packing_list_id, expected_version=expected_version, actor=actor)
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        return {"deleted": True, "content_id": content_id}

    # ── Packing Lot Records CRUD ─────────────────────────────────────────────

    def list_lot_records(
        self,
        packing_list_id: int,
        *,
        handling_unit_id: Optional[int] = None,
        unlinked_only: bool = False,
    ) -> List[PackingLotRecord]:
        self._require_active_packing_list(packing_list_id)
        return self.repo.list_lot_records(
            packing_list_id,
            handling_unit_id=handling_unit_id,
            unlinked_only=unlinked_only,
        )

    def add_lot_record(
        self, packing_list_id: int, payload: PackingLotRecordCreate, *, actor: str
    ) -> PackingLotRecord:
        begin_write_tx(self.db)
        try:
            pl = self._require_active_packing_list(packing_list_id)
            self._ensure_editable(pl)
            expected_version = int(pl.version)

            self._validate_lot_unit(
                packing_list_id=packing_list_id,
                handling_unit_id=payload.handling_unit_id,
                linkage_evidence_type=payload.linkage_evidence_type,
            )
            lot = self._build_lot_orm(packing_list_id, payload, actor)
            self.db.add(lot)
            self.db.flush()
            self._cas_bump_pl(packing_list_id, expected_version=expected_version, actor=actor)
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            if "ck_plr_evidence" in str(getattr(exc, "orig", exc)).lower():
                raise pl_error(422, "PACKING_LOT_EVIDENCE_REQUIRED") from exc
            raise
        except Exception:
            self.db.rollback()
            raise
        self.db.refresh(lot)
        return lot

    def update_lot_record(
        self, lot_record_id: int, payload: PackingLotRecordUpdate, *, actor: str
    ) -> PackingLotRecord:
        begin_write_tx(self.db)
        try:
            lot = self.repo.get_lot_record(lot_record_id)
            if lot is None:
                raise pl_error(404, "PACKING_LOT_RECORD_NOT_FOUND")
            pl = self._require_active_packing_list(lot.packing_list_id)
            self._ensure_editable(pl)
            expected_version = int(pl.version)

            data = payload.model_dump(exclude_unset=True)
            self._validate_content_refs(
                invoice_line_id=data.get("invoice_line_id"),
                master_item_id=data.get("master_item_id"),
            )
            eff_unit_id = data["handling_unit_id"] if "handling_unit_id" in data else lot.handling_unit_id
            eff_evidence = (
                data["linkage_evidence_type"] if "linkage_evidence_type" in data else lot.linkage_evidence_type
            )
            self._validate_lot_unit(
                packing_list_id=lot.packing_list_id,
                handling_unit_id=eff_unit_id,
                linkage_evidence_type=eff_evidence,
            )
            for k, v in data.items():
                setattr(lot, k, v)
            lot.updated_at = _now()
            lot.updated_by = actor
            self.db.flush()
            self._cas_bump_pl(lot.packing_list_id, expected_version=expected_version, actor=actor)
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            if "ck_plr_evidence" in str(getattr(exc, "orig", exc)).lower():
                raise pl_error(422, "PACKING_LOT_EVIDENCE_REQUIRED") from exc
            raise
        except Exception:
            self.db.rollback()
            raise
        self.db.refresh(lot)
        return lot

    def delete_lot_record(self, lot_record_id: int, *, actor: str) -> Dict[str, Any]:
        begin_write_tx(self.db)
        try:
            lot = self.repo.get_lot_record(lot_record_id)
            if lot is None:
                raise pl_error(404, "PACKING_LOT_RECORD_NOT_FOUND")
            pl = self._require_active_packing_list(lot.packing_list_id)
            self._ensure_editable(pl)
            expected_version = int(pl.version)
            self.db.delete(lot)
            self.db.flush()
            self._cas_bump_pl(lot.packing_list_id, expected_version=expected_version, actor=actor)
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        return {"deleted": True, "lot_record_id": lot_record_id}
