"""
Route & Supplier Intelligence Router (AI-ROUTE-006)
"""

from typing import List, Optional
from fastapi import APIRouter, Depends, Query, status
from modules.auth.permissions import require_any_permission, require_permission
from modules.auth.router import get_current_user
from sqlalchemy.orm import Session
from database.database import get_db

from .schemas import (
    SupplierRouteIntelligenceResponse,
    OperationalNoteItem,
    RouteOperationalNoteCreate,
    RoutePreferenceRecommendationResponse,
)
from .service import (
    get_supplier_route_intelligence_service,
    add_route_operational_note_service,
    recommend_routes_for_supplier_service,
)
from . import repository

router = APIRouter(prefix="/api/v1/route-intelligence", tags=["Route & Supplier Intelligence"], dependencies=[Depends(get_current_user)])


@router.get(
    "/recommendations",
    response_model=RoutePreferenceRecommendationResponse,
    summary="ترشيح أفضل المسارات بناءً على تاريخ المورد ونوع البضاعة (اقتراح فقط - D06)",
    dependencies=[Depends(require_permission("master_data.view"))],
)
def get_route_recommendations_endpoint(
    supplier_id: int = Query(..., ge=1),
    product_category: Optional[str] = Query(None),
    hs_code: Optional[str] = Query(None),
    shipment_type: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    return recommend_routes_for_supplier_service(
        db,
        supplier_id,
        product_category=product_category,
        hs_code=hs_code,
        shipment_type=shipment_type,
    )


@router.get(
    "/supplier/{supplier_id}",
    response_model=SupplierRouteIntelligenceResponse,
    summary="جلب بطاقة الذكاء التاريخية والتفاوضية للمورد والمسار اللوجستي",
    dependencies=[Depends(require_permission("master_data.view"))],
)
def get_supplier_intelligence_endpoint(supplier_id: int, db: Session = Depends(get_db)):
    return get_supplier_route_intelligence_service(db, supplier_id)


@router.post(
    "/notes",
    response_model=OperationalNoteItem,
    status_code=status.HTTP_201_CREATED,
    summary="تسجيل ملاحظة تشغيلية أو تحذير تفاوضي لمسار ومورد",
    dependencies=[Depends(require_any_permission("master_data.edit", "import_files.edit"))],
)
def create_operational_note_endpoint(req: RouteOperationalNoteCreate, db: Session = Depends(get_db)):
    return add_route_operational_note_service(db, req)


@router.get(
    "/supplier/{supplier_id}/notes",
    response_model=List[OperationalNoteItem],
    summary="جلب قائمة الملاحظات التشغيلية والتاريخية للمورد",
    dependencies=[Depends(require_permission("master_data.view"))],
)
def get_supplier_notes_endpoint(supplier_id: int, db: Session = Depends(get_db)):
    notes = repository.get_notes_by_supplier(db, supplier_id)
    return notes
