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


def parse_flexible_date(val: Any) -> Optional[date]:
    """
    Parse a date from string, datetime, or date.
    Supports formats like:
      - 2026-10-14, 2026/10/14
      - 14-OCT-2026, 14-Oct-2026, 14/10/2026
      - Oct.14,2026, Oct 14, 2026, October 14, 2026
    """
    if val is None or val == "":
        return None
    if isinstance(val, date) and not isinstance(val, datetime):
        return val
    if isinstance(val, datetime):
        return val.date()
    if not isinstance(val, str):
        return None

    s = val.strip()
    if not s:
        return None

    import re
    # Standard formats
    for fmt in (
        "%Y-%m-%d",
        "%Y/%m/%d",
        "%d/%m/%Y",
        "%d-%m-%Y",
        "%d-%b-%Y",
        "%d-%B-%Y",
        "%b.%d,%Y",
        "%b.%d, %Y",
        "%b %d, %Y",
        "%B %d, %Y",
        "%d %b %Y",
        "%d %B %Y",
    ):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            pass

    # Regex fallback for normalized string
    clean_s = re.sub(r"[.,/]", " ", s).strip()
    parts = clean_s.split()
    if len(parts) == 3:
        for fmt in ("%Y %m %d", "%d %m %Y", "%d %b %Y", "%b %d %Y", "%B %d %Y", "%d %B %Y"):
            try:
                return datetime.strptime(" ".join(parts), fmt).date()
            except ValueError:
                pass

    try:
        return date.fromisoformat(s[:10])
    except Exception:
        pass

    return None


_to_date = parse_flexible_date



parse_flexible_date = _to_date


def is_before(d1: Any, d2: Any) -> bool:
    """Return True if date d1 is strictly earlier than date d2."""
    date1 = _to_date(d1)
    date2 = _to_date(d2)
    if date1 is None or date2 is None:
        return False
    return date1 < date2


def resolve_on_board_date(
    arg1: Any = None,
    arg2: Any = None,
    *,
    db: Any = None,
    import_file_id: Optional[int] = None,
    review: Any = None,
    booking: Any = None,
    **kwargs: Any,
) -> Optional[date]:
    """
    Resolve the canonical shipped-on-board date for a shipment / import file.

    Signature accommodates:
      - resolve_on_board_date(db, import_file_id)
      - resolve_on_board_date(db, review)
      - resolve_on_board_date(review)
      - resolve_on_board_date(import_file_id=123, db=db)
      - resolve_on_board_date(review=review)

    Priority order:
    1. Explicit review session object if provided and has shipped_on_board_date.
    2. Booking object if provided and has shipped_on_board_date.
    3. Query database by import_file_id:
       a. DraftBLReviewSession for import_file_id.
       b. ShipmentBooking for import_file_id.
    """
    actual_db = db
    actual_file_id = import_file_id
    actual_review = review
    actual_booking = booking

    if arg1 is not None:
        if hasattr(arg1, "query") or hasattr(arg1, "execute"):
            actual_db = arg1
        elif isinstance(arg1, int):
            actual_file_id = arg1
        elif isinstance(arg1, (date, datetime)):
            return parse_flexible_date(arg1)
        elif hasattr(arg1, "shipped_on_board_date") or hasattr(arg1, "draft_bl_number"):
            actual_review = arg1
        elif hasattr(arg1, "booking_confirmation_no") or hasattr(arg1, "bill_of_lading_no"):
            actual_booking = arg1

    if arg2 is not None:
        if isinstance(arg2, int):
            actual_file_id = arg2
        elif hasattr(arg2, "shipped_on_board_date") or hasattr(arg2, "draft_bl_number"):
            actual_review = arg2
        elif hasattr(arg2, "booking_confirmation_no") or hasattr(arg2, "bill_of_lading_no"):
            actual_booking = arg2
        elif hasattr(arg2, "query") or hasattr(arg2, "execute"):
            actual_db = arg2

    if actual_review is not None:
        on_board = getattr(actual_review, "shipped_on_board_date", None)
        if on_board:
            d = parse_flexible_date(on_board)
            if d:
                return d
        draft_data = getattr(actual_review, "draft_input_data", None)
        if isinstance(draft_data, dict):
            ob_val = draft_data.get("shipped_on_board_date") or draft_data.get("on_board_date")
            d = parse_flexible_date(ob_val)
            if d:
                return d
        if actual_file_id is None:
            actual_file_id = getattr(actual_review, "import_file_id", None)

    if actual_booking is not None:
        on_board = getattr(actual_booking, "shipped_on_board_date", None)
        if on_board:
            d = parse_flexible_date(on_board)
            if d:
                return d
        if actual_file_id is None:
            actual_file_id = getattr(actual_booking, "import_file_id", None)

    if not actual_db or not actual_file_id:
        return None

    # 1. DraftBLReviewSession
    try:
        from modules.import_documentation.model import DraftBLReviewSession
        bl_session = (
            actual_db.query(DraftBLReviewSession)
            .filter(
                DraftBLReviewSession.import_file_id == actual_file_id,
                DraftBLReviewSession.is_active == True,  # noqa: E712
            )
            .order_by(DraftBLReviewSession.bl_review_id.desc())
            .first()
        )
        if bl_session and getattr(bl_session, "shipped_on_board_date", None):
            d = parse_flexible_date(bl_session.shipped_on_board_date)
            if d:
                return d
    except Exception as exc:
        logger.debug("Failed querying DraftBLReviewSession for on_board_date: %s", exc)

    # 2. ShipmentBooking
    try:
        from modules.freight_booking.model import ShipmentBooking
        booking = (
            actual_db.query(ShipmentBooking)
            .filter(ShipmentBooking.import_file_id == actual_file_id)
            .order_by(ShipmentBooking.booking_id.desc())
            .first()
        )
        if booking:
            if getattr(booking, "shipped_on_board_date", None):
                d = parse_flexible_date(booking.shipped_on_board_date)
                if d:
                    return d
            if getattr(booking, "actual_departure_date", None):
                d = parse_flexible_date(booking.actual_departure_date)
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
