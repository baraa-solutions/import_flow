"""Service layer for DEC-EXT-06/07 Stage 1 supplier documents & catalog hygiene."""

from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from modules.audit_logs.service import AuditLogService
from modules.common.concurrency import begin_write_tx, cas_update

from .model import (
    ImportSupplierDocument,
    ImportSupplierDocumentVersion,
    ItemUomConversion,
    SupplierCodeAlias,
    SupplierMaterialCode,
)
from .repository import SupplierDocumentsRepository
from .schemas import (
    CatalogDuplicateGroup,
    CatalogDuplicatesReportResponse,
    ItemUomConversionCreate,
    ItemUomConversionUpdate,
    SupplierCodeAliasCreate,
    SupplierCodeAliasUpdate,
    SupplierDocumentCreate,
    SupplierDocumentUpdate,
    SupplierDocumentVersionCreate,
    SupplierMaterialCodeCreate,
    SupplierMaterialCodeUpdate,
)
from .validators import (
    normalize_code,
    normalize_sha256,
    normalize_uom_code,
    sd_error,
    validate_positive_factor,
)


def _iso(val: Any) -> Any:
    if isinstance(val, (datetime, date)):
        return val.isoformat()
    if isinstance(val, Decimal):
        return str(val)
    return val


def _doc_snapshot(row: ImportSupplierDocument) -> Dict[str, Any]:
    return {
        "document_id": row.document_id,
        "document_uid": row.document_uid,
        "supplier_id": row.supplier_id,
        "import_file_id": row.import_file_id,
        "doc_category": row.doc_category,
        "external_doc_number": row.external_doc_number,
        "current_version_id": row.current_version_id,
        "lifecycle_status": row.lifecycle_status,
        "version": row.version,
        "is_active": row.is_active,
    }


def _ver_snapshot(row: ImportSupplierDocumentVersion) -> Dict[str, Any]:
    return {
        "version_id": row.version_id,
        "document_id": row.document_id,
        "version_no": row.version_no,
        "file_storage_path": row.file_storage_path,
        "file_sha256": row.file_sha256,
        "source_channel": row.source_channel,
        "mime_type": row.mime_type,
        "page_count": row.page_count,
        "parser_name": row.parser_name,
        "parser_version": row.parser_version,
        "requires_review": row.requires_review,
        "supersedes_version_id": row.supersedes_version_id,
        "review_status": row.review_status,
    }


def _alias_snapshot(row: SupplierCodeAlias) -> Dict[str, Any]:
    return {
        "alias_id": row.alias_id,
        "catalog_id": row.catalog_id,
        "supplier_id": row.supplier_id,
        "alias_code": row.alias_code,
        "normalized_alias_code": row.normalized_alias_code,
        "code_role": row.code_role,
        "version": row.version,
        "is_active": row.is_active,
    }


def _material_snapshot(row: SupplierMaterialCode) -> Dict[str, Any]:
    return {
        "material_code_id": row.material_code_id,
        "supplier_id": row.supplier_id,
        "material_code": row.material_code,
        "normalized_material_code": row.normalized_material_code,
        "material_name_en": row.material_name_en,
        "material_name_ar": row.material_name_ar,
        "color_code": row.color_code,
        "finish_notes": row.finish_notes,
        "version": row.version,
        "is_active": row.is_active,
    }


def _uom_snapshot(row: ItemUomConversion) -> Dict[str, Any]:
    return {
        "conversion_id": row.conversion_id,
        "master_item_id": row.master_item_id,
        "supplier_id": row.supplier_id,
        "from_uom_code": row.from_uom_code,
        "to_uom_code": row.to_uom_code,
        "factor": _iso(row.factor),
        "source_note": row.source_note,
        "is_verified": row.is_verified,
        "effective_from": _iso(row.effective_from),
        "version": row.version,
        "is_active": row.is_active,
    }


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _is_unique_violation(exc: IntegrityError) -> bool:
    return "unique" in str(getattr(exc, "orig", exc)).lower()


class SupplierDocumentsService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = SupplierDocumentsRepository(db)
        self.audit = AuditLogService(db)

    def _validate_supplier_ref(self, supplier_id: Optional[int]) -> None:
        if supplier_id is not None and not self.repo.supplier_exists(supplier_id):
            raise sd_error(404, "SUPPLIER_DOC_INVALID_REF")

    def _validate_import_file_ref(self, import_file_id: Optional[int]) -> None:
        if import_file_id is not None and not self.repo.import_file_exists(import_file_id):
            raise sd_error(404, "SUPPLIER_DOC_INVALID_REF")

    def _validate_master_item_ref(self, item_id: Optional[int]) -> None:
        if item_id is not None and not self.repo.master_item_exists(item_id):
            raise sd_error(404, "SUPPLIER_DOC_INVALID_REF")

    # ── Import Supplier Documents ────────────────────────────────────────────

    def list_documents(
        self,
        *,
        supplier_id: Optional[int] = None,
        import_file_id: Optional[int] = None,
        doc_category: Optional[str] = None,
        lifecycle_status: Optional[str] = None,
        include_inactive: bool = False,
    ) -> Dict[str, Any]:
        items = self.repo.list_documents(
            supplier_id=supplier_id,
            import_file_id=import_file_id,
            doc_category=doc_category,
            lifecycle_status=lifecycle_status,
            include_inactive=include_inactive,
        )
        return {"items": items, "total": len(items)}

    def get_document(self, document_id: int) -> ImportSupplierDocument:
        doc = self.repo.get_document(document_id)
        if doc is None:
            raise sd_error(404, "SUPPLIER_DOC_NOT_FOUND")
        return doc

    def create_document(
        self,
        payload: SupplierDocumentCreate,
        *,
        actor: str,
    ) -> ImportSupplierDocument:
        self._validate_supplier_ref(payload.supplier_id)
        self._validate_import_file_ref(payload.import_file_id)

        uid = payload.document_uid or str(uuid.uuid4())
        if self.repo.get_document_by_uid(uid) is not None:
            raise sd_error(409, "SUPPLIER_DOC_UID_EXISTS")

        doc = ImportSupplierDocument(
            document_uid=uid,
            supplier_id=payload.supplier_id,
            import_file_id=payload.import_file_id,
            doc_category=payload.doc_category,
            external_doc_number=normalize_code(payload.external_doc_number),
            lifecycle_status=payload.lifecycle_status,
            version=1,
            is_active=True,
            created_by=actor,
            updated_by=actor,
        )
        try:
            doc = self.repo.add_document(doc)
        except IntegrityError as exc:
            self.db.rollback()
            if _is_unique_violation(exc):
                raise sd_error(409, "SUPPLIER_DOC_UID_EXISTS") from exc
            raise

        self.audit.log_activity(
            entity_type="ImportSupplierDocument",
            entity_id=int(doc.document_id),
            entity_code=doc.document_uid,
            action="CREATE",
            performed_by=actor,
            old_data=None,
            new_data=_doc_snapshot(doc),
        )
        return doc

    def update_document(
        self,
        document_id: int,
        payload: SupplierDocumentUpdate,
        *,
        actor: str,
    ) -> ImportSupplierDocument:
        doc = self.get_document(document_id)
        data = payload.model_dump(exclude_unset=True)
        expected_version = data.pop("expected_version", None)

        if "supplier_id" in data:
            self._validate_supplier_ref(data["supplier_id"])
        if "import_file_id" in data:
            self._validate_import_file_ref(data["import_file_id"])
        if "external_doc_number" in data:
            data["external_doc_number"] = normalize_code(data["external_doc_number"])

        old_data = _doc_snapshot(doc)
        update_values = {**data, "updated_at": _now(), "updated_by": actor}
        cas_update(
            self.db,
            ImportSupplierDocument,
            document_id,
            update_values,
            expected_version=expected_version,
            entity_name="ImportSupplierDocument",
            pk_column=ImportSupplierDocument.document_id,
            current_user_name=actor,
            not_found_detail={"code": "SUPPLIER_DOC_NOT_FOUND", "message": "Supplier document not found."},
        )
        self.db.commit()
        updated = self.get_document(document_id)

        self.audit.log_activity(
            entity_type="ImportSupplierDocument",
            entity_id=int(updated.document_id),
            entity_code=updated.document_uid,
            action="UPDATE",
            performed_by=actor,
            old_data=old_data,
            new_data=_doc_snapshot(updated),
        )
        return updated

    def soft_delete_document(
        self,
        document_id: int,
        *,
        actor: str,
        expected_version: Optional[int] = None,
    ) -> ImportSupplierDocument:
        doc = self.get_document(document_id)
        old_data = _doc_snapshot(doc)
        cas_update(
            self.db,
            ImportSupplierDocument,
            document_id,
            {"is_active": False, "updated_at": _now(), "updated_by": actor},
            expected_version=expected_version,
            entity_name="ImportSupplierDocument",
            pk_column=ImportSupplierDocument.document_id,
            current_user_name=actor,
            not_found_detail={"code": "SUPPLIER_DOC_NOT_FOUND", "message": "Supplier document not found."},
        )
        self.db.commit()
        updated = self.get_document(document_id)

        self.audit.log_activity(
            entity_type="ImportSupplierDocument",
            entity_id=int(updated.document_id),
            entity_code=updated.document_uid,
            action="DELETE",
            performed_by=actor,
            old_data=old_data,
            new_data=_doc_snapshot(updated),
        )
        return updated

    # ── Document Versions (append-only) ──────────────────────────────────────

    def list_versions(self, document_id: int) -> Dict[str, Any]:
        self.get_document(document_id)
        items = self.repo.list_versions(document_id)
        return {"items": items, "total": len(items)}

    def append_version(
        self,
        document_id: int,
        payload: SupplierDocumentVersionCreate,
        *,
        actor: str,
    ) -> ImportSupplierDocumentVersion:
        sha256 = normalize_sha256(payload.file_sha256)
        begin_write_tx(self.db)

        doc = self.repo.get_document(document_id)
        if doc is None or not doc.is_active:
            self.db.rollback()
            raise sd_error(404, "SUPPLIER_DOC_NOT_FOUND")

        if payload.supersedes_version_id is not None:
            prior = self.repo.get_version(payload.supersedes_version_id)
            if prior is None or prior.document_id != document_id:
                self.db.rollback()
                raise sd_error(422, "SUPPLIER_DOC_SUPERSEDES_INVALID")

        doc_uid = doc.document_uid
        expected_doc_version = int(doc.version)
        next_no = self.repo.next_version_no(document_id)
        ver = ImportSupplierDocumentVersion(
            document_id=document_id,
            version_no=next_no,
            file_storage_path=payload.file_storage_path,
            file_sha256=sha256,
            source_channel=payload.source_channel,
            mime_type=payload.mime_type,
            page_count=payload.page_count,
            parser_name=payload.parser_name,
            parser_version=payload.parser_version,
            extraction_warnings_json=payload.extraction_warnings_json,
            requires_review=payload.requires_review,
            extraction_provenance_json=payload.extraction_provenance_json,
            supersedes_version_id=payload.supersedes_version_id,
            review_status=payload.review_status,
            created_by=actor,
        )
        try:
            ver = self.repo.add_version(
                doc,
                ver,
                set_as_current=payload.set_as_current,
                commit=False,
            )
            if payload.set_as_current:
                cas_update(
                    self.db,
                    ImportSupplierDocument,
                    document_id,
                    {
                        "current_version_id": ver.version_id,
                        "updated_at": _now(),
                        "updated_by": actor,
                    },
                    expected_version=expected_doc_version,
                    extra_where=[ImportSupplierDocument.is_active.is_(True)],
                    entity_name="ImportSupplierDocument",
                    pk_column=ImportSupplierDocument.document_id,
                    current_user_name=actor,
                    not_found_detail={"code": "SUPPLIER_DOC_NOT_FOUND", "message": "Supplier document not found."},
                )
            self.db.commit()
            self.db.refresh(ver)
        except IntegrityError as exc:
            self.db.rollback()
            if _is_unique_violation(exc):
                raise sd_error(409, "CONCURRENCY_CONFLICT") from exc
            raise

        self.audit.log_activity(
            entity_type="ImportSupplierDocumentVersion",
            entity_id=int(ver.version_id),
            entity_code=f"{doc_uid}#v{ver.version_no}",
            action="CREATE",
            performed_by=actor,
            old_data=None,
            new_data=_ver_snapshot(ver),
        )
        return ver

    # ── Supplier Code Aliases ────────────────────────────────────────────────

    def list_code_aliases(
        self,
        *,
        supplier_id: Optional[int] = None,
        catalog_id: Optional[int] = None,
        code_role: Optional[str] = None,
        include_inactive: bool = False,
    ) -> Dict[str, Any]:
        items = self.repo.list_code_aliases(
            supplier_id=supplier_id,
            catalog_id=catalog_id,
            code_role=code_role,
            include_inactive=include_inactive,
        )
        return {"items": items, "total": len(items)}

    def get_code_alias(self, alias_id: int) -> SupplierCodeAlias:
        row = self.repo.get_code_alias(alias_id)
        if row is None:
            raise sd_error(404, "SUPPLIER_CODE_ALIAS_NOT_FOUND")
        return row

    def create_code_alias(
        self,
        payload: SupplierCodeAliasCreate,
        *,
        actor: str,
    ) -> SupplierCodeAlias:
        self._validate_supplier_ref(payload.supplier_id)
        catalog_entry = self.repo.get_catalog_entry(payload.catalog_id)
        if catalog_entry is None:
            raise sd_error(404, "SUPPLIER_DOC_INVALID_REF")
        if catalog_entry.supplier_id != payload.supplier_id:
            raise sd_error(422, "SUPPLIER_DOC_INVALID_REF")

        normalized = normalize_code(payload.alias_code)
        assert normalized is not None
        if self.repo.find_active_code_alias(payload.supplier_id, normalized) is not None:
            raise sd_error(409, "SUPPLIER_CODE_ALIAS_EXISTS")

        row = SupplierCodeAlias(
            catalog_id=payload.catalog_id,
            supplier_id=payload.supplier_id,
            alias_code=payload.alias_code,
            normalized_alias_code=normalized,
            code_role=payload.code_role,
            version=1,
            is_active=True,
            created_by=actor,
            updated_by=actor,
        )
        try:
            row = self.repo.add_code_alias(row)
        except IntegrityError as exc:
            self.db.rollback()
            if _is_unique_violation(exc):
                raise sd_error(409, "SUPPLIER_CODE_ALIAS_EXISTS") from exc
            raise

        self.audit.log_activity(
            entity_type="SupplierCodeAlias",
            entity_id=int(row.alias_id),
            entity_code=row.normalized_alias_code,
            action="CREATE",
            performed_by=actor,
            old_data=None,
            new_data=_alias_snapshot(row),
        )
        return row

    def update_code_alias(
        self,
        alias_id: int,
        payload: SupplierCodeAliasUpdate,
        *,
        actor: str,
    ) -> SupplierCodeAlias:
        row = self.get_code_alias(alias_id)
        data = payload.model_dump(exclude_unset=True)
        expected_version = data.pop("expected_version", None)

        if "catalog_id" in data and data["catalog_id"] is not None:
            catalog_entry = self.repo.get_catalog_entry(data["catalog_id"])
            if catalog_entry is None:
                raise sd_error(404, "SUPPLIER_DOC_INVALID_REF")
            if catalog_entry.supplier_id != row.supplier_id:
                raise sd_error(422, "SUPPLIER_DOC_INVALID_REF")

        if "alias_code" in data and data["alias_code"] is not None:
            normalized = normalize_code(data["alias_code"])
            assert normalized is not None
            if (
                self.repo.find_active_code_alias(
                    row.supplier_id, normalized, exclude_alias_id=alias_id
                )
                is not None
            ):
                raise sd_error(409, "SUPPLIER_CODE_ALIAS_EXISTS")
            data["normalized_alias_code"] = normalized

        old_data = _alias_snapshot(row)
        try:
            cas_update(
                self.db,
                SupplierCodeAlias,
                alias_id,
                {**data, "updated_at": _now(), "updated_by": actor},
                expected_version=expected_version,
                entity_name="SupplierCodeAlias",
                pk_column=SupplierCodeAlias.alias_id,
                current_user_name=actor,
                not_found_detail={"code": "SUPPLIER_CODE_ALIAS_NOT_FOUND", "message": "Supplier code alias not found."},
            )
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            if _is_unique_violation(exc):
                raise sd_error(409, "SUPPLIER_CODE_ALIAS_EXISTS") from exc
            raise

        updated = self.get_code_alias(alias_id)
        self.audit.log_activity(
            entity_type="SupplierCodeAlias",
            entity_id=int(updated.alias_id),
            entity_code=updated.normalized_alias_code,
            action="UPDATE",
            performed_by=actor,
            old_data=old_data,
            new_data=_alias_snapshot(updated),
        )
        return updated

    def soft_delete_code_alias(
        self,
        alias_id: int,
        *,
        actor: str,
        expected_version: Optional[int] = None,
    ) -> SupplierCodeAlias:
        row = self.get_code_alias(alias_id)
        old_data = _alias_snapshot(row)
        cas_update(
            self.db,
            SupplierCodeAlias,
            alias_id,
            {"is_active": False, "updated_at": _now(), "updated_by": actor},
            expected_version=expected_version,
            entity_name="SupplierCodeAlias",
            pk_column=SupplierCodeAlias.alias_id,
            current_user_name=actor,
            not_found_detail={"code": "SUPPLIER_CODE_ALIAS_NOT_FOUND", "message": "Supplier code alias not found."},
        )
        self.db.commit()
        updated = self.get_code_alias(alias_id)
        self.audit.log_activity(
            entity_type="SupplierCodeAlias",
            entity_id=int(updated.alias_id),
            entity_code=updated.normalized_alias_code,
            action="DELETE",
            performed_by=actor,
            old_data=old_data,
            new_data=_alias_snapshot(updated),
        )
        return updated

    # ── Supplier Material Codes ──────────────────────────────────────────────

    def list_material_codes(
        self,
        *,
        supplier_id: Optional[int] = None,
        include_inactive: bool = False,
    ) -> Dict[str, Any]:
        items = self.repo.list_material_codes(
            supplier_id=supplier_id,
            include_inactive=include_inactive,
        )
        return {"items": items, "total": len(items)}

    def get_material_code(self, material_code_id: int) -> SupplierMaterialCode:
        row = self.repo.get_material_code(material_code_id)
        if row is None:
            raise sd_error(404, "SUPPLIER_MATERIAL_CODE_NOT_FOUND")
        return row

    def create_material_code(
        self,
        payload: SupplierMaterialCodeCreate,
        *,
        actor: str,
    ) -> SupplierMaterialCode:
        self._validate_supplier_ref(payload.supplier_id)
        normalized = normalize_code(payload.material_code)
        assert normalized is not None
        if self.repo.find_active_material_code(payload.supplier_id, normalized) is not None:
            raise sd_error(409, "SUPPLIER_MATERIAL_CODE_EXISTS")

        row = SupplierMaterialCode(
            supplier_id=payload.supplier_id,
            material_code=payload.material_code,
            normalized_material_code=normalized,
            material_name_en=payload.material_name_en,
            material_name_ar=payload.material_name_ar,
            color_code=payload.color_code,
            finish_notes=payload.finish_notes,
            version=1,
            is_active=True,
            created_by=actor,
            updated_by=actor,
        )
        try:
            row = self.repo.add_material_code(row)
        except IntegrityError as exc:
            self.db.rollback()
            if _is_unique_violation(exc):
                raise sd_error(409, "SUPPLIER_MATERIAL_CODE_EXISTS") from exc
            raise

        self.audit.log_activity(
            entity_type="SupplierMaterialCode",
            entity_id=int(row.material_code_id),
            entity_code=row.normalized_material_code,
            action="CREATE",
            performed_by=actor,
            old_data=None,
            new_data=_material_snapshot(row),
        )
        return row

    def update_material_code(
        self,
        material_code_id: int,
        payload: SupplierMaterialCodeUpdate,
        *,
        actor: str,
    ) -> SupplierMaterialCode:
        row = self.get_material_code(material_code_id)
        data = payload.model_dump(exclude_unset=True)
        expected_version = data.pop("expected_version", None)

        if "material_code" in data and data["material_code"] is not None:
            normalized = normalize_code(data["material_code"])
            assert normalized is not None
            if (
                self.repo.find_active_material_code(
                    row.supplier_id,
                    normalized,
                    exclude_material_code_id=material_code_id,
                )
                is not None
            ):
                raise sd_error(409, "SUPPLIER_MATERIAL_CODE_EXISTS")
            data["normalized_material_code"] = normalized

        old_data = _material_snapshot(row)
        try:
            cas_update(
                self.db,
                SupplierMaterialCode,
                material_code_id,
                {**data, "updated_at": _now(), "updated_by": actor},
                expected_version=expected_version,
                entity_name="SupplierMaterialCode",
                pk_column=SupplierMaterialCode.material_code_id,
                current_user_name=actor,
                not_found_detail={"code": "SUPPLIER_MATERIAL_CODE_NOT_FOUND", "message": "Supplier material code not found."},
            )
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            if _is_unique_violation(exc):
                raise sd_error(409, "SUPPLIER_MATERIAL_CODE_EXISTS") from exc
            raise

        updated = self.get_material_code(material_code_id)
        self.audit.log_activity(
            entity_type="SupplierMaterialCode",
            entity_id=int(updated.material_code_id),
            entity_code=updated.normalized_material_code,
            action="UPDATE",
            performed_by=actor,
            old_data=old_data,
            new_data=_material_snapshot(updated),
        )
        return updated

    def soft_delete_material_code(
        self,
        material_code_id: int,
        *,
        actor: str,
        expected_version: Optional[int] = None,
    ) -> SupplierMaterialCode:
        row = self.get_material_code(material_code_id)
        old_data = _material_snapshot(row)
        cas_update(
            self.db,
            SupplierMaterialCode,
            material_code_id,
            {"is_active": False, "updated_at": _now(), "updated_by": actor},
            expected_version=expected_version,
            entity_name="SupplierMaterialCode",
            pk_column=SupplierMaterialCode.material_code_id,
            current_user_name=actor,
            not_found_detail={"code": "SUPPLIER_MATERIAL_CODE_NOT_FOUND", "message": "Supplier material code not found."},
        )
        self.db.commit()
        updated = self.get_material_code(material_code_id)
        self.audit.log_activity(
            entity_type="SupplierMaterialCode",
            entity_id=int(updated.material_code_id),
            entity_code=updated.normalized_material_code,
            action="DELETE",
            performed_by=actor,
            old_data=old_data,
            new_data=_material_snapshot(updated),
        )
        return updated

    # ── Item UOM Conversions ─────────────────────────────────────────────────

    def list_uom_conversions(
        self,
        *,
        master_item_id: Optional[int] = None,
        supplier_id: Optional[int] = None,
        is_verified: Optional[bool] = None,
        include_inactive: bool = False,
    ) -> Dict[str, Any]:
        items = self.repo.list_uom_conversions(
            master_item_id=master_item_id,
            supplier_id=supplier_id,
            is_verified=is_verified,
            include_inactive=include_inactive,
        )
        return {"items": items, "total": len(items)}

    def get_uom_conversion(self, conversion_id: int) -> ItemUomConversion:
        row = self.repo.get_uom_conversion(conversion_id)
        if row is None:
            raise sd_error(404, "ITEM_UOM_CONVERSION_NOT_FOUND")
        return row

    def create_uom_conversion(
        self,
        payload: ItemUomConversionCreate,
        *,
        actor: str,
    ) -> ItemUomConversion:
        self._validate_master_item_ref(payload.master_item_id)
        self._validate_supplier_ref(payload.supplier_id)
        validate_positive_factor(payload.factor)

        row = ItemUomConversion(
            master_item_id=payload.master_item_id,
            supplier_id=payload.supplier_id,
            from_uom_code=normalize_uom_code(payload.from_uom_code),
            to_uom_code=normalize_uom_code(payload.to_uom_code),
            factor=payload.factor,
            source_note=payload.source_note,
            is_verified=payload.is_verified,
            effective_from=payload.effective_from,
            version=1,
            is_active=True,
            created_by=actor,
            updated_by=actor,
        )
        row = self.repo.add_uom_conversion(row)
        self.audit.log_activity(
            entity_type="ItemUomConversion",
            entity_id=int(row.conversion_id),
            entity_code=f"{row.from_uom_code}->{row.to_uom_code}",
            action="CREATE",
            performed_by=actor,
            old_data=None,
            new_data=_uom_snapshot(row),
        )
        return row

    def update_uom_conversion(
        self,
        conversion_id: int,
        payload: ItemUomConversionUpdate,
        *,
        actor: str,
    ) -> ItemUomConversion:
        row = self.get_uom_conversion(conversion_id)
        data = payload.model_dump(exclude_unset=True)
        expected_version = data.pop("expected_version", None)

        if "master_item_id" in data:
            self._validate_master_item_ref(data["master_item_id"])
        if "supplier_id" in data:
            self._validate_supplier_ref(data["supplier_id"])
        if "from_uom_code" in data and data["from_uom_code"] is not None:
            data["from_uom_code"] = normalize_uom_code(data["from_uom_code"])
        if "to_uom_code" in data and data["to_uom_code"] is not None:
            data["to_uom_code"] = normalize_uom_code(data["to_uom_code"])
        if "factor" in data and data["factor"] is not None:
            validate_positive_factor(data["factor"])

        old_data = _uom_snapshot(row)
        cas_update(
            self.db,
            ItemUomConversion,
            conversion_id,
            {**data, "updated_at": _now(), "updated_by": actor},
            expected_version=expected_version,
            entity_name="ItemUomConversion",
            pk_column=ItemUomConversion.conversion_id,
            current_user_name=actor,
            not_found_detail={"code": "ITEM_UOM_CONVERSION_NOT_FOUND", "message": "Item UOM conversion not found."},
        )
        self.db.commit()
        updated = self.get_uom_conversion(conversion_id)
        self.audit.log_activity(
            entity_type="ItemUomConversion",
            entity_id=int(updated.conversion_id),
            entity_code=f"{updated.from_uom_code}->{updated.to_uom_code}",
            action="UPDATE",
            performed_by=actor,
            old_data=old_data,
            new_data=_uom_snapshot(updated),
        )
        return updated

    def soft_delete_uom_conversion(
        self,
        conversion_id: int,
        *,
        actor: str,
        expected_version: Optional[int] = None,
    ) -> ItemUomConversion:
        row = self.get_uom_conversion(conversion_id)
        old_data = _uom_snapshot(row)
        cas_update(
            self.db,
            ItemUomConversion,
            conversion_id,
            {"is_active": False, "updated_at": _now(), "updated_by": actor},
            expected_version=expected_version,
            entity_name="ItemUomConversion",
            pk_column=ItemUomConversion.conversion_id,
            current_user_name=actor,
            not_found_detail={"code": "ITEM_UOM_CONVERSION_NOT_FOUND", "message": "Item UOM conversion not found."},
        )
        self.db.commit()
        updated = self.get_uom_conversion(conversion_id)
        self.audit.log_activity(
            entity_type="ItemUomConversion",
            entity_id=int(updated.conversion_id),
            entity_code=f"{updated.from_uom_code}->{updated.to_uom_code}",
            action="DELETE",
            performed_by=actor,
            old_data=old_data,
            new_data=_uom_snapshot(updated),
        )
        return updated

    # ── Catalog Hygiene Duplicate Pre-Check (read-only) ──────────────────────

    def report_catalog_duplicates(
        self,
        *,
        supplier_id: Optional[int] = None,
        include_inactive: bool = False,
    ) -> CatalogDuplicatesReportResponse:
        rows = self.repo.list_catalog_rows_for_duplicate_check(
            supplier_id=supplier_id,
            include_inactive=include_inactive,
        )
        buckets: Dict[Tuple[int, str], List[Any]] = defaultdict(list)
        for row in rows:
            norm = normalize_code(row.normalized_supplier_item_code or row.supplier_item_code)
            if not norm:
                continue
            buckets[(int(row.supplier_id), norm)].append(row)

        groups: List[CatalogDuplicateGroup] = []
        total_dup_rows = 0
        for (sup_id, norm_code), matched in sorted(buckets.items()):
            if len(matched) > 1:
                total_dup_rows += len(matched)
                groups.append(
                    CatalogDuplicateGroup(
                        supplier_id=sup_id,
                        normalized_supplier_item_code=norm_code,
                        duplicate_count=len(matched),
                        catalog_ids=[int(r.catalog_id) for r in matched],
                        item_ids=[int(r.item_id) for r in matched],
                        raw_codes=[r.supplier_item_code for r in matched],
                    )
                )

        return CatalogDuplicatesReportResponse(
            read_only=True,
            total_scanned_rows=len(rows),
            total_duplicate_groups=len(groups),
            total_duplicate_rows=total_dup_rows,
            groups=groups,
        )
