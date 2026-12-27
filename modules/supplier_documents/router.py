"""FastAPI router for DEC-EXT-06/07 Stage 1: supplier documents, versions, aliases, material codes, UOM conversions, and duplicate pre-check."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from database.database import get_db
from modules.auth.permissions import require_permission
from modules.users.model import User

from .schemas import (
    CatalogDuplicatesReportResponse,
    ItemUomConversionCreate,
    ItemUomConversionListResponse,
    ItemUomConversionResponse,
    ItemUomConversionUpdate,
    SupplierCodeAliasCreate,
    SupplierCodeAliasListResponse,
    SupplierCodeAliasResponse,
    SupplierCodeAliasUpdate,
    SupplierDocumentCreate,
    SupplierDocumentListResponse,
    SupplierDocumentResponse,
    SupplierDocumentUpdate,
    SupplierDocumentVersionCreate,
    SupplierDocumentVersionListResponse,
    SupplierDocumentVersionResponse,
    SupplierMaterialCodeCreate,
    SupplierMaterialCodeListResponse,
    SupplierMaterialCodeResponse,
    SupplierMaterialCodeUpdate,
)
from .service import SupplierDocumentsService

router = APIRouter(
    prefix="/api/v1/supplier-documents",
    tags=["Supplier Documents & Catalog Hygiene"],
)


# ── Static sub-paths MUST be registered before /{document_id} ────────────────


@router.get(
    "/catalog-hygiene/duplicates",
    response_model=CatalogDuplicatesReportResponse,
)
def get_catalog_hygiene_duplicates(
    supplier_id: Optional[int] = Query(None, gt=0),
    include_inactive: bool = Query(False),
    current_user: User = Depends(require_permission("master_data.view")),
    db: Session = Depends(get_db),
):
    return SupplierDocumentsService(db).report_catalog_duplicates(
        supplier_id=supplier_id,
        include_inactive=include_inactive,
    )


# ── Supplier Code Aliases ────────────────────────────────────────────────────


@router.get("/code-aliases", response_model=SupplierCodeAliasListResponse)
def list_supplier_code_aliases(
    supplier_id: Optional[int] = Query(None, gt=0),
    catalog_id: Optional[int] = Query(None, gt=0),
    code_role: Optional[str] = Query(None),
    include_inactive: bool = Query(False),
    current_user: User = Depends(require_permission("master_data.view")),
    db: Session = Depends(get_db),
):
    return SupplierDocumentsService(db).list_code_aliases(
        supplier_id=supplier_id,
        catalog_id=catalog_id,
        code_role=code_role,
        include_inactive=include_inactive,
    )


@router.post("/code-aliases", response_model=SupplierCodeAliasResponse, status_code=201)
def create_supplier_code_alias(
    payload: SupplierCodeAliasCreate,
    current_user: User = Depends(require_permission("master_data.edit")),
    db: Session = Depends(get_db),
):
    return SupplierDocumentsService(db).create_code_alias(
        payload,
        actor=current_user.username,
    )


@router.get("/code-aliases/{alias_id}", response_model=SupplierCodeAliasResponse)
def get_supplier_code_alias(
    alias_id: int,
    current_user: User = Depends(require_permission("master_data.view")),
    db: Session = Depends(get_db),
):
    return SupplierDocumentsService(db).get_code_alias(alias_id)


@router.put("/code-aliases/{alias_id}", response_model=SupplierCodeAliasResponse)
def update_supplier_code_alias(
    alias_id: int,
    payload: SupplierCodeAliasUpdate,
    current_user: User = Depends(require_permission("master_data.edit")),
    db: Session = Depends(get_db),
):
    return SupplierDocumentsService(db).update_code_alias(
        alias_id,
        payload,
        actor=current_user.username,
    )


@router.delete("/code-aliases/{alias_id}", response_model=SupplierCodeAliasResponse)
def delete_supplier_code_alias(
    alias_id: int,
    expected_version: Optional[int] = Query(None, ge=1),
    current_user: User = Depends(require_permission("master_data.edit")),
    db: Session = Depends(get_db),
):
    return SupplierDocumentsService(db).soft_delete_code_alias(
        alias_id,
        actor=current_user.username,
        expected_version=expected_version,
    )


# ── Supplier Material Codes ──────────────────────────────────────────────────


@router.get("/material-codes", response_model=SupplierMaterialCodeListResponse)
def list_supplier_material_codes(
    supplier_id: Optional[int] = Query(None, gt=0),
    include_inactive: bool = Query(False),
    current_user: User = Depends(require_permission("master_data.view")),
    db: Session = Depends(get_db),
):
    return SupplierDocumentsService(db).list_material_codes(
        supplier_id=supplier_id,
        include_inactive=include_inactive,
    )


@router.post("/material-codes", response_model=SupplierMaterialCodeResponse, status_code=201)
def create_supplier_material_code(
    payload: SupplierMaterialCodeCreate,
    current_user: User = Depends(require_permission("master_data.edit")),
    db: Session = Depends(get_db),
):
    return SupplierDocumentsService(db).create_material_code(
        payload,
        actor=current_user.username,
    )


@router.get("/material-codes/{material_code_id}", response_model=SupplierMaterialCodeResponse)
def get_supplier_material_code(
    material_code_id: int,
    current_user: User = Depends(require_permission("master_data.view")),
    db: Session = Depends(get_db),
):
    return SupplierDocumentsService(db).get_material_code(material_code_id)


@router.put("/material-codes/{material_code_id}", response_model=SupplierMaterialCodeResponse)
def update_supplier_material_code(
    material_code_id: int,
    payload: SupplierMaterialCodeUpdate,
    current_user: User = Depends(require_permission("master_data.edit")),
    db: Session = Depends(get_db),
):
    return SupplierDocumentsService(db).update_material_code(
        material_code_id,
        payload,
        actor=current_user.username,
    )


@router.delete("/material-codes/{material_code_id}", response_model=SupplierMaterialCodeResponse)
def delete_supplier_material_code(
    material_code_id: int,
    expected_version: Optional[int] = Query(None, ge=1),
    current_user: User = Depends(require_permission("master_data.edit")),
    db: Session = Depends(get_db),
):
    return SupplierDocumentsService(db).soft_delete_material_code(
        material_code_id,
        actor=current_user.username,
        expected_version=expected_version,
    )


# ── Item UOM Conversions ─────────────────────────────────────────────────────


@router.get("/uom-conversions", response_model=ItemUomConversionListResponse)
def list_item_uom_conversions(
    master_item_id: Optional[int] = Query(None, gt=0),
    supplier_id: Optional[int] = Query(None, gt=0),
    is_verified: Optional[bool] = Query(None),
    include_inactive: bool = Query(False),
    current_user: User = Depends(require_permission("master_data.view")),
    db: Session = Depends(get_db),
):
    return SupplierDocumentsService(db).list_uom_conversions(
        master_item_id=master_item_id,
        supplier_id=supplier_id,
        is_verified=is_verified,
        include_inactive=include_inactive,
    )


@router.post("/uom-conversions", response_model=ItemUomConversionResponse, status_code=201)
def create_item_uom_conversion(
    payload: ItemUomConversionCreate,
    current_user: User = Depends(require_permission("master_data.edit")),
    db: Session = Depends(get_db),
):
    return SupplierDocumentsService(db).create_uom_conversion(
        payload,
        actor=current_user.username,
    )


@router.get("/uom-conversions/{conversion_id}", response_model=ItemUomConversionResponse)
def get_item_uom_conversion(
    conversion_id: int,
    current_user: User = Depends(require_permission("master_data.view")),
    db: Session = Depends(get_db),
):
    return SupplierDocumentsService(db).get_uom_conversion(conversion_id)


@router.put("/uom-conversions/{conversion_id}", response_model=ItemUomConversionResponse)
def update_item_uom_conversion(
    conversion_id: int,
    payload: ItemUomConversionUpdate,
    current_user: User = Depends(require_permission("master_data.edit")),
    db: Session = Depends(get_db),
):
    return SupplierDocumentsService(db).update_uom_conversion(
        conversion_id,
        payload,
        actor=current_user.username,
    )


@router.delete("/uom-conversions/{conversion_id}", response_model=ItemUomConversionResponse)
def delete_item_uom_conversion(
    conversion_id: int,
    expected_version: Optional[int] = Query(None, ge=1),
    current_user: User = Depends(require_permission("master_data.edit")),
    db: Session = Depends(get_db),
):
    return SupplierDocumentsService(db).soft_delete_uom_conversion(
        conversion_id,
        actor=current_user.username,
        expected_version=expected_version,
    )


# ── Supplier Documents & Append-Only Versions ────────────────────────────────


@router.get("", response_model=SupplierDocumentListResponse)
def list_supplier_documents(
    supplier_id: Optional[int] = Query(None, gt=0),
    import_file_id: Optional[int] = Query(None, gt=0),
    doc_category: Optional[str] = Query(None),
    lifecycle_status: Optional[str] = Query(None),
    include_inactive: bool = Query(False),
    current_user: User = Depends(require_permission("import_documentation.view")),
    db: Session = Depends(get_db),
):
    return SupplierDocumentsService(db).list_documents(
        supplier_id=supplier_id,
        import_file_id=import_file_id,
        doc_category=doc_category,
        lifecycle_status=lifecycle_status,
        include_inactive=include_inactive,
    )


@router.post("", response_model=SupplierDocumentResponse, status_code=201)
def create_supplier_document(
    payload: SupplierDocumentCreate,
    current_user: User = Depends(require_permission("import_documentation.upload")),
    db: Session = Depends(get_db),
):
    return SupplierDocumentsService(db).create_document(
        payload,
        actor=current_user.username,
    )


@router.get("/{document_id}", response_model=SupplierDocumentResponse)
def get_supplier_document(
    document_id: int,
    current_user: User = Depends(require_permission("import_documentation.view")),
    db: Session = Depends(get_db),
):
    return SupplierDocumentsService(db).get_document(document_id)


@router.put("/{document_id}", response_model=SupplierDocumentResponse)
def update_supplier_document(
    document_id: int,
    payload: SupplierDocumentUpdate,
    current_user: User = Depends(require_permission("import_documentation.upload")),
    db: Session = Depends(get_db),
):
    return SupplierDocumentsService(db).update_document(
        document_id,
        payload,
        actor=current_user.username,
    )


@router.delete("/{document_id}", response_model=SupplierDocumentResponse)
def delete_supplier_document(
    document_id: int,
    expected_version: Optional[int] = Query(None, ge=1),
    current_user: User = Depends(require_permission("import_documentation.upload")),
    db: Session = Depends(get_db),
):
    return SupplierDocumentsService(db).soft_delete_document(
        document_id,
        actor=current_user.username,
        expected_version=expected_version,
    )


@router.get("/{document_id}/versions", response_model=SupplierDocumentVersionListResponse)
def list_supplier_document_versions(
    document_id: int,
    current_user: User = Depends(require_permission("import_documentation.view")),
    db: Session = Depends(get_db),
):
    return SupplierDocumentsService(db).list_versions(document_id)


@router.post(
    "/{document_id}/versions",
    response_model=SupplierDocumentVersionResponse,
    status_code=201,
)
def append_supplier_document_version(
    document_id: int,
    payload: SupplierDocumentVersionCreate,
    current_user: User = Depends(require_permission("import_documentation.upload")),
    db: Session = Depends(get_db),
):
    return SupplierDocumentsService(db).append_version(
        document_id,
        payload,
        actor=current_user.username,
    )
