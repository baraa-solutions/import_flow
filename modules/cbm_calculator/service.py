from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, List, Optional, Tuple

from fastapi import HTTPException, status
from pydantic import ValidationError
from sqlalchemy.orm import Session

from modules.cbm_calculator.model import CBMCalculation
from modules.cbm_calculator.repository import CBMRepository
from modules.cbm_calculator.schemas import (
    CBMCalculationCreate,
    CBMCalculationResponse,
    CBMCalculationUpdate,
    CBMItemCreate,
    CBMQuickCalcRequest,
    CBMQuickCalcResponse,
    CloneCBMCalculationRequest,
)
from modules.cbm_calculator.validators import CBMValidator
from modules.common import cargo_math, enum_codes
from modules.common.record_version import (
    check_version_conflict,
    verify_and_bump_version_or_409,
)
from modules.common.validators import get_or_404
from modules.common.system_parameters import DEFAULT_AIR_VOLUMETRIC_KG_PER_CBM, air_volumetric_kg_per_cbm
from modules.import_files.repository import codes_by_ids
from modules.projects.model import Project
from modules.purchase_orders.model import PurchaseOrder

# "Not preloaded" marker for _to_response: list rows pass their (possibly None) values and never re-query.
_LOOKUP: Any = object()
KG_PER_LB = 0.45359237


def _to_kg(value: float, unit: str = "kg") -> float:
    """Convert weight in kg or lb to kg."""
    u = (unit or "kg").strip().lower()
    if u == "kg":
        return float(value)
    if u == "lb":
        return float(value) * KG_PER_LB
    raise ValueError(f"Unknown weight unit: {unit!r}")


def _containers_text(count: int) -> str:
    return f"{count} x {cargo_math.CONTAINER_C40_HC}"


def _method_code(value: Optional[str]) -> Optional[str]:
    return enum_codes.normalize(enum_codes.SHIPPING_METHOD, value) if value else value


def _container_code(value: Optional[str]) -> Optional[str]:
    # The legacy "N/A (Air Freight Cargo)" text normalizes to None (no container for air).
    return enum_codes.normalize(enum_codes.CONTAINER_TYPE, value) if value else None


class CBMService:

    @staticmethod
    def compute_items_and_totals(
        items: List[CBMItemCreate],
        kg_per_cbm: float = DEFAULT_AIR_VOLUMETRIC_KG_PER_CBM,
        shipment_mode: Optional[str] = None,
        divisor: Optional[float] = None,
        freight_type: Optional[str] = None,
    ) -> Tuple[List[dict], dict]:
        """Line measurements, volumetric / chargeable weight (``kg_per_cbm`` = configurable air factor),
        and the shipping-method / container recommendation as codes."""
        CBMValidator.validate_items(items)

        computed_items = []
        total_qty = 0
        sum_cbm = 0.0
        sum_gross_wt = Decimal("0")
        sum_net_wt = Decimal("0")
        sum_floor_area = 0.0
        sum_billed_cbm = 0.0
        all_stackable = True

        norm_mode = enum_codes.normalize(enum_codes.SHIPMENT_MODE, shipment_mode) if shipment_mode else None
        mode = (norm_mode or shipment_mode or "").strip().upper()

        for item in items:
            weight_unit = getattr(item, "weight_unit", "kg") or "kg"
            unit_wt_kg = _to_kg(item.gross_weight_per_unit_kg, weight_unit)
            if mode == "AIR" and unit_wt_kg <= 0:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail="الوزن الإجمالي مطلوب لحساب الوزن المحاسب للشحن الجوي.",
                )
            qty = item.quantity
            l_m, w_m, h_m = cargo_math.to_metres(item.length, item.width, item.height, item.unit)
            line_cbm = round(qty * l_m * w_m * h_m, 4)
            raw_line_gross_wt = Decimal(str(qty)) * Decimal(str(unit_wt_kg))
            line_gross_wt = round(qty * unit_wt_kg, 2)
            net_unit_wt = _to_kg(getattr(item, "net_weight_per_unit_kg", 0.0) or 0.0, weight_unit)
            raw_line_net_wt = Decimal(str(qty)) * Decimal(str(net_unit_wt))
            line_net_wt = round(qty * net_unit_wt, 2)
            line_floor_area = cargo_math.floor_area_m2(item.length_cm / 100.0, item.width_cm / 100.0, qty)

            item_stackable = item.is_stackable if item.is_stackable is not None else True
            if not item_stackable:
                all_stackable = False

            if mode in ("SEA", "LCL", "FCL", "OCEAN"):
                line_billed_cbm = cargo_math.lcl_chargeable_cbm(line_cbm, line_floor_area, item_stackable)
            elif mode in ("ROAD", "TRUCK"):
                line_billed_cbm = round(max(line_cbm, line_floor_area * cargo_math.ROAD_CLEARANCE_HEIGHT_M) if not item_stackable else line_cbm, 4)
            elif mode in ("AIR",):
                line_billed_cbm = round(max(line_cbm, line_floor_area * cargo_math.AIR_LOWER_DECK_CLEARANCE_HEIGHT_M) if not item_stackable else line_cbm, 4)
            else:
                line_billed_cbm = round(max(line_cbm, line_floor_area * cargo_math.AIR_LOWER_DECK_CLEARANCE_HEIGHT_M) if not item_stackable else line_cbm, 4)

            line_loss_of_height = max(0.0, round(line_billed_cbm - line_cbm, 4))

            # Volumetric & chargeable weight factoring in is_stackable
            item_divisor = item.divisor or divisor
            if item_divisor and item_divisor > 0:
                line_vol_wt = round((line_billed_cbm * cargo_math.CM3_PER_M3) / item_divisor, 2)
            else:
                line_vol_wt = round(cargo_math.volumetric_weight_kg(line_billed_cbm, kg_per_cbm), 2)

            line_chg_wt = round(max(line_gross_wt, line_vol_wt), 2)

            sum_cbm += line_cbm
            sum_gross_wt += raw_line_gross_wt
            sum_net_wt += raw_line_net_wt
            sum_floor_area += line_floor_area
            sum_billed_cbm += line_billed_cbm
            total_qty += qty

            computed_items.append({
                "package_type": item.package_type,
                "quantity": qty,
                "length": item.length,
                "width": item.width,
                "height": item.height,
                "unit": item.unit,
                "length_cm": round(l_m * 100.0, 2),
                "width_cm": round(w_m * 100.0, 2),
                "height_cm": round(h_m * 100.0, 2),
                "gross_weight_per_unit_kg": round(unit_wt_kg, 4),
                "weight_unit": weight_unit,
                "net_weight_per_unit_kg": round(net_unit_wt, 4),
                "total_cbm": line_cbm,
                "floor_area_m2": line_floor_area,
                "billed_cbm": line_billed_cbm,
                "loss_of_height_cbm": line_loss_of_height,
                "volumetric_weight_kg": line_vol_wt,
                "total_gross_weight_kg": line_gross_wt,
                "total_net_weight_kg": line_net_wt,
                "chargeable_weight_kg": line_chg_wt,
                "is_stackable": item_stackable,
                "freight_type": item.freight_type or freight_type,
                "divisor": item.divisor or divisor,
            })

        total_cbm = round(sum_cbm, 4)
        total_billed_cbm = round(sum_billed_cbm, 4)
        total_floor_area_m2 = round(sum_floor_area, 4)
        total_loss_of_height = max(0.0, round(total_billed_cbm - total_cbm, 4))
        total_gross_weight_kg = float(
            sum_gross_wt.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        )
        total_net_weight_kg = float(
            sum_net_wt.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        )

        if divisor and divisor > 0:
            total_volumetric_weight_kg = round((total_billed_cbm * cargo_math.CM3_PER_M3) / divisor, 2)
        else:
            total_volumetric_weight_kg = round(cargo_math.volumetric_weight_kg(total_billed_cbm, kg_per_cbm), 2)

        air_chargeable_weight_kg = round(max(total_gross_weight_kg, total_volumetric_weight_kg), 2)

        rec = cargo_math.recommend_container(total_cbm, total_gross_weight_kg)
        hybrid, flat, savings = cargo_math.container_counts_40hc(total_cbm)

        summary_totals = {
            "total_qty": total_qty,
            "total_cbm": total_cbm,
            "total_floor_area_m2": total_floor_area_m2,
            "total_billed_cbm": total_billed_cbm,
            "loss_of_height_cbm": total_loss_of_height,
            "total_gross_weight_kg": total_gross_weight_kg,
            "total_net_weight_kg": total_net_weight_kg,
            "total_volumetric_weight_kg": total_volumetric_weight_kg,
            "air_chargeable_weight_kg": air_chargeable_weight_kg,
            "is_stackable": all_stackable,
            "recommended_shipping_method": rec.shipping_method,
            "recommended_container_type": rec.container_type,
            "recommended_container_count": rec.container_count,
            "smart_hybrid_containers": _containers_text(hybrid),
            "flat_only_containers": _containers_text(flat),
            "hybrid_savings_count": savings,
            "smart_hybrid_containers_count": hybrid,
            "flat_only_containers_count": flat,
            "freight_type": freight_type,
            "divisor": divisor,
        }
        return computed_items, summary_totals

    @staticmethod
    def quick_calculate(
        request: CBMQuickCalcRequest, kg_per_cbm: float = DEFAULT_AIR_VOLUMETRIC_KG_PER_CBM
    ) -> CBMQuickCalcResponse:
        computed_items, summary = CBMService.compute_items_and_totals(
            request.items,
            kg_per_cbm=kg_per_cbm,
            shipment_mode=getattr(request, "shipment_mode", None),
            divisor=request.divisor,
            freight_type=request.freight_type,
        )
        return CBMQuickCalcResponse(**summary, items=computed_items)

    @staticmethod
    def quick_calculate_service(db: Session, request: CBMQuickCalcRequest) -> CBMQuickCalcResponse:
        return CBMService.quick_calculate(request, air_volumetric_kg_per_cbm(db))

    # ── Persistence ─────────────────────────────────────────────────────────────

    @staticmethod
    def _push_to_po(db: Session, calc: CBMCalculation, user: Optional[str]) -> None:
        """CBM totals onto the linked PO through the PO service (version bump + audit user, no commit)."""
        from modules.purchase_orders.service import PurchaseOrderService

        PurchaseOrderService(db).sync_cbm_to_po(
            calc.po_id,
            calc.total_cbm,
            calc.total_gross_weight_kg,
            calc.total_qty,
            user,
            total_floor_area_m2=getattr(calc, "total_floor_area_m2", None),
            total_billed_cbm=getattr(calc, "total_billed_cbm", None),
            commit=False,
        )

    @staticmethod
    def _commit_and_respond(db: Session, calc: CBMCalculation) -> CBMCalculationResponse:
        db.commit()
        db.refresh(calc)
        return CBMService._to_response(db, calc)

    @staticmethod
    def create_calculation_service(
        db: Session, payload: CBMCalculationCreate, user: Optional[str] = None
    ) -> CBMCalculationResponse:
        CBMValidator.validate_fk_references(
            db, project_id=payload.project_id, po_id=payload.po_id, import_file_id=payload.import_file_id
        )
        computed_items, summary = CBMService.compute_items_and_totals(
            payload.items,
            air_volumetric_kg_per_cbm(db),
            shipment_mode=payload.shipment_mode,
            divisor=payload.divisor,
            freight_type=payload.freight_type,
        )
        calc_data = {
            "title": payload.title,
            "import_file_id": payload.import_file_id,
            "project_id": payload.project_id,
            "po_id": payload.po_id,
            "notes": payload.notes,
            "is_stackable": payload.is_stackable if payload.is_stackable is not None else summary["is_stackable"],
            "shipment_mode": payload.shipment_mode,
            "created_by": user,
            "updated_by": user,
            **summary,
        }
        calc = CBMRepository.create(db, calc_data, computed_items)
        if calc.po_id:
            CBMService._push_to_po(db, calc, user)
        return CBMService._commit_and_respond(db, calc)

    @staticmethod
    def get_calculation_service(db: Session, calc_id: int) -> CBMCalculationResponse:
        return CBMService._to_response(db, get_or_404(db, CBMCalculation, calc_id, "حساب الحجم"))

    @staticmethod
    def list_calculations_service(
        db: Session,
        include_inactive: bool = False,
        import_file_id: Optional[int] = None,
        project_id: Optional[int] = None,
        po_id: Optional[int] = None,
        search: Optional[str] = None,
    ) -> List[CBMCalculationResponse]:
        records = CBMRepository.get_all(
            db,
            include_inactive=include_inactive,
            import_file_id=import_file_id,
            project_id=project_id,
            po_id=po_id,
            search=search,
        )
        if not records:
            return []

        # One query per linked table (no N+1).
        project_ids = {r.project_id for r in records if r.project_id}
        po_ids = {r.po_id for r in records if r.po_id}
        projects_map: Dict[int, str] = {}
        if project_ids:
            prjs = db.query(Project).filter(Project.project_id.in_(project_ids)).all()
            projects_map = {p.project_id: f"{p.project_code} - {p.project_name}" for p in prjs}
        pos_map: Dict[int, str] = {}
        if po_ids:
            pos = db.query(PurchaseOrder).filter(PurchaseOrder.po_id.in_(po_ids)).all()
            pos_map = {p.po_id: p.po_number for p in pos}
        file_codes = codes_by_ids(db, [r.import_file_id for r in records])

        return [
            CBMService._to_response(
                db,
                r,
                project_name=projects_map.get(r.project_id),
                po_number=pos_map.get(r.po_id),
                import_file_code=file_codes.get(r.import_file_id),
            )
            for r in records
        ]

    @staticmethod
    def update_calculation_service(
        db: Session, calc_id: int, payload: CBMCalculationUpdate, user: Optional[str] = None
    ) -> CBMCalculationResponse:
        calc = get_or_404(db, CBMCalculation, calc_id, "حساب الحجم", active_only=True)
        check_version_conflict(calc, expected_version=payload.version, table_name="cbm_calculations")
        old_po_id = calc.po_id
        CBMValidator.validate_fk_references(
            db, project_id=payload.project_id, po_id=payload.po_id, import_file_id=payload.import_file_id, stored=calc
        )

        calc_data = {
            name: getattr(payload, name)
            for name in ("title", "import_file_id", "project_id", "po_id", "notes", "is_stackable", "shipment_mode")
            if getattr(payload, name) is not None
        }
        calc_data["updated_by"] = user
        ship_mode = payload.shipment_mode if payload.shipment_mode is not None else calc.shipment_mode
        norm_mode = enum_codes.normalize(enum_codes.SHIPMENT_MODE, ship_mode) if ship_mode else None
        computed_items = None
        if payload.items is not None:
            div = payload.divisor if payload.divisor is not None else getattr(calc, "divisor", None)
            f_type = payload.freight_type if payload.freight_type is not None else getattr(calc, "freight_type", None)
            computed_items, summary = CBMService.compute_items_and_totals(
                payload.items,
                air_volumetric_kg_per_cbm(db),
                shipment_mode=norm_mode or ship_mode,
                divisor=div,
                freight_type=f_type,
            )
            calc_data.update(summary)
        elif (norm_mode or (ship_mode or "").strip().upper()) == "AIR" and any(
            (item.gross_weight_per_unit_kg or 0) <= 0 for item in calc.items
        ):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="الوزن الإجمالي مطلوب لحساب الوزن المحاسب للشحن الجوي.",
            )

        verify_and_bump_version_or_409(
            calc, expected_version=payload.version, table_name="cbm_calculations", db=db
        )
        updated_calc = CBMRepository.update(db, calc, calc_data, computed_items)
        if updated_calc.po_id and (payload.items is not None or updated_calc.po_id != old_po_id):
            CBMService._push_to_po(db, updated_calc, user)
        return CBMService._commit_and_respond(db, updated_calc)

    @staticmethod
    def link_to_po_service(
        db: Session,
        calc_id: int,
        po_id: Optional[int] = None,
        project_id: Optional[int] = None,
        user: Optional[str] = None,
        import_file_id: Optional[int] = None,
        expected_version: Optional[int] = None,
    ) -> CBMCalculationResponse:
        calc = get_or_404(db, CBMCalculation, calc_id, "حساب الحجم", active_only=True)
        check_version_conflict(calc, expected_version=expected_version, table_name="cbm_calculations")
        CBMValidator.validate_fk_references(db, project_id=project_id, po_id=po_id, import_file_id=import_file_id)

        calc_data: dict = {"updated_by": user}
        if import_file_id is not None:
            calc_data["import_file_id"] = import_file_id
        if po_id is not None:
            calc_data["po_id"] = po_id
            po = CBMRepository.get_po(db, po_id)
            if po is not None and po.project_id:
                calc_data["project_id"] = po.project_id
        if project_id is not None:
            calc_data["project_id"] = project_id

        verify_and_bump_version_or_409(
            calc, expected_version=expected_version, table_name="cbm_calculations", db=db
        )
        updated = CBMRepository.update(db, calc, calc_data)
        if po_id is not None:
            CBMService._push_to_po(db, updated, user)
        return CBMService._commit_and_respond(db, updated)

    @staticmethod
    def soft_delete_service(
        db: Session, calc_id: int, user: Optional[str] = None, expected_version: Optional[int] = None
    ) -> dict:
        calc = get_or_404(db, CBMCalculation, calc_id, "حساب الحجم")
        verify_and_bump_version_or_409(
            calc, expected_version=expected_version, table_name="cbm_calculations", db=db
        )
        calc.updated_by = user
        CBMRepository.soft_delete(db, calc)
        db.commit()
        return {"message": f"Calculation record '{calc.calc_code}' soft deleted successfully."}

    @staticmethod
    def restore_service(
        db: Session, calc_id: int, user: Optional[str] = None, expected_version: Optional[int] = None
    ) -> CBMCalculationResponse:
        calc = get_or_404(db, CBMCalculation, calc_id, "حساب الحجم")
        verify_and_bump_version_or_409(
            calc, expected_version=expected_version, table_name="cbm_calculations", db=db
        )
        calc.updated_by = user
        CBMRepository.restore(db, calc)
        return CBMService._commit_and_respond(db, calc)

    @staticmethod
    def clone_cbm_calculation(
        db: Session,
        calc_id: int,
        payload: CloneCBMCalculationRequest,
        user: Optional[str] = None,
    ) -> CBMCalculationResponse:
        calc = get_or_404(db, CBMCalculation, calc_id, "حساب الحجم", active_only=True)

        new_code = (
            payload.new_code.strip()
            if payload.new_code and payload.new_code.strip()
            else CBMRepository.generate_calc_code(db)
        )
        if db.query(CBMCalculation).filter(CBMCalculation.calc_code == new_code).first():
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"كود حساب الحجم '{new_code}' مستخدم بالفعل.",
            )

        computed_items: List[dict] = []
        # No items -> no measurements and no recommendation (CBM-06).
        summary: dict = {
            "total_qty": 0,
            "total_cbm": 0.0,
            "total_gross_weight_kg": 0.0,
            "total_volumetric_weight_kg": 0.0,
            "air_chargeable_weight_kg": 0.0,
            "recommended_shipping_method": None,
            "recommended_container_type": None,
            "recommended_container_count": 0,
        }
        if payload.copy_items and calc.items:
            try:
                item_objs = [
                    CBMItemCreate(
                        package_type=item.package_type,
                        quantity=item.quantity,
                        length=item.length_cm,
                        width=item.width_cm,
                        height=item.height_cm,
                        unit="cm",
                        gross_weight_per_unit_kg=item.gross_weight_per_unit_kg,
                        is_stackable=item.is_stackable,
                    )
                    for item in calc.items
                ]
            except (ValidationError, ValueError):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="لا يمكن نسخ بند بأبعاد صفرية.",
                )
            computed_items, summary = CBMService.compute_items_and_totals(
                item_objs, air_volumetric_kg_per_cbm(db), shipment_mode=calc.shipment_mode
            )

        calc_data = {
            "title": payload.new_title or f"Copy of {calc.title or calc.calc_code}",
            "import_file_id": None,  # a clone is a new standalone draft
            "project_id": calc.project_id,
            "po_id": None,
            "notes": payload.notes if payload.notes is not None else calc.notes,
            "is_stackable": calc.is_stackable,
            "shipment_mode": calc.shipment_mode,
            "created_by": user,
            "updated_by": user,
            **summary,
        }
        new_calc = CBMRepository.create(db, calc_data, computed_items, calc_code=new_code)
        return CBMService._commit_and_respond(db, new_calc)

    @staticmethod
    def _to_response(
        db: Session,
        calc: CBMCalculation,
        project_name: Any = _LOOKUP,
        po_number: Any = _LOOKUP,
        import_file_code: Any = _LOOKUP,
    ) -> CBMCalculationResponse:
        if project_name is _LOOKUP:
            prj = db.get(Project, calc.project_id) if calc.project_id else None
            project_name = f"{prj.project_code} - {prj.project_name}" if prj else None
        if po_number is _LOOKUP:
            po = db.get(PurchaseOrder, calc.po_id) if calc.po_id else None
            po_number = po.po_number if po else None
        if import_file_code is _LOOKUP:
            import_file_code = codes_by_ids(db, [calc.import_file_id]).get(calc.import_file_id)

        resp = CBMCalculationResponse.model_validate(calc)
        resp.project_name = project_name
        resp.po_number = po_number
        resp.import_file_code = import_file_code
        # Legacy rows hold bilingual labels: answer codes.
        resp.recommended_shipping_method = _method_code(calc.recommended_shipping_method)
        resp.recommended_container_type = _container_code(calc.recommended_container_type)

        tot_floor = 0.0
        tot_billed = 0.0
        mode = (calc.shipment_mode or "").upper().strip()
        for item in resp.items:
            if item.floor_area_m2 is None:
                item.floor_area_m2 = cargo_math.floor_area_m2(item.length_cm / 100.0, item.width_cm / 100.0, item.quantity)
            if item.billed_cbm is None:
                if item.is_stackable:
                    item.billed_cbm = item.total_cbm
                elif mode in ("SEA", "LCL", "FCL", "OCEAN"):
                    item.billed_cbm = cargo_math.lcl_chargeable_cbm(item.total_cbm, item.floor_area_m2, False)
                elif mode in ("ROAD", "TRUCK"):
                    item.billed_cbm = round(max(item.total_cbm, item.floor_area_m2 * cargo_math.ROAD_CLEARANCE_HEIGHT_M), 4)
                else:
                    item.billed_cbm = round(max(item.total_cbm, item.floor_area_m2 * cargo_math.AIR_LOWER_DECK_CLEARANCE_HEIGHT_M), 4)
            if item.loss_of_height_cbm is None:
                item.loss_of_height_cbm = max(0.0, round(item.billed_cbm - item.total_cbm, 4))
            tot_floor += item.floor_area_m2
            tot_billed += item.billed_cbm

        if resp.total_floor_area_m2 is None:
            resp.total_floor_area_m2 = round(tot_floor, 4)
        if resp.total_billed_cbm is None:
            resp.total_billed_cbm = round(tot_billed, 4)
        if resp.loss_of_height_cbm is None:
            resp.loss_of_height_cbm = max(0.0, round(tot_billed - resp.total_cbm, 4))

        return resp
