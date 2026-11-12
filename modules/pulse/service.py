from datetime import date, timedelta
from typing import Dict, List, Optional
from sqlalchemy.orm import Session

from modules.currencies.model import Currency, ExchangeRate
from modules.demurrage_detention.model import DemurragePolicy, DemurrageTracking
from modules.file_closure.validators import FILE_CLOSED_STATUSES, FILE_STATUS_CLOSED_PENDING
from modules.import_documentation.model import ShipmentDocumentItem
from modules.import_files.model import ImportFile
from .schemas import (
    CostOverrunAlert,
    DemurrageExpiringAlert,
    MissingDocAlert,
    PulseActiveFileItem,
    PulseAlertsBundle,
    PulseSummary,
    TodayPulseResponse,
)


def _latest_commercial_rates(db: Session) -> Dict[str, float]:
    """Load latest active commercial exchange rates per currency without inventing defaults."""
    rates: Dict[str, float] = {"EGP": 1.0}
    currencies = db.query(Currency).filter(Currency.is_active == True).all()
    for cur in currencies:
        code = (cur.currency_code or "").upper()
        if not code or code == "EGP":
            continue
        latest = (
            db.query(ExchangeRate)
            .filter(
                ExchangeRate.currency_id == cur.currency_id,
                ExchangeRate.is_active == True,
            )
            .order_by(ExchangeRate.effective_date.desc(), ExchangeRate.rate_id.desc())
            .first()
        )
        if latest and float(latest.commercial_rate or 0.0) > 0:
            rates[code] = float(latest.commercial_rate)
    return rates


def get_today_pulse_service(db: Session) -> TodayPulseResponse:
    today = date.today()
    inactive_file_statuses = set(FILE_CLOSED_STATUSES) | {"Archived"}

    active_files_orm: List[ImportFile] = (
        db.query(ImportFile)
        .filter(
            ImportFile.is_active == True,
            ~ImportFile.status.in_(inactive_file_statuses),
        )
        .order_by(ImportFile.import_file_id.desc())
        .limit(100)
        .all()
    )
    file_map = {f.import_file_id: f for f in active_files_orm}

    pending_closure_count = (
        db.query(ImportFile)
        .filter(
            ImportFile.is_active == True,
            ImportFile.status == FILE_STATUS_CLOSED_PENDING,
        )
        .count()
    )

    # 1. Alert 1: Demurrage free time expiring within <= 48 hours (2 days)
    demurrage_alerts: List[DemurrageExpiringAlert] = []
    policies_by_id: Dict[int, DemurragePolicy] = {
        p.policy_id: p
        for p in db.query(DemurragePolicy).filter(DemurragePolicy.is_active == True).all()
    }
    active_trackings = (
        db.query(DemurrageTracking)
        .filter(
            DemurrageTracking.is_active == True,
            DemurrageTracking.gate_out_date.is_(None),
            ~DemurrageTracking.status.in_(("Closed", "Pushed to Settlement")),
        )
        .all()
    )
    for dt in active_trackings:
        if not dt.discharge_date:
            continue
        policy = policies_by_id.get(dt.policy_id) if dt.policy_id else None
        free_days = int(policy.demurrage_free_days if policy else 14)
        deadline = dt.discharge_date + timedelta(days=free_days)
        days_rem = (deadline - today).days
        if days_rem <= 2:
            imp = file_map.get(dt.import_file_id) if dt.import_file_id else None
            demurrage_alerts.append(
                DemurrageExpiringAlert(
                    tracking_id=dt.tracking_id,
                    tracking_code=dt.tracking_code,
                    import_file_id=dt.import_file_id,
                    import_file_code=dt.import_file_code
                    or (imp.import_file_code if imp else f"IMP-{dt.import_file_id or '-'}"),
                    carrier_name=dt.carrier_name,
                    bill_of_lading_no=dt.bill_of_lading_no,
                    port_name=dt.port_name,
                    discharge_date=dt.discharge_date.isoformat(),
                    free_days=free_days,
                    deadline_date=deadline.isoformat(),
                    days_remaining=days_rem,
                )
            )

    # 2. Alert 2: Cost Overrun >= 10% (using stored variance or real DB FX rate only)
    fx_rates = _latest_commercial_rates(db)
    cost_overrun_alerts: List[CostOverrunAlert] = []
    for f in active_files_orm:
        actual_egp = float(f.actual_landed_cost_total_egp or 0.0)
        if actual_egp <= 0:
            continue
        est_raw = float(f.estimated_cost or 0.0)
        ccy = (f.estimated_cost_currency or "USD").upper()
        rate: Optional[float] = fx_rates.get(ccy)
        est_egp = round(est_raw * rate, 2) if (est_raw > 0 and rate is not None) else 0.0
        stored_var_pct = float(f.actual_landed_cost_variance_pct or 0.0)
        if est_egp > 0:
            var_pct = round(((actual_egp - est_egp) / est_egp) * 100.0, 1)
        else:
            var_pct = round(stored_var_pct, 1)
        if var_pct >= 10.0:
            cost_overrun_alerts.append(
                CostOverrunAlert(
                    import_file_id=f.import_file_id,
                    import_file_code=f.import_file_code,
                    supplier_name=f.supplier_name,
                    estimated_cost_egp=est_egp,
                    actual_landed_cost_egp=round(actual_egp, 2),
                    variance_pct=var_pct,
                )
            )

    # 3. Alert 3: Missing / unreceived documents on unreleased active files
    missing_doc_alerts: List[MissingDocAlert] = []
    unreleased_ids = [f.import_file_id for f in active_files_orm if not f.is_customs_released]
    if unreleased_ids:
        pending_docs = (
            db.query(ShipmentDocumentItem)
            .filter(
                ShipmentDocumentItem.is_active == True,
                ShipmentDocumentItem.import_file_id.in_(unreleased_ids),
                (
                    ShipmentDocumentItem.received_date.is_(None)
                    | ShipmentDocumentItem.status.in_(("Draft", "Rejected"))
                ),
            )
            .all()
        )
        for doc in pending_docs:
            imp = file_map.get(doc.import_file_id)
            missing_doc_alerts.append(
                MissingDocAlert(
                    document_id=doc.document_id,
                    document_code=doc.document_code,
                    import_file_id=doc.import_file_id,
                    import_file_code=imp.import_file_code if imp else f"IMP-{doc.import_file_id or '-'}",
                    doc_name=doc.doc_name,
                    status=doc.status,
                )
            )

    active_items = [
        PulseActiveFileItem(
            import_file_id=f.import_file_id,
            import_file_code=f.import_file_code,
            company_name=f.company_name,
            supplier_name=f.supplier_name,
            current_stage=f.current_stage,
            status=f.status,
            progress_percent=float(f.progress_percent or 0.0),
        )
        for f in active_files_orm[:25]
    ]

    return TodayPulseResponse(
        date=today.isoformat(),
        active_files_count=len(active_files_orm),
        active_files=active_items,
        alerts=PulseAlertsBundle(
            demurrage_expiring_48h=demurrage_alerts,
            cost_overruns=cost_overrun_alerts,
            blocking_missing_docs=missing_doc_alerts,
        ),
        summary=PulseSummary(
            critical=len(demurrage_alerts) + len(missing_doc_alerts),
            warning=len(cost_overrun_alerts) + pending_closure_count,
            pending_closure_files=pending_closure_count,
        ),
    )
