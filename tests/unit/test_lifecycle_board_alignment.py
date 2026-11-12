"""
Unit Tests for Lifecycle Board 9-Phase / 25-Step Architecture Alignment.

Verifies:
- 9-Phase lifecycle definitions in `PHASES_DEFINITION`
- Phase 4 naming: "4. Freight Booking"
- Phase 5 naming: "5. Active Tracking & Field Operations" with STEP_07 as "Cargo Shipping & In-Transit Tracking"
- Synchronization engine STAGE_METADATA alignment for STEP_07
- Lifecycle validators VALID_STEP_CODES alignment for STEP_07
- Import file lifecycle initial config alignment for STEP_07
- Router tags reflecting (9 Phases / 25 Steps)
"""

import pytest

from modules.lifecycle_board.lifecycle_kanban_service import (
    PHASES_DEFINITION,
    ORDERED_STEP_CODES,
    STEP_TO_PHASE_MAP,
    STEP_NAME_MAP,
)
from modules.lifecycle_board.sync_engine import STAGE_METADATA, ORDERED_STAGES
from modules.lifecycle_board.validators import VALID_STEP_CODES, validate_step_code
from modules.import_files.import_file_lifecycle_service import STEP_INITIAL_CONFIG
from modules.lifecycle_board.router import router


class TestLifecycleBoardAlignment:
    """Test suite ensuring complete 9-phase / 25-step architecture alignment across backend services."""

    def test_phases_definition_has_exactly_nine_phases(self):
        """Verify PHASES_DEFINITION contains exactly 9 sequential phases."""
        assert len(PHASES_DEFINITION) == 9
        phase_ids = [p["phase_id"] for p in PHASES_DEFINITION]
        assert phase_ids == list(range(1, 10))

    def test_phase_4_freight_booking_title(self):
        """Verify Phase 4 is titled '4. Freight Booking' (removing misleading '& Allocations')."""
        phase_4 = next((p for p in PHASES_DEFINITION if p["phase_id"] == 4), None)
        assert phase_4 is not None
        assert phase_4["title_en"] == "4. Freight Booking"
        assert phase_4["title_ar"] == "المرحلة الرابعة: حجز النولون والشحن الدولي"
        assert phase_4["step_codes"] == ["STEP_06", "STEP_88", "STEP_81", "STEP_82"]
        assert "STEP_06" in phase_4["step_names"]
        assert "STEP_88" in phase_4["step_names"]

    def test_phase_5_active_tracking_and_step_07(self):
        """Verify Phase 5 is titled '5. Active Tracking & Field Operations' and owns STEP_07."""
        phase_5 = next((p for p in PHASES_DEFINITION if p["phase_id"] == 5), None)
        assert phase_5 is not None
        assert phase_5["title_en"] == "5. Active Tracking & Field Operations"
        assert phase_5["title_ar"] == "المرحلة الخامسة: التتبع الميداني والعمليات الحية"
        assert phase_5["step_codes"] == ["STEP_07", "STEP_71", "STEP_85"]
        assert "STEP_07" in phase_5["step_names"]
        name_en, name_ar = phase_5["step_names"]["STEP_07"]
        assert name_en == "Cargo Shipping & In-Transit Tracking"
        assert name_ar == "شحن وتتبع مسار الإبحار الحي"

    def test_sync_engine_stage_metadata_step_07(self):
        """Verify sync_engine STAGE_METADATA accurately maps STEP_07."""
        assert "STEP_07" in STAGE_METADATA
        meta = STAGE_METADATA["STEP_07"]
        assert meta["name_en"] == "Cargo Shipping & In-Transit Tracking"
        assert meta["name_ar"] == "شحن وتتبع مسار الإبحار الحي"
        assert meta["phase_id"] == 5

    def test_validators_valid_step_codes_step_07(self):
        """Verify validators.py VALID_STEP_CODES has STEP_07 mapped correctly."""
        assert "STEP_07" in VALID_STEP_CODES
        assert VALID_STEP_CODES["STEP_07"] == "Cargo Shipping & In-Transit Tracking"
        # Validate that validate_step_code runs without raising
        validate_step_code("STEP_07")

    def test_import_file_lifecycle_service_step_07(self):
        """Verify STEP_INITIAL_CONFIG in import_file_lifecycle_service for STEP_07."""
        assert "STEP_07" in STEP_INITIAL_CONFIG
        step_cfg = STEP_INITIAL_CONFIG["STEP_07"]
        assert step_cfg["module"] == "BP-007 Cargo Shipping & In-Transit Tracking"

    def test_step_maps_consistency(self):
        """Verify STEP_TO_PHASE_MAP and STEP_NAME_MAP consistency."""
        assert STEP_TO_PHASE_MAP["STEP_06"] == 4
        assert STEP_TO_PHASE_MAP["STEP_07"] == 5
        assert STEP_NAME_MAP["STEP_07"] == (
            "Cargo Shipping & In-Transit Tracking",
            "شحن وتتبع مسار الإبحار الحي",
        )

    def test_all_25_steps_covered_in_phases(self):
        """Verify all ordered lifecycle steps are assigned to the 9 phases without gaps."""
        all_steps_in_phases = []
        for p in PHASES_DEFINITION:
            all_steps_in_phases.extend(p["step_codes"])
        assert len(all_steps_in_phases) == 38
        assert set(all_steps_in_phases) == set(ORDERED_STEP_CODES)
        assert set(all_steps_in_phases) <= set(ORDERED_STAGES)

    def test_router_tags_reflect_nine_phases(self):
        """Verify router tags reflect (9 Phases / 25 Steps)."""
        expected_tag = "Shipment Lifecycle Board (9 Phases / 25 Steps)"
        assert expected_tag in router.tags
