"""
WP-A6: Freight Category Filtering & Port Charges Estimation Tests.
Verifies that:
1. Booking-based freight estimate uses FREIGHT-category charges only.
2. If only total_freight_cost_usd exists (unsegregated), estimate is labeled 'includes port charges'.
3. Negative test: Non-freight charges (THC, Port Fees, Storage) are excluded from pure freight estimate.
4. Fallback behavior when breakdown is empty or contains zero freight.
"""

import pytest
from unittest.mock import MagicMock
from modules.customs_clearance.declaration_46_service import get_approved_booking_freight_service
from modules.freight_booking.model import ShipmentBooking
from modules.customs_clearance.model import CustomsClearanceRecord
from modules.import_files.model import ImportFile


@pytest.fixture
def mock_db_with_file():
    """Provides a mocked DB session with an active ImportFile and CustomsClearanceRecord."""
    db = MagicMock()
    imp = ImportFile(import_file_id=101, import_file_code="IMP-2026-TEST", is_active=True)
    clearance = CustomsClearanceRecord(
        customs_clearance_id=1,
        clearance_code="CC-2026-TEST",
        import_file_id=101,
        revised_exchange_rate=50.0,
        is_active=True,
    )

    def mock_query(model):
        q = MagicMock()
        if model == ImportFile:
            q.filter.return_value.first.return_value = imp
        elif model == CustomsClearanceRecord:
            q.filter.return_value.first.return_value = clearance
        return q

    db.query.side_effect = mock_query
    return db


def test_freight_estimate_uses_freight_category_only(mock_db_with_file):
    """
    Test that when booking contains mixed charges (FREIGHT + PORT_FEES + STORAGE),
    get_approved_booking_freight_service extracts ONLY the FREIGHT charges.
    """
    db = mock_db_with_file
    booking = ShipmentBooking(
        booking_id=10,
        booking_code="BK-2026-MIXED",
        import_file_id=101,
        status="Confirmed",
        shipping_line_name="Hapag-Lloyd",
        total_freight_cost_usd=3100.0,  # 2200 freight + 600 port + 300 storage
        is_active=True,
        cost_charges_data=[
            {
                "charge_name": "Ocean Freight Base Rate",
                "charge_category": "FREIGHT",
                "charge_type": "OCEAN_FREIGHT",
                "amount_usd": 2200.0,
                "currency": "USD",
            },
            {
                "charge_name": "Terminal Handling Charge (THC)",
                "charge_category": "PORT_FEES",
                "charge_type": "THC",
                "amount_usd": 600.0,
                "currency": "USD",
            },
            {
                "charge_name": "Port Demurrage & Storage",
                "charge_category": "STORAGE",
                "charge_type": "PORT_STORAGE",
                "amount_usd": 300.0,
                "currency": "USD",
            },
        ],
    )

    def query_override(model):
        q = MagicMock()
        if model == ShipmentBooking:
            q.filter.return_value.order_by.return_value.first.return_value = booking
            return q
        elif model == CustomsClearanceRecord:
            record = CustomsClearanceRecord(
                customs_clearance_id=1,
                import_file_id=101,
                revised_exchange_rate=50.0,
                is_active=True,
            )
            q.filter.return_value.order_by.return_value.first.return_value = record
            q.filter.return_value.first.return_value = record
            return q
        elif model == ImportFile:
            imp = ImportFile(import_file_id=101, import_file_code="IMP-2026-TEST", is_active=True)
            q.filter.return_value.first.return_value = imp
            return q
        return q

    db.query.side_effect = query_override

    res = get_approved_booking_freight_service(db, 101)

    assert res["has_booking"] is True
    # Must equal pure FREIGHT charges (2200.0), NOT total_freight_cost_usd (3100.0)
    assert res["total_freight_cost_usd"] == 2200.0
    assert res["freight_cost_egp"] == 2200.0 * 50.0
    assert res["includes_port_charges"] is False
    assert "Sourced from booking cost_charges_data" in res["notes"]


def test_freight_estimate_negative_non_freight_charges_excluded(mock_db_with_file):
    """
    Negative test: If breakdown contains ONLY non-freight charges (e.g. PORT_FEES, ORIGIN_LOCAL),
    the pure freight breakdown produces 0. It falls back to total_freight_cost_usd and marks
    includes_port_charges=True with warning label in notes.
    """
    db = mock_db_with_file
    booking = ShipmentBooking(
        booking_id=11,
        booking_code="BK-2026-NON-FREIGHT",
        import_file_id=101,
        status="Confirmed",
        shipping_line_name="MSC",
        total_freight_cost_usd=900.0,
        is_active=True,
        cost_charges_data=[
            {
                "charge_name": "Documentation Fee",
                "charge_category": "ORIGIN_LOCAL",
                "charge_type": "DOC_FEE",
                "amount_usd": 400.0,
                "currency": "USD",
            },
            {
                "charge_name": "Port Handling Charge",
                "charge_category": "PORT_FEES",
                "charge_type": "PORT_HANDLING",
                "amount_usd": 500.0,
                "currency": "USD",
            },
        ],
    )

    def query_override(model):
        q = MagicMock()
        if model == ShipmentBooking:
            q.filter.return_value.order_by.return_value.first.return_value = booking
            return q
        elif model == CustomsClearanceRecord:
            record = CustomsClearanceRecord(
                customs_clearance_id=1,
                import_file_id=101,
                revised_exchange_rate=50.0,
                is_active=True,
            )
            q.filter.return_value.order_by.return_value.first.return_value = record
            q.filter.return_value.first.return_value = record
            return q
        elif model == ImportFile:
            imp = ImportFile(import_file_id=101, import_file_code="IMP-2026-TEST", is_active=True)
            q.filter.return_value.first.return_value = imp
            return q
        return q

    db.query.side_effect = query_override

    res = get_approved_booking_freight_service(db, 101)

    assert res["has_booking"] is True
    # Non-freight breakdown rejected for pure freight -> fallback to unsegregated total
    assert res["total_freight_cost_usd"] == 900.0
    assert res["includes_port_charges"] is True
    assert "[ESTIMATED - INCLUDES PORT CHARGES]" in res["notes"]


def test_freight_estimate_unsegregated_total_labeled_includes_port_charges(mock_db_with_file):
    """
    Test that when only total_freight_cost_usd exists without charges breakdown,
    the estimate is labeled 'includes port charges' and includes_port_charges=True.
    """
    db = mock_db_with_file
    booking = ShipmentBooking(
        booking_id=12,
        booking_code="BK-2026-FLAT",
        import_file_id=101,
        status="Confirmed",
        shipping_line_name="CMA CGM",
        total_freight_cost_usd=4500.0,
        notes="All-in rate agreed with forwarder",
        is_active=True,
        cost_charges_data=[],
    )

    def query_override(model):
        q = MagicMock()
        if model == ShipmentBooking:
            q.filter.return_value.order_by.return_value.first.return_value = booking
            return q
        elif model == CustomsClearanceRecord:
            record = CustomsClearanceRecord(
                customs_clearance_id=1,
                import_file_id=101,
                revised_exchange_rate=50.0,
                is_active=True,
            )
            q.filter.return_value.order_by.return_value.first.return_value = record
            q.filter.return_value.first.return_value = record
            return q
        elif model == ImportFile:
            imp = ImportFile(import_file_id=101, import_file_code="IMP-2026-TEST", is_active=True)
            q.filter.return_value.first.return_value = imp
            return q
        return q

    db.query.side_effect = query_override

    res = get_approved_booking_freight_service(db, 101)

    assert res["has_booking"] is True
    assert res["total_freight_cost_usd"] == 4500.0
    assert res["includes_port_charges"] is True
    assert "[ESTIMATED - INCLUDES PORT CHARGES]" in res["notes"]
    assert "All-in rate agreed with forwarder" in res["notes"]


def test_freight_estimate_is_base_freight_flag(mock_db_with_file):
    """
    Test that an item marked with is_base_freight=True is recognized as freight
    even if charge_category is unpopulated.
    """
    db = mock_db_with_file
    booking = ShipmentBooking(
        booking_id=13,
        booking_code="BK-2026-BASE-FLAG",
        import_file_id=101,
        status="Confirmed",
        shipping_line_name="Evergreen",
        total_freight_cost_usd=2000.0,
        is_active=True,
        cost_charges_data=[
            {
                "charge_name": "Contract Base Freight",
                "is_base_freight": True,
                "amount": 1800.0,
                "currency": "USD",
            },
        ],
    )

    def query_override(model):
        q = MagicMock()
        if model == ShipmentBooking:
            q.filter.return_value.order_by.return_value.first.return_value = booking
            return q
        elif model == CustomsClearanceRecord:
            record = CustomsClearanceRecord(
                customs_clearance_id=1,
                import_file_id=101,
                revised_exchange_rate=50.0,
                is_active=True,
            )
            q.filter.return_value.order_by.return_value.first.return_value = record
            q.filter.return_value.first.return_value = record
            return q
        elif model == ImportFile:
            imp = ImportFile(import_file_id=101, import_file_code="IMP-2026-TEST", is_active=True)
            q.filter.return_value.first.return_value = imp
            return q
        return q

    db.query.side_effect = query_override

    res = get_approved_booking_freight_service(db, 101)

    assert res["has_booking"] is True
    assert res["total_freight_cost_usd"] == 1800.0
    assert res["includes_port_charges"] is False


def test_freight_estimate_fallback_to_shipping_scenario(mock_db_with_file):
    """
    Test that when no ShipmentBooking exists, fallback to ShippingScenarioItem succeeds
    and sets includes_port_charges=False.
    """
    db = mock_db_with_file
    from modules.shipping_scenarios.model import ShippingScenarioItem

    scenario_item = ShippingScenarioItem(
        item_id=5,
        session_id=1,
        provider_name="Apex Logistics",
        total_quotation_amount=2800.0,
        quotation_currency="USD",
        is_selected=True,
        notes="Awarded quote scenario",
    )

    def query_override(model):
        q = MagicMock()
        if model == ShipmentBooking:
            q.filter.return_value.order_by.return_value.first.return_value = None
            return q
        elif model == ShippingScenarioItem:
            q.join.return_value.filter.return_value.order_by.return_value.first.return_value = scenario_item
            return q
        elif model == CustomsClearanceRecord:
            record = CustomsClearanceRecord(
                customs_clearance_id=1,
                import_file_id=101,
                revised_exchange_rate=50.0,
                is_active=True,
            )
            q.filter.return_value.order_by.return_value.first.return_value = record
            q.filter.return_value.first.return_value = record
            return q
        elif model == ImportFile:
            imp = ImportFile(import_file_id=101, import_file_code="IMP-2026-TEST", is_active=True)
            q.filter.return_value.first.return_value = imp
            return q
        return q

    db.query.side_effect = query_override

    res = get_approved_booking_freight_service(db, 101)

    assert res["has_booking"] is True
    assert res["source"] == "ShippingScenarioItem"
    assert res["freight_forwarder_name"] == "Apex Logistics"
    assert res["total_freight_cost_usd"] == 2800.0
    assert res["includes_port_charges"] is False


def test_freight_estimate_no_booking_or_scenario_returns_empty(mock_db_with_file):
    """
    Test that when neither booking nor scenario exists, returns has_booking=False and
    includes_port_charges=False.
    """
    db = mock_db_with_file
    from modules.shipping_scenarios.model import ShippingScenarioItem

    def query_override(model):
        q = MagicMock()
        if model == ShipmentBooking:
            q.filter.return_value.order_by.return_value.first.return_value = None
            return q
        elif model == ShippingScenarioItem:
            q.join.return_value.filter.return_value.order_by.return_value.first.return_value = None
            return q
        elif model == ImportFile:
            imp = ImportFile(import_file_id=101, import_file_code="IMP-2026-TEST", is_active=True)
            q.filter.return_value.first.return_value = imp
            return q
        return q

    db.query.side_effect = query_override

    res = get_approved_booking_freight_service(db, 101)

    assert res["has_booking"] is False
    assert res["total_freight_cost_usd"] == 0.0
    assert res["includes_port_charges"] is False

