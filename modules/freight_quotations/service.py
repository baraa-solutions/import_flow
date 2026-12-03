"""
Freight Quotations Calculation & Business Service Engine (BP-008)
"""

from datetime import datetime, timezone
from typing import List, Optional, Dict
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from fastapi import HTTPException, status
from modules.freight_quotations.model import FreightRFQRequest, FreightQuotationItem
from modules.freight_quotations.schemas import (
    FreightRFQRequestCreate,
    FreightRFQRequestUpdate,
    FreightRFQRequestResponse,
    RankedForwarderQuote,
    RFQBenchmarkResponse,
)
from modules.freight_quotations.repository import FreightQuotationRepository
from modules.freight_quotations.validators import (
    validate_carrier_exists,
    validate_quotation_dates,
    validate_import_file_exists,
    validate_po_exists,
    validate_project_exists,
    validate_quotation_currencies,
)
from modules.common.validators import get_or_404, not_null_columns
from modules.import_files.repository import codes_by_ids
from modules.financial_settlement.service import SettlementFx, _as_date

# Multi-Factor Weighted Scoring & Ranking Engine Constants (BP-008 & AI-BENCH-007)
COST_WEIGHT = 50.0
FREE_DAYS_WEIGHT = 25.0
FREE_DAYS_CAP = 28
TRANSIT_WEIGHT = 15.0
RELIABILITY_WEIGHT = 10.0


class FreightQuotationService:

    @staticmethod
    def _egp_totals(
        db: Session,
        rfq: FreightRFQRequest,
        fx: Optional[SettlementFx] = None,
    ) -> Dict[int, float]:
        """
        Calculates EGP equivalent total_cost for each quotation in the RFQ.
        Uses SettlementFx(db, "commercial").rate(q.currency_code, rfq.crd_date).
        A missing exchange rate raises HTTP 409 SETTLEMENT_FX_RATE_MISSING.
        Returns a dict mapping quotation_id -> total_cost_egp.
        """
        quotes = rfq.quotations or []
        if not quotes:
            return {}
        fx_engine = fx or SettlementFx(db, "commercial")
        rfq_date = _as_date(rfq.crd_date)
        res: Dict[int, float] = {}
        for q in quotes:
            rate = fx_engine.rate(q.currency_code, rfq_date)
            res[q.quotation_id] = round(float(q.total_cost or 0.0) * rate, 2)
        return res

    @staticmethod
    def _compute_rfq_metrics(
        db: Session,
        db_rfq: FreightRFQRequest,
        import_file_code: Optional[str] = None,
        fx: Optional[SettlementFx] = None,
    ) -> FreightRFQRequestResponse:
        """
        Calculates summary metrics: lowest freight cost, avg freight cost, fastest transit days, avg transit days, awarded provider name.
        Uses EGP totals converted via SettlementFx commercial rate on CRD date.
        Pure read computation: never mutates quotation or RFQ state.
        """
        quotes = db_rfq.quotations or []
        total_count = len(quotes)

        included_quotes = [q for q in quotes if not q.is_excluded_from_avg]

        lowest_cost = 0.0
        avg_cost = 0.0
        fastest_transit = 0
        avg_transit = 0.0
        awarded_name: Optional[str] = None
        egp_by_id: Dict[int, float] = {}

        if quotes:
            egp_by_id = FreightQuotationService._egp_totals(db, db_rfq, fx=fx)
            egp_costs = [egp_by_id[q.quotation_id] for q in quotes if q.quotation_id in egp_by_id]
            if egp_costs:
                lowest_cost = round(min(egp_costs), 2)

            if db_rfq.selected_quotation_id:
                for q in quotes:
                    if q.quotation_id == db_rfq.selected_quotation_id:
                        awarded_name = q.provider_name
                        break

        if included_quotes:
            inc_egp_costs = [
                egp_by_id[q.quotation_id] for q in included_quotes if q.quotation_id in egp_by_id
            ]
            if inc_egp_costs:
                avg_cost = round(sum(inc_egp_costs) / len(inc_egp_costs), 2)

            transits = [q.transit_days for q in included_quotes]
            fastest_transit = min(transits)
            avg_transit = round(sum(transits) / len(transits), 1)

        if import_file_code is None and db_rfq.import_file_id:
            import_file_code = codes_by_ids(db, [db_rfq.import_file_id]).get(db_rfq.import_file_id)

        res = FreightRFQRequestResponse.model_validate(db_rfq)
        for q_resp in res.quotations:
            q_resp.total_cost_egp = egp_by_id.get(q_resp.quotation_id)

        res.total_quotations_count = total_count
        res.lowest_freight_cost = lowest_cost
        res.average_freight_cost = avg_cost
        res.fastest_transit_days = fastest_transit
        res.average_transit_days = avg_transit
        res.awarded_provider_name = awarded_name
        res.import_file_code = import_file_code
        res.comparison_currency = "EGP"
        return res

    @staticmethod
    def create_rfq(
        db: Session, rfq_in: FreightRFQRequestCreate, user: Optional[str] = None
    ) -> FreightRFQRequestResponse:
        if rfq_in.import_file_id:
            validate_import_file_exists(db, rfq_in.import_file_id)
        if rfq_in.po_id:
            validate_po_exists(db, rfq_in.po_id)
        if rfq_in.project_id:
            validate_project_exists(db, rfq_in.project_id)

        for q in rfq_in.quotations:
            validate_carrier_exists(db, q.provider_id)
            validate_quotation_dates(rfq_in.crd_date, q.sailing_date, q.estimated_arrival_date)
        if rfq_in.quotations:
            validate_quotation_currencies(db, rfq_in.quotations)

        for attempt in range(1, 4):
            code = FreightQuotationRepository.generate_rfq_code(db)
            try:
                db_rfq = FreightQuotationRepository.create(
                    db, rfq_in, code=code, user=user
                )  # flush only
                db.commit()
                db.refresh(db_rfq)
                return FreightQuotationService._compute_rfq_metrics(db, db_rfq)
            except IntegrityError:
                db.rollback()
                if not FreightQuotationRepository.get_by_code(db, code):
                    raise
                if attempt == 3:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail=f"كود طلب عروض الأسعار '{code}' مستخدم بالفعل، يرجى إعادة المحاولة.",
                    )
                continue
        raise AssertionError("unreachable")  # pragma: no cover

    @staticmethod
    def get_rfq(db: Session, rfq_id: int) -> FreightRFQRequestResponse:
        db_rfq = get_or_404(db, FreightRFQRequest, rfq_id, "طلب عروض الأسعار")
        return FreightQuotationService._compute_rfq_metrics(db, db_rfq)

    @staticmethod
    def list_rfqs(
        db: Session,
        include_inactive: bool = False,
        search: Optional[str] = None,
        shipping_method: Optional[str] = None,
        import_file_id: Optional[int] = None,
        po_id: Optional[int] = None,
        project_id: Optional[int] = None,
        status: Optional[str] = None,
    ) -> List[FreightRFQRequestResponse]:
        rfqs = FreightQuotationRepository.get_all(
            db,
            include_inactive=include_inactive,
            search=search,
            shipping_method=shipping_method,
            import_file_id=import_file_id,
            po_id=po_id,
            project_id=project_id,
            status=status,
        )
        file_ids = [r.import_file_id for r in rfqs if r.import_file_id]
        codes_map = codes_by_ids(db, file_ids) if file_ids else {}
        fx = SettlementFx(db, "commercial")
        return [
            FreightQuotationService._compute_rfq_metrics(
                db, r, import_file_code=codes_map.get(r.import_file_id), fx=fx
            )
            for r in rfqs
        ]

    @staticmethod
    def update_rfq(
        db: Session,
        rfq_id: int,
        update_in: FreightRFQRequestUpdate,
        user: Optional[str] = None,
    ) -> FreightRFQRequestResponse:
        db_rfq = get_or_404(db, FreightRFQRequest, rfq_id, "طلب عروض الأسعار")

        data = update_in.model_dump(exclude_unset=True)
        protected = not_null_columns(FreightRFQRequest)
        cleared = sorted(name for name, val in data.items() if val is None and name in protected)
        if cleared:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"لا يمكن مسح الحقول الإلزامية: {', '.join(cleared)}",
            )

        if update_in.import_file_id:
            validate_import_file_exists(db, update_in.import_file_id)
        if update_in.po_id:
            validate_po_exists(db, update_in.po_id)
        if update_in.project_id:
            validate_project_exists(db, update_in.project_id)

        crd = update_in.crd_date or db_rfq.crd_date
        if update_in.quotations is not None:
            sent_ids = [q.quotation_id for q in update_in.quotations if q.quotation_id is not None]
            if len(sent_ids) != len(set(sent_ids)):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="يوجد تكرار في معرفات عروض الأسعار في الطلب.",
                )

            if db_rfq.selected_quotation_id and db_rfq.selected_quotation_id not in sent_ids:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="لا يمكن حذف العرض المعتمد.",
                )

            existing_ids = {q.quotation_id for q in db_rfq.quotations}
            for q in update_in.quotations:
                if q.quotation_id is not None and q.quotation_id not in existing_ids:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail=f"عرض السعر رقم {q.quotation_id} غير تابع لطلب عروض الأسعار.",
                    )
                validate_carrier_exists(db, q.provider_id)
                validate_quotation_dates(crd, q.sailing_date, q.estimated_arrival_date)
            validate_quotation_currencies(db, update_in.quotations)

        updated_rfq = FreightQuotationRepository.update(db, db_rfq, update_in, user=user)
        db.commit()
        db.refresh(updated_rfq)
        return FreightQuotationService._compute_rfq_metrics(db, updated_rfq)

    @staticmethod
    def award_quotation(
        db: Session,
        rfq_id: int,
        quotation_id: int,
        user: Optional[str] = None,
    ) -> FreightRFQRequestResponse:
        """
        Awards a specific carrier quotation, freezes choice, and updates RFQ status to 'Awarded'.
        Also bidirectionally synchronizes the awarded scenario with the linked ImportFile.
        """
        db_rfq = get_or_404(db, FreightRFQRequest, rfq_id, "طلب عروض الأسعار", active_only=True)

        if db_rfq.status == "Cancelled":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="لا يمكن اعتماد عرض سعر لطلب عروض أسعار ملغي (Cancelled).",
            )

        found_quote = None
        for q in db_rfq.quotations:
            if q.quotation_id == quotation_id:
                q.is_awarded = True
                found_quote = q
            else:
                q.is_awarded = False

        if not found_quote:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"عرض السعر رقم '{quotation_id}' غير موجود في طلب عروض الأسعار '{rfq_id}'.",
            )

        db_rfq.selected_quotation_id = quotation_id
        db_rfq.status = "Awarded"
        if user is not None:
            db_rfq.updated_by = user
        db_rfq.updated_at = datetime.now(timezone.utc)

        # Bidirectional sync with linked ImportFile
        if db_rfq.import_file_id:
            from modules.import_files.model import ImportFile
            imp = db.query(ImportFile).filter(
                ImportFile.import_file_id == db_rfq.import_file_id
            ).first()
            if imp:
                imp.selected_scenario = f"{found_quote.provider_name} ({db_rfq.rfq_code})"
                if found_quote.free_days_at_pod:
                    imp.target_free_days = found_quote.free_days_at_pod
                if hasattr(imp, "pol_id") and getattr(db_rfq, "pol_id", None):
                    imp.pol_id = db_rfq.pol_id
                elif db_rfq.pol_name:
                    imp.port_of_loading = db_rfq.pol_name
                if hasattr(imp, "pod_id") and getattr(db_rfq, "pod_id", None):
                    imp.pod_id = db_rfq.pod_id
                elif db_rfq.pod_name:
                    imp.port_of_discharge = db_rfq.pod_name
                if db_rfq.crd_date:
                    imp.cargo_ready_date = db_rfq.crd_date

        db.commit()
        db.refresh(db_rfq)
        return FreightQuotationService._compute_rfq_metrics(db, db_rfq)

    @staticmethod
    def soft_delete_rfq(
        db: Session, rfq_id: int, user: Optional[str] = None
    ) -> FreightRFQRequestResponse:
        db_rfq = get_or_404(db, FreightRFQRequest, rfq_id, "طلب عروض الأسعار")
        deleted_rfq = FreightQuotationRepository.soft_delete(db, db_rfq, user=user)
        if db_rfq.import_file_id:
            from modules.import_files.model import ImportFile
            imp = db.query(ImportFile).filter(ImportFile.import_file_id == db_rfq.import_file_id).first()
            if imp and imp.selected_scenario and (db_rfq.rfq_code in imp.selected_scenario):
                imp.selected_scenario = None
        db.commit()
        db.refresh(deleted_rfq)
        return FreightQuotationService._compute_rfq_metrics(db, deleted_rfq)

    @staticmethod
    def restore_rfq(
        db: Session, rfq_id: int, user: Optional[str] = None
    ) -> FreightRFQRequestResponse:
        db_rfq = get_or_404(db, FreightRFQRequest, rfq_id, "طلب عروض الأسعار")
        restored_rfq = FreightQuotationRepository.restore(db, db_rfq, user=user)
        db.commit()
        db.refresh(restored_rfq)
        return FreightQuotationService._compute_rfq_metrics(db, restored_rfq)

    @staticmethod
    def evaluate_and_rank_rfq_quotes(db: Session, rfq_id: int) -> RFQBenchmarkResponse:
        """
        AI-BENCH-007: Multi-Factor Weighted Scoring & Ranking Engine for Competing Freight Quotes.
        Weights: Cost (50%), Free Days (25%), Transit Time (15%), Partner Reliability (10%).
        All cost evaluations are performed in EGP equivalent using SettlementFx commercial rate on CRD date.
        """
        db_rfq = get_or_404(db, FreightRFQRequest, rfq_id, "طلب عروض الأسعار")

        quotes = db_rfq.quotations or []
        if not quotes:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="لا توجد عروض أسعار مسجلة في هذا الطلب لإجراء المقارنة والمفاضلة.",
            )

        fx = SettlementFx(db, "commercial")
        egp_by_id = FreightQuotationService._egp_totals(db, db_rfq, fx=fx)

        included = [q for q in quotes if not q.is_excluded_from_avg] or quotes
        included_egp_costs = [egp_by_id[q.quotation_id] for q in included]

        min_cost = min(included_egp_costs)
        max_cost = max(included_egp_costs)
        avg_cost_egp = sum(included_egp_costs) / len(included_egp_costs)

        transits = [q.transit_days for q in included]
        min_transit = min(transits)
        max_transit = max(transits)

        scored_quotes = []

        for q in quotes:
            q_egp = egp_by_id[q.quotation_id]

            # 1. Cost Score (50 points max, clamped to [0, COST_WEIGHT] for excluded outliers)
            if max_cost == min_cost:
                cost_score = COST_WEIGHT
            else:
                raw_score = COST_WEIGHT * (1.0 - (q_egp - min_cost) / (max_cost - min_cost))
                cost_score = max(0.0, min(float(COST_WEIGHT), raw_score))

            # 2. Free Days Score (25 points max, baseline 14 days, max 28 days)
            free_days_score = FREE_DAYS_WEIGHT * (min(FREE_DAYS_CAP, max(0, q.free_days_at_pod)) / float(FREE_DAYS_CAP))

            # 3. Transit Score (15 points max, clamped to [0, TRANSIT_WEIGHT] for excluded outliers)
            if max_transit == min_transit:
                transit_score = TRANSIT_WEIGHT
            else:
                raw_transit = TRANSIT_WEIGHT * (1.0 - (q.transit_days - min_transit) / (max_transit - min_transit))
                transit_score = max(0.0, min(float(TRANSIT_WEIGHT), raw_transit))

            # 4. Partner Reliability (10 points) - constant for all until a provider rating exists (CTO Q5)
            partner_score = RELIABILITY_WEIGHT

            cost_score = round(cost_score, 1)
            free_days_score = round(free_days_score, 1)
            transit_score = round(transit_score, 1)
            partner_score = round(partner_score, 1)
            composite_score = round(cost_score + free_days_score + transit_score + partner_score, 1)
            cost_saving = round(avg_cost_egp - q_egp, 2)

            # Key Advantages
            advantages = []
            if q_egp == min_cost:
                advantages.append("أقل سعر إجمالي شامل")
            if q.free_days_at_pod >= 21:
                advantages.append(f"فترة سماح ممتازة بالميناء ({q.free_days_at_pod} يوماً)")
            elif q.free_days_at_pod >= 14:
                advantages.append("فترة سماح قياسية (14 يوماً)")
            if q.transit_days == min_transit:
                advantages.append(f"أسرع زمن ترانزيت ({q.transit_days} يوماً)")
            if cost_saving > 0:
                advantages.append(f"وفر مالي بقيمة {cost_saving:,.2f} EGP مقارنة بالمتوسط")

            scored_quotes.append({
                "quote": q,
                "total_cost_egp": q_egp,
                "cost_score": cost_score,
                "free_days_score": free_days_score,
                "transit_score": transit_score,
                "reliability_score": partner_score,
                "composite_score": composite_score,
                "cost_saving": cost_saving,
                "advantages": advantages,
            })

        # Rank descending by composite score, then by total_cost_egp ascending
        scored_quotes.sort(key=lambda x: (-x["composite_score"], x["total_cost_egp"]))

        ranked_list: List[RankedForwarderQuote] = []
        for idx, item in enumerate(scored_quotes, start=1):
            q_entity = item["quote"]
            ranked_list.append(
                RankedForwarderQuote(
                    rank=idx,
                    quotation_id=q_entity.quotation_id,
                    provider_id=q_entity.provider_id,
                    provider_name=q_entity.provider_name,
                    vessel_name=q_entity.vessel_name,
                    total_cost=q_entity.total_cost,
                    total_cost_egp=item["total_cost_egp"],
                    currency_code=q_entity.currency_code,
                    transit_days=q_entity.transit_days,
                    free_days_at_pod=q_entity.free_days_at_pod,
                    cost_score=item["cost_score"],
                    free_days_score=item["free_days_score"],
                    transit_score=item["transit_score"],
                    reliability_score=item["reliability_score"],
                    composite_score=item["composite_score"],
                    cost_saving_vs_average=item["cost_saving"],
                    key_advantages=item["advantages"],
                )
            )

        top_three = ranked_list[:3]

        # Executive Recommendation
        winner = top_three[0]
        route_str = f"{db_rfq.pol_name} ──> {db_rfq.pod_name}"
        adv_text = "، ".join(winner.key_advantages) if winner.key_advantages else "توازن ممتاز بين السعر والشروط"
        recommendation = (
            f"التوصية التنفيذية للاعتماد: يوصى بحجز الشحنة على العرض التنافسي الأول [{winner.provider_name}] "
            f"بإجمالي تكلفة {winner.total_cost:,.2f} {winner.currency_code}، وبزمن ترانزيت {winner.transit_days} يوماً وسماح {winner.free_days_at_pod} يوماً. "
            f"حقق العرض أعلى درجة تقييم موزونة ({winner.composite_score:.1f}/100) ويوفر {winner.cost_saving_vs_average:,.2f} EGP مقارنة بمتوسط عروض المسار ({adv_text})."
        )

        rfq_date = _as_date(db_rfq.crd_date)
        usd_rate = fx.rate_or_none("USD", rfq_date)
        avg_cost_usd = round(avg_cost_egp / usd_rate, 2) if (usd_rate and usd_rate > 0) else None

        return RFQBenchmarkResponse(
            rfq_id=db_rfq.rfq_id,
            rfq_code=db_rfq.rfq_code,
            title=db_rfq.title,
            route=route_str,
            total_quotes_analyzed=len(quotes),
            average_cost_egp=round(avg_cost_egp, 2),
            average_cost_usd=avg_cost_usd,
            top_three_quotes=top_three,
            all_ranked_quotes=ranked_list,
            executive_recommendation_ar=recommendation,
        )

