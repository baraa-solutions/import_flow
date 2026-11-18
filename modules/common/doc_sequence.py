"""
modules/common/doc_sequence.py
Document sequence and on-board date resolution utilities for ImportFlow ERP.
Provides centralized resolution for shipment on-board dates across Draft B/L,
Booking, and Certificate of Origin validation workflows.
"""
from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any, Optional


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

    # Standard ISO formats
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
    # Remove dots from month abbreviations (e.g., Oct.14,2026 -> Oct 14 2026)
    clean_s = re.sub(r"[.,/]", " ", s).strip()
    parts = clean_s.split()
    if len(parts) == 3:
        for fmt in ("%Y %m %d", "%d %m %Y", "%d %b %Y", "%b %d %Y", "%B %d %Y", "%d %B %Y"):
            try:
                return datetime.strptime(" ".join(parts), fmt).date()
            except ValueError:
                pass

    return None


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
    Resolves the shipped on-board date for a shipment / import file.

    Signature accommodates:
      - resolve_on_board_date(db, import_file_id)
      - resolve_on_board_date(db, review)
      - resolve_on_board_date(review)
      - resolve_on_board_date(import_file_id=123, db=db)
      - resolve_on_board_date(review=review)

    Precedence:
      1. Review session directly supplied (shipped_on_board_date column or inside draft_input_data).
      2. Booking directly supplied (shipped_on_board_date column).
      3. Query database by import_file_id:
         a. Latest DraftBLReviewSession for import_file_id.
         b. ShipmentBooking for import_file_id.
    """
    # 1. Unpack positional arguments flexibly
    actual_db = db
    actual_file_id = import_file_id
    actual_review = review
    actual_booking = booking

    # Check arg1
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

    # Check arg2
    if arg2 is not None:
        if isinstance(arg2, int):
            actual_file_id = arg2
        elif hasattr(arg2, "shipped_on_board_date") or hasattr(arg2, "draft_bl_number"):
            actual_review = arg2
        elif hasattr(arg2, "booking_confirmation_no") or hasattr(arg2, "bill_of_lading_no"):
            actual_booking = arg2
        elif hasattr(arg2, "query") or hasattr(arg2, "execute"):
            actual_db = arg2

    # 2. Check review session if provided
    if actual_review is not None:
        # Direct attribute on review session
        if hasattr(actual_review, "shipped_on_board_date") and actual_review.shipped_on_board_date is not None:
            parsed = parse_flexible_date(actual_review.shipped_on_board_date)
            if parsed:
                return parsed

        # Within draft_input_data dict / JSON
        draft_data = getattr(actual_review, "draft_input_data", None)
        if isinstance(draft_data, dict):
            ob_val = (
                draft_data.get("shipped_on_board_date")
                or draft_data.get("on_board_date")
                or draft_data.get("shipped_on_board")
            )
            parsed = parse_flexible_date(ob_val)
            if parsed:
                return parsed

        # Within system_snapshot_data dict / JSON
        sys_data = getattr(actual_review, "system_snapshot_data", None)
        if isinstance(sys_data, dict):
            ob_val = (
                sys_data.get("shipped_on_board_date")
                or sys_data.get("on_board_date")
                or sys_data.get("booking_shipped_on_board_date")
            )
            parsed = parse_flexible_date(ob_val)
            if parsed:
                return parsed

        # If import_file_id wasn't given, try extracting it from review
        if actual_file_id is None and hasattr(actual_review, "import_file_id"):
            actual_file_id = actual_review.import_file_id

    # 3. Check booking if provided
    if actual_booking is not None:
        if hasattr(actual_booking, "shipped_on_board_date") and actual_booking.shipped_on_board_date is not None:
            parsed = parse_flexible_date(actual_booking.shipped_on_board_date)
            if parsed:
                return parsed
        if actual_file_id is None and hasattr(actual_booking, "import_file_id"):
            actual_file_id = actual_booking.import_file_id

    # 4. If we have a DB session and import_file_id, query DB
    if actual_db is not None and actual_file_id is not None:
        try:
            from modules.import_documentation.model import DraftBLReviewSession

            bl_review = (
                actual_db.query(DraftBLReviewSession)
                .filter(
                    DraftBLReviewSession.import_file_id == actual_file_id,
                    DraftBLReviewSession.is_active == True,  # noqa: E712
                )
                .order_by(DraftBLReviewSession.bl_review_id.desc())
                .first()
            )
            if bl_review is not None:
                if hasattr(bl_review, "shipped_on_board_date") and bl_review.shipped_on_board_date:
                    parsed = parse_flexible_date(bl_review.shipped_on_board_date)
                    if parsed:
                        return parsed
                if isinstance(bl_review.draft_input_data, dict):
                    ob_val = (
                        bl_review.draft_input_data.get("shipped_on_board_date")
                        or bl_review.draft_input_data.get("on_board_date")
                    )
                    parsed = parse_flexible_date(ob_val)
                    if parsed:
                        return parsed
        except Exception:
            pass

        try:
            from modules.freight_booking.model import ShipmentBooking

            booking_rec = (
                actual_db.query(ShipmentBooking)
                .filter(
                    ShipmentBooking.import_file_id == actual_file_id,
                    ShipmentBooking.is_active == True,  # noqa: E712
                )
                .order_by(ShipmentBooking.booking_id.desc())
                .first()
            )
            if booking_rec is not None and booking_rec.shipped_on_board_date:
                parsed = parse_flexible_date(booking_rec.shipped_on_board_date)
                if parsed:
                    return parsed
        except Exception:
            pass

    return None
