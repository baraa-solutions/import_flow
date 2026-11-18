"""
modules/common/doc_sequence.py
Shipment Document Sequence and Milestone Resolution Helpers.

Provides canonical date resolvers for document sequence validation across:
- Draft B/L review (shipped on board date)
- Certificate of Origin review (retrospective issuance check)
- Proactive COO tasks (sailing / on-board date check)
- Bank Form 4 validation (final documents approval check)
"""
from datetime import date, datetime
import logging
from typing import Any, Optional, Union
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)


def _to_date(val: Any) -> Optional[date]:
    """Helper to safely coerce a date, datetime, or ISO string to a datetime.date."""
    if val is None:
        return None
    if isinstance(val, date) and not isinstance(val, datetime):
        return val
    if isinstance(val, datetime):
        return val.date()
    if isinstance(val, str):
        val = val.strip()
        if not val:
            return None
        try:
            return date.fromisoformat(val[:10])
        except Exception:
            pass
    return None


def is_before(d1: Any, d2: Any) -> bool:
    """Return True if date d1 is strictly earlier than date d2."""
    date1 = _to_date(d1)
    date2 = _to_date(d2)
    if date1 is None or date2 is None:
        return False
    return date1 < date2


def resolve_on_board_date(
    db: Optional[Session] = None,
    import_file_id: Optional[int] = None,
    review: Optional[Any] = None,
) -> Optional[date]:
    """
    Resolve the canonical shipped-on-board date for a shipment / import file.

    Priority order:
    1. Explicit review session object if provided and has shipped_on_board_date.
    2. DraftBLReviewSession for import_file_id in database.
    3. ShipmentBooking.shipped_on_board_date (or actual_departure_date) for import_file_id.
    """
    # 0. Handle loose argument swapping if caller passed (review) or (import_file_id, db)
    if db is not None and not hasattr(db, "query") and not hasattr(db, "execute"):
        if hasattr(db, "shipped_on_board_date") or hasattr(db, "import_file_id"):
            review = db
            db = None
        elif isinstance(db, int):
            import_file_id = db
            db = None

    if review is not None:
        on_board = getattr(review, "shipped_on_board_date", None)
        if on_board:
            d = _to_date(on_board)
            if d:
                return d
        if import_file_id is None:
            import_file_id = getattr(review, "import_file_id", None)

    if not db or not import_file_id:
        return None

    # 1. DraftBLReviewSession
    try:
        from modules.import_documentation.model import DraftBLReviewSession
        if hasattr(DraftBLReviewSession, "shipped_on_board_date"):
            bl_session = (
                db.query(DraftBLReviewSession)
                .filter(
                    DraftBLReviewSession.import_file_id == import_file_id,
                    DraftBLReviewSession.is_active == True,  # noqa: E712
                )
                .order_by(DraftBLReviewSession.bl_review_id.desc())
                .first()
            )
            if bl_session and getattr(bl_session, "shipped_on_board_date", None):
                d = _to_date(bl_session.shipped_on_board_date)
                if d:
                    return d
    except Exception as exc:
        logger.debug("Failed querying DraftBLReviewSession for on_board_date: %s", exc)

    # 2. ShipmentBooking
    try:
        from modules.freight_booking.model import ShipmentBooking
        booking = (
            db.query(ShipmentBooking)
            .filter(ShipmentBooking.import_file_id == import_file_id)
            .order_by(ShipmentBooking.booking_id.desc())
            .first()
        )
        if booking:
            if getattr(booking, "shipped_on_board_date", None):
                d = _to_date(booking.shipped_on_board_date)
                if d:
                    return d
            if getattr(booking, "actual_departure_date", None):
                d = _to_date(booking.actual_departure_date)
                if d:
                    return d
    except Exception as exc:
        logger.debug("Failed querying ShipmentBooking for on_board_date: %s", exc)

    return None


def resolve_etd(
    db: Session,
    import_file_id: Optional[int] = None,
) -> Optional[date]:
    """Resolve Estimated Time of Departure (ETD) from ShipmentBooking for an import file."""
    if not db or not import_file_id:
        return None
    try:
        from modules.freight_booking.model import ShipmentBooking
        booking = (
            db.query(ShipmentBooking)
            .filter(ShipmentBooking.import_file_id == import_file_id)
            .order_by(ShipmentBooking.booking_id.desc())
            .first()
        )
        if booking and getattr(booking, "etd", None):
            return _to_date(booking.etd)
    except Exception as exc:
        logger.debug("Failed querying ShipmentBooking for etd: %s", exc)
    return None


def resolve_final_docs_approval_date(
    db: Session,
    import_file_id: int,
) -> Optional[date]:
    """
    Resolve the date when final shipping documents were approved for customs/bank submission.
    
    Checks DocsCustomsApprovalSession (customs_signoff_date, commercial_signoff_date, or updated_at when approved).
    """
    if not db or not import_file_id:
        return None

    try:
        from modules.docs_customs_approval.model import DocsCustomsApprovalSession
        session = (
            db.query(DocsCustomsApprovalSession)
            .filter(DocsCustomsApprovalSession.import_file_id == import_file_id)
            .order_by(DocsCustomsApprovalSession.session_id.desc())
            .first()
        )
        if session:
            if getattr(session, "customs_signoff_date", None):
                d = _to_date(session.customs_signoff_date)
                if d:
                    return d
            if getattr(session, "commercial_signoff_date", None):
                d = _to_date(session.commercial_signoff_date)
                if d:
                    return d
            if getattr(session, "overall_status", None) in ("APPROVED", "COMPLETED"):
                if getattr(session, "updated_at", None):
                    d = _to_date(session.updated_at)
                    if d:
                        return d
    except Exception as exc:
        logger.debug("Failed querying DocsCustomsApprovalSession for final docs approval date: %s", exc)

    return None



def resolve_etd(
    db: Any = None,
    import_file_id: Optional[int] = None,
    *,
    booking: Any = None,
) -> Optional[Union[date, datetime]]:
    """
    Resolves the Estimated Time of Departure (ETD) from the shipment booking for an import file.
    Tolerant of positional or keyword arguments:
      - resolve_etd(db, import_file_id)
      - resolve_etd(booking=booking)
    """
    if booking is not None:
        return getattr(booking, "etd", None)

    if db is not None and import_file_id is not None:
        try:
            from modules.freight_booking.model import ShipmentBooking

            booking_rec = (
                db.query(ShipmentBooking)
                .filter(
                    ShipmentBooking.import_file_id == import_file_id,
                    ShipmentBooking.is_active == True,  # noqa: E712
                )
                .order_by(ShipmentBooking.booking_id.desc())
                .first()
            )
            if booking_rec is not None:
                return getattr(booking_rec, "etd", None)
        except Exception:
            pass

    return None


def is_before(
    a: Optional[Union[date, datetime, str]],
    b: Optional[Union[date, datetime, str]],
) -> Optional[bool]:
    """
    Safely checks if date/datetime 'a' is strictly before date/datetime 'b'.
    Tolerant of None: returns None if either value is None or unparseable.
    Handles dates, datetimes, and flexible date strings.
    """
    if a is None or b is None:
        return None

    parsed_a = parse_flexible_date(a) if not isinstance(a, date) else (a.date() if isinstance(a, datetime) else a)
    parsed_b = parse_flexible_date(b) if not isinstance(b, date) else (b.date() if isinstance(b, datetime) else b)

    if parsed_a is None or parsed_b is None:
        return None

    return parsed_a < parsed_b
