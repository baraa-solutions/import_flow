"""Service layer for Batch 1 optional EGS tool (PR-1E).

Strictly non-blocking:
- Does NOT import or mutate any gatekeeper, invoice approval, file closure, or stage transition.
- Does NOT create any CRITICAL SystemNotification.
- Zero Arabic literals in stored writes.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from modules.audit_logs.service import AuditLogService
from modules.common import system_messages as sm
from modules.common.concurrency import begin_write_tx, cas_update

from .export_import_service import (
    HEADER_TO_FIELD,
    build_egs_workbook,
    compute_row_diffs,
    match_incoming_row,
    parse_egs_xlsx,
    workbook_to_bytes,
)
from .model import EgsCodeMapping
from .repository import EgsCodesRepository
from .schemas import EgsCodeMappingCreate, EgsCodeMappingUpdate
from .validators import (
    assemble_egs_code,
    build_validation_warnings,
    egs_error,
    normalize_item_code,
)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _is_unique_violation(exc: IntegrityError) -> bool:
    return "unique" in str(getattr(exc, "orig", exc)).lower()


def _iso(val: Any) -> Any:
    if isinstance(val, (datetime, date)):
        return val.isoformat()
    return val


def _mapping_snapshot(row: EgsCodeMapping) -> Dict[str, Any]:
    return {
        "egs_mapping_id": row.egs_mapping_id,
        "import_company_id": row.import_company_id,
        "supplier_id": row.supplier_id,
        "supplier_item_code": row.supplier_item_code,
        "normalized_item_code": row.normalized_item_code,
        "generated_egs_code": row.generated_egs_code,
        "final_egs_code": row.final_egs_code,
        "code_type": row.code_type,
        "item_code": row.item_code,
        "code_name": row.code_name,
        "code_name_2_ar": row.code_name_2_ar,
        "description": row.description,
        "description_ar": row.description_ar,
        "active_from": _iso(row.active_from),
        "active_to": _iso(row.active_to),
        "gpc_item_linked": row.gpc_item_linked,
        "egs_related_code": row.egs_related_code,
        "tracking_status": row.tracking_status,
        "last_import_file_id": row.last_import_file_id,
        "version": row.version,
        "is_active": bool(row.is_active),
    }


class EgsCodesService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = EgsCodesRepository(db)
        self.audit = AuditLogService(db)

    # ── Internal helpers ─────────────────────────────────────────────────────

    def _require_refs(
        self,
        *,
        import_company_id: int,
        supplier_id: int,
        last_import_file_id: Optional[int] = None,
    ) -> Tuple[Any, Any]:
        company = self.repo.get_import_company(import_company_id)
        if company is None:
            raise egs_error(404, "EGS_MAPPING_INVALID_REF")
        supplier = self.repo.get_supplier(supplier_id)
        if supplier is None:
            raise egs_error(404, "EGS_MAPPING_INVALID_REF")
        if last_import_file_id is not None and not self.repo.import_file_exists(last_import_file_id):
            raise egs_error(404, "EGS_MAPPING_INVALID_REF")
        return company, supplier

    def _require_active_mapping(self, egs_mapping_id: int) -> EgsCodeMapping:
        row = self.repo.get_mapping(egs_mapping_id)
        if row is None or not row.is_active:
            raise egs_error(404, "EGS_MAPPING_NOT_FOUND")
        return row

    def _compute_assembly_and_warnings(
        self,
        *,
        company: Any,
        supplier: Any,
        supplier_item_code: str,
        normalized_item_code: str,
        code_name_2_ar: Optional[str],
        description_ar: Optional[str],
        extra_raw_codes: Optional[List[str]] = None,
    ) -> Tuple[Optional[str], List[str], List[Dict[str, Any]]]:
        generated_code, missing_segments, assembly_warnings = assemble_egs_code(
            tax_no=getattr(company, "vat_id", None),
            country=getattr(supplier, "foreign_exporter_country_code", None),
            reg_type=getattr(supplier, "registration_type", None),
            exporter_reg=getattr(supplier, "foreign_exporter_id", None),
            item_code=supplier_item_code,
        )

        raw_formats = set(extra_raw_codes or [])
        raw_formats.add(supplier_item_code)
        dup_formats = sorted(raw_formats) if len(raw_formats) >= 2 else None

        warnings = build_validation_warnings(
            assembly_warnings=assembly_warnings,
            code_name_2_ar=code_name_2_ar,
            description_ar=description_ar,
            duplicate_raw_codes=dup_formats,
        )
        return generated_code, missing_segments, warnings

    def _cas_bump(
        self,
        egs_mapping_id: int,
        *,
        expected_version: Optional[int],
        actor: str,
        extra_values: Dict[str, Any],
    ) -> int:
        values: Dict[str, Any] = {
            **extra_values,
            "updated_at": _now(),
            "updated_by": actor,
        }
        return cas_update(
            self.db,
            EgsCodeMapping,
            egs_mapping_id,
            values,
            expected_version=expected_version,
            extra_where=[EgsCodeMapping.is_active.is_(True)],
            entity_name="EgsCodeMapping",
            pk_column=EgsCodeMapping.egs_mapping_id,
            current_user_name=actor,
            not_found_detail={
                "code": "EGS_MAPPING_NOT_FOUND",
                "message": sm.render_en("EGS_MAPPING_NOT_FOUND", {}, "note"),
            },
        )

    # ── CRUD ─────────────────────────────────────────────────────────────────

    def list_mappings(
        self,
        *,
        import_company_id: Optional[int] = None,
        supplier_id: Optional[int] = None,
        tracking_status: Optional[str] = None,
        include_inactive: bool = False,
    ) -> Dict[str, Any]:
        rows = self.repo.list_mappings(
            import_company_id=import_company_id,
            supplier_id=supplier_id,
            tracking_status=tracking_status,
            include_inactive=include_inactive,
        )
        return {"items": rows, "total": len(rows)}

    def get_mapping(self, egs_mapping_id: int) -> EgsCodeMapping:
        row = self.repo.get_mapping(egs_mapping_id)
        if row is None:
            raise egs_error(404, "EGS_MAPPING_NOT_FOUND")
        return row

    def lookup(
        self,
        *,
        import_company_id: int,
        supplier_id: int,
        supplier_item_code: str,
    ) -> Dict[str, Any]:
        row = self.repo.find_active_by_key(import_company_id, supplier_id, supplier_item_code)
        if row is None:
            return {"found": False, "reusable_egs_code": None, "mapping": None}
        reusable = row.final_egs_code or row.generated_egs_code
        return {"found": True, "reusable_egs_code": reusable, "mapping": row}

    def create_mapping(self, payload: EgsCodeMappingCreate, *, actor: str) -> EgsCodeMapping:
        company, supplier = self._require_refs(
            import_company_id=payload.import_company_id,
            supplier_id=payload.supplier_id,
            last_import_file_id=payload.last_import_file_id,
        )

        existing = self.repo.find_active_by_key(
            payload.import_company_id,
            payload.supplier_id,
            payload.supplier_item_code,
        )
        if existing is not None:
            raise egs_error(409, "EGS_MAPPING_DUPLICATE")

        norm_code = normalize_item_code(payload.supplier_item_code)
        siblings = self.repo.list_active_by_normalized_code(
            payload.import_company_id,
            payload.supplier_id,
            norm_code,
        )
        extra_raw_codes = [s.supplier_item_code for s in siblings]

        generated_code, _missing, warnings = self._compute_assembly_and_warnings(
            company=company,
            supplier=supplier,
            supplier_item_code=payload.supplier_item_code,
            normalized_item_code=norm_code,
            code_name_2_ar=payload.code_name_2_ar,
            description_ar=payload.description_ar,
            extra_raw_codes=extra_raw_codes,
        )

        row = EgsCodeMapping(
            import_company_id=payload.import_company_id,
            supplier_id=payload.supplier_id,
            supplier_item_code=payload.supplier_item_code,
            normalized_item_code=norm_code,
            generated_egs_code=generated_code,
            final_egs_code=payload.final_egs_code,
            code_type=payload.code_type,
            item_code=payload.item_code,
            code_name=payload.code_name,
            code_name_2_ar=payload.code_name_2_ar,
            description=payload.description,
            description_ar=payload.description_ar,
            active_from=payload.active_from,
            active_to=payload.active_to,
            gpc_item_linked=payload.gpc_item_linked,
            egs_related_code=payload.egs_related_code,
            tracking_status=payload.tracking_status,
            last_import_file_id=payload.last_import_file_id,
            validation_warnings_json=warnings,
            version=1,
            is_active=True,
            created_by=actor,
            updated_by=actor,
        )

        try:
            self.db.add(row)
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            if _is_unique_violation(exc):
                raise egs_error(409, "EGS_MAPPING_DUPLICATE") from exc
            raise

        self.db.refresh(row)
        self.audit.log_activity(
            entity_type="EgsCodeMapping",
            entity_id=int(row.egs_mapping_id),
            entity_code=f"EGS-{row.egs_mapping_id}",
            action="CREATE",
            performed_by=actor,
            old_data=None,
            new_data=_mapping_snapshot(row),
        )
        return row

    def update_mapping(
        self,
        egs_mapping_id: int,
        payload: EgsCodeMappingUpdate,
        *,
        actor: str,
    ) -> EgsCodeMapping:
        begin_write_tx(self.db)
        try:
            row = self._require_active_mapping(egs_mapping_id)
            data = payload.model_dump(exclude_unset=True)
            expected_version = data.pop("expected_version", None)

            eff_company_id = data.get("import_company_id", row.import_company_id)
            eff_supplier_id = data.get("supplier_id", row.supplier_id)
            eff_raw_code = data.get("supplier_item_code", row.supplier_item_code)
            eff_import_file_id = data.get("last_import_file_id", row.last_import_file_id)

            company, supplier = self._require_refs(
                import_company_id=eff_company_id,
                supplier_id=eff_supplier_id,
                last_import_file_id=eff_import_file_id,
            )

            dup = self.repo.find_active_by_key(
                eff_company_id,
                eff_supplier_id,
                eff_raw_code,
                exclude_mapping_id=egs_mapping_id,
            )
            if dup is not None:
                raise egs_error(409, "EGS_MAPPING_DUPLICATE")

            norm_code = normalize_item_code(eff_raw_code)
            siblings = [
                s
                for s in self.repo.list_active_by_normalized_code(
                    eff_company_id, eff_supplier_id, norm_code
                )
                if s.egs_mapping_id != egs_mapping_id
            ]
            extra_raw_codes = [s.supplier_item_code for s in siblings]

            eff_name_ar = data.get("code_name_2_ar", row.code_name_2_ar)
            eff_desc_ar = data.get("description_ar", row.description_ar)

            generated_code, _missing, warnings = self._compute_assembly_and_warnings(
                company=company,
                supplier=supplier,
                supplier_item_code=eff_raw_code,
                normalized_item_code=norm_code,
                code_name_2_ar=eff_name_ar,
                description_ar=eff_desc_ar,
                extra_raw_codes=extra_raw_codes,
            )

            data["normalized_item_code"] = norm_code
            data["generated_egs_code"] = generated_code
            data["validation_warnings_json"] = warnings

            old_data = _mapping_snapshot(row)
            self._cas_bump(
                egs_mapping_id,
                expected_version=expected_version,
                actor=actor,
                extra_values=data,
            )
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            if _is_unique_violation(exc):
                raise egs_error(409, "EGS_MAPPING_DUPLICATE") from exc
            raise
        except Exception:
            self.db.rollback()
            raise

        updated = self.get_mapping(egs_mapping_id)
        self.audit.log_activity(
            entity_type="EgsCodeMapping",
            entity_id=int(updated.egs_mapping_id),
            entity_code=f"EGS-{updated.egs_mapping_id}",
            action="UPDATE",
            performed_by=actor,
            old_data=old_data,
            new_data=_mapping_snapshot(updated),
        )
        return updated

    def soft_delete_mapping(
        self,
        egs_mapping_id: int,
        *,
        actor: str,
        expected_version: Optional[int] = None,
    ) -> EgsCodeMapping:
        begin_write_tx(self.db)
        try:
            row = self._require_active_mapping(egs_mapping_id)
            old_data = _mapping_snapshot(row)
            self._cas_bump(
                egs_mapping_id,
                expected_version=expected_version,
                actor=actor,
                extra_values={"is_active": False},
            )
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise

        updated = self.get_mapping(egs_mapping_id)
        self.audit.log_activity(
            entity_type="EgsCodeMapping",
            entity_id=int(updated.egs_mapping_id),
            entity_code=f"EGS-{updated.egs_mapping_id}",
            action="DELETE",
            performed_by=actor,
            old_data=old_data,
            new_data=_mapping_snapshot(updated),
        )
        return updated

    # ── Pre-export Summary & XLSX Export ─────────────────────────────────────

    def pre_export_summary(
        self,
        *,
        import_company_id: Optional[int] = None,
        supplier_id: Optional[int] = None,
        tracking_status: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Compute a strictly read-only, non-blocking pre-export summary."""
        rows = self.repo.list_mappings(
            import_company_id=import_company_id,
            supplier_id=supplier_id,
            tracking_status=tracking_status,
            include_inactive=False,
        )

        # Group raw formats by (import_company_id, supplier_id, normalized_item_code)
        formats_by_key: Dict[Tuple[int, int, str], set[str]] = defaultdict(set)
        for r in rows:
            formats_by_key[(r.import_company_id, r.supplier_id, r.normalized_item_code)].add(
                r.supplier_item_code
            )

        company_cache: Dict[int, Any] = {}
        supplier_cache: Dict[int, Any] = {}
        all_missing: set[str] = set()
        warning_counts: Counter[str] = Counter()
        summary_rows: List[Dict[str, Any]] = []
        ready_count = 0
        incomplete_count = 0

        for r in rows:
            if r.import_company_id not in company_cache:
                company_cache[r.import_company_id] = self.repo.get_import_company(r.import_company_id)
            if r.supplier_id not in supplier_cache:
                supplier_cache[r.supplier_id] = self.repo.get_supplier(r.supplier_id)

            company = company_cache[r.import_company_id]
            supplier = supplier_cache[r.supplier_id]
            raw_codes = sorted(formats_by_key[(r.import_company_id, r.supplier_id, r.normalized_item_code)])

            generated_code, missing_segments, warnings = self._compute_assembly_and_warnings(
                company=company,
                supplier=supplier,
                supplier_item_code=r.supplier_item_code,
                normalized_item_code=r.normalized_item_code,
                code_name_2_ar=r.code_name_2_ar,
                description_ar=r.description_ar,
                extra_raw_codes=raw_codes,
            )

            all_missing.update(missing_segments)
            for w in warnings:
                warning_counts[w["code"]] += 1

            reused_final = bool(r.final_egs_code)
            effective_item_code = r.final_egs_code if reused_final else generated_code
            if effective_item_code:
                ready_count += 1
            else:
                incomplete_count += 1

            summary_rows.append(
                {
                    "egs_mapping_id": r.egs_mapping_id,
                    "import_company_id": r.import_company_id,
                    "supplier_id": r.supplier_id,
                    "supplier_item_code": r.supplier_item_code,
                    "normalized_item_code": r.normalized_item_code,
                    "generated_egs_code": generated_code,
                    "final_egs_code": r.final_egs_code,
                    "effective_item_code": effective_item_code,
                    "reused_final_code": reused_final,
                    "missing_segments": missing_segments,
                    "warnings": warnings,
                    "tracking_status": r.tracking_status,
                    "code_type": r.code_type,
                    "code_name": r.code_name,
                    "code_name_2_ar": r.code_name_2_ar,
                    "description": r.description,
                    "description_ar": r.description_ar,
                    "active_from": r.active_from,
                    "active_to": r.active_to,
                    "gpc_item_linked": r.gpc_item_linked,
                    "egs_related_code": r.egs_related_code,
                }
            )

        return {
            "non_blocking": True,
            "total_rows": len(summary_rows),
            "ready_rows": ready_count,
            "incomplete_rows": incomplete_count,
            "missing_segments": sorted(all_missing),
            "warning_counts": dict(sorted(warning_counts.items())),
            "rows": summary_rows,
        }

    def export_xlsx_bytes(
        self,
        *,
        import_company_id: Optional[int] = None,
        supplier_id: Optional[int] = None,
        tracking_status: Optional[str] = None,
    ) -> bytes:
        """Build and return the EGS .xlsx bytes (never blocks on missing segments)."""
        summary = self.pre_export_summary(
            import_company_id=import_company_id,
            supplier_id=supplier_id,
            tracking_status=tracking_status,
        )
        wb = build_egs_workbook(summary["rows"])
        return workbook_to_bytes(wb)

    # ── Broker Re-Import Preview & Apply ─────────────────────────────────────

    def _build_import_preview_internal(
        self,
        *,
        file_bytes: bytes,
        filename: Optional[str],
        import_company_id: Optional[int],
        supplier_id: Optional[int],
    ) -> Tuple[Dict[str, Any], List[Tuple[EgsCodeMapping, Dict[str, Any]]]]:
        parsed_rows = parse_egs_xlsx(file_bytes, filename=filename)
        candidates = self.repo.list_mappings(
            import_company_id=import_company_id,
            supplier_id=supplier_id,
            include_inactive=False,
        )

        preview_rows: List[Dict[str, Any]] = []
        matched_pairs: List[Tuple[EgsCodeMapping, Dict[str, Any]]] = []
        matched_count = 0
        unmatched_count = 0
        ambiguous_count = 0

        for incoming in parsed_rows:
            status, match = match_incoming_row(incoming.get("item_code"), candidates)
            if status == "MATCHED" and match is not None:
                matched_count += 1
                diffs = compute_row_diffs(_mapping_snapshot(match), incoming)
                matched_pairs.append((match, incoming))
                preview_rows.append(
                    {
                        "row_number": incoming["row_number"],
                        "match_status": "MATCHED",
                        "egs_mapping_id": match.egs_mapping_id,
                        "supplier_item_code": match.supplier_item_code,
                        "incoming_item_code": incoming.get("item_code"),
                        "current_final_egs_code": match.final_egs_code,
                        "new_final_egs_code": incoming.get("item_code"),
                        "diffs": diffs,
                        "warnings": incoming.get("warnings") or [],
                    }
                )
            elif status == "AMBIGUOUS":
                ambiguous_count += 1
                preview_rows.append(
                    {
                        "row_number": incoming["row_number"],
                        "match_status": "AMBIGUOUS",
                        "egs_mapping_id": None,
                        "supplier_item_code": None,
                        "incoming_item_code": incoming.get("item_code"),
                        "current_final_egs_code": None,
                        "new_final_egs_code": incoming.get("item_code"),
                        "diffs": {},
                        "warnings": incoming.get("warnings") or [],
                    }
                )
            else:
                unmatched_count += 1
                preview_rows.append(
                    {
                        "row_number": incoming["row_number"],
                        "match_status": "UNMATCHED",
                        "egs_mapping_id": None,
                        "supplier_item_code": None,
                        "incoming_item_code": incoming.get("item_code"),
                        "current_final_egs_code": None,
                        "new_final_egs_code": incoming.get("item_code"),
                        "diffs": {},
                        "warnings": incoming.get("warnings") or [],
                    }
                )

        preview = {
            "read_only": True,
            "total_rows": len(preview_rows),
            "matched_rows": matched_count,
            "unmatched_rows": unmatched_count,
            "ambiguous_rows": ambiguous_count,
            "rows": preview_rows,
        }
        return preview, matched_pairs

    def preview_import(
        self,
        *,
        file_bytes: bytes,
        filename: Optional[str] = None,
        import_company_id: Optional[int] = None,
        supplier_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Strictly read-only preview of broker-returned XLSX file (zero DB writes)."""
        preview, _pairs = self._build_import_preview_internal(
            file_bytes=file_bytes,
            filename=filename,
            import_company_id=import_company_id,
            supplier_id=supplier_id,
        )
        return preview

    def apply_import(
        self,
        *,
        file_bytes: bytes,
        filename: Optional[str] = None,
        import_company_id: Optional[int] = None,
        supplier_id: Optional[int] = None,
        tracking_status: Optional[str] = None,
        actor: str,
    ) -> Dict[str, Any]:
        """Atomically apply matched broker-returned XLSX rows inside `begin_write_tx`."""
        begin_write_tx(self.db)
        audit_entries: List[Tuple[int, Dict[str, Any], Dict[str, Any]]] = []
        updated_ids: List[int] = []
        try:
            preview, matched_pairs = self._build_import_preview_internal(
                file_bytes=file_bytes,
                filename=filename,
                import_company_id=import_company_id,
                supplier_id=supplier_id,
            )

            company_cache: Dict[int, Any] = {}
            supplier_cache: Dict[int, Any] = {}
            seen_versions: Dict[int, int] = {}

            for match, incoming in matched_pairs:
                old_data = _mapping_snapshot(match)
                raw_updates: Dict[str, Any] = {}

                if incoming.get("item_code") is not None:
                    raw_updates["final_egs_code"] = incoming["item_code"]
                for field in HEADER_TO_FIELD.values():
                    if incoming.get(field) is not None:
                        raw_updates[field] = incoming[field]
                if tracking_status is not None:
                    raw_updates["tracking_status"] = tracking_status

                try:
                    updates = EgsCodeMappingUpdate.model_validate(raw_updates).model_dump(
                        exclude_unset=True
                    )
                except ValidationError as exc:
                    raise HTTPException(
                        status_code=422,
                        detail={
                            "code": "EGS_UPLOAD_INVALID_XLSX",
                            "message": sm.render_en("EGS_UPLOAD_INVALID_XLSX", {}, "note"),
                            "errors": [
                                {"loc": list(err.get("loc", ())), "msg": err.get("msg", "")}
                                for err in exc.errors()
                            ],
                        },
                    ) from exc

                if match.import_company_id not in company_cache:
                    company_cache[match.import_company_id] = self.repo.get_import_company(
                        match.import_company_id
                    )
                if match.supplier_id not in supplier_cache:
                    supplier_cache[match.supplier_id] = self.repo.get_supplier(match.supplier_id)

                siblings = [
                    s
                    for s in self.repo.list_active_by_normalized_code(
                        match.import_company_id, match.supplier_id, match.normalized_item_code
                    )
                    if s.egs_mapping_id != match.egs_mapping_id
                ]
                generated_code, _missing, warnings = self._compute_assembly_and_warnings(
                    company=company_cache[match.import_company_id],
                    supplier=supplier_cache[match.supplier_id],
                    supplier_item_code=match.supplier_item_code,
                    normalized_item_code=match.normalized_item_code,
                    code_name_2_ar=updates.get("code_name_2_ar", match.code_name_2_ar),
                    description_ar=updates.get("description_ar", match.description_ar),
                    extra_raw_codes=[s.supplier_item_code for s in siblings],
                )
                updates["generated_egs_code"] = generated_code
                updates["validation_warnings_json"] = warnings

                current_ver = seen_versions.get(match.egs_mapping_id, int(match.version))
                new_ver = self._cas_bump(
                    match.egs_mapping_id,
                    expected_version=current_ver,
                    actor=actor,
                    extra_values=updates,
                )
                seen_versions[match.egs_mapping_id] = new_ver
                updated_ids.append(int(match.egs_mapping_id))
                audit_entries.append((int(match.egs_mapping_id), old_data, {**old_data, **updates}))

            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            if _is_unique_violation(exc):
                raise egs_error(409, "EGS_MAPPING_DUPLICATE") from exc
            raise
        except Exception:
            self.db.rollback()
            raise

        for mapping_id, old_snap, new_snap in audit_entries:
            refreshed = self.repo.get_mapping(mapping_id)
            self.audit.log_activity(
                entity_type="EgsCodeMapping",
                entity_id=mapping_id,
                entity_code=f"EGS-{mapping_id}",
                action="IMPORT_APPLY",
                performed_by=actor,
                old_data=old_snap,
                new_data=_mapping_snapshot(refreshed) if refreshed is not None else new_snap,
            )

        return {
            "applied_count": len(updated_ids),
            "unmatched_count": preview["unmatched_rows"],
            "ambiguous_count": preview["ambiguous_rows"],
            "tracking_status_applied": tracking_status,
            "updated_mapping_ids": updated_ids,
            "preview": preview,
        }
