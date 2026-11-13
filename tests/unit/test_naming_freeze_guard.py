"""
Automated Permanent Freeze Guard Test for ImportFlow ERP 2.5.1 Architecture.

This guard verifies that:
1. Lifecycle phases count is strictly 6 and titles match docs/frozen_reference_2_5_1.json.
2. Ordered lifecycle step codes count is strictly 25 and match 2.5.1 canonical sequence.
3. No unauthorized phases (PHASE_7..PHASE_10) exist in enum_codes.py or docs/enum_codes.json.
4. Screen numbers (51, 65, 70, 71, 73, 74, 79, 80, 81, 82, 83, 85, 86, 87, 88, 89)
   are never added to ORDERED_STEP_CODES or CANONICAL_STEP_CODES.
5. System message catalog (_phases) is strictly locked to 6 phases.
"""

import json
from pathlib import Path
import pytest

from modules.common import enum_codes
from modules.lifecycle_board.lifecycle_kanban_service import (
    PHASES_DEFINITION,
    ORDERED_STEP_CODES,
    STEP_NAME_MAP,
    STEP_TO_PHASE_MAP,
)
from modules.import_files.import_file_lifecycle_service import (
    STEP_INITIAL_CONFIG,
    CANONICAL_STEP_CODES,
    compute_file_formulas,
)


@pytest.fixture(scope="module")
def frozen_ref():
    ref_path = Path("docs/frozen_reference_2_5_1.json")
    assert ref_path.exists(), "docs/frozen_reference_2_5_1.json must exist"
    with open(ref_path, "r", encoding="utf-8") as f:
        return json.load(f)


def test_freeze_phase_count_and_titles(frozen_ref):
    """Enforces strictly 6 phases with canonical titles."""
    assert len(PHASES_DEFINITION) == 6, f"Expected exactly 6 phases, got {len(PHASES_DEFINITION)}"
    for idx, expected_phase in enumerate(frozen_ref["phases"]):
        actual_phase = PHASES_DEFINITION[idx]
        assert actual_phase["phase_id"] == expected_phase["phase_id"]
        assert actual_phase["title_en"] == expected_phase["title_en"]
        assert actual_phase["title_ar"] == expected_phase["title_ar"]


def test_freeze_ordered_step_codes(frozen_ref):
    """Enforces strictly 25 canonical ordered steps matching 2.5.1 sequence."""
    assert len(ORDERED_STEP_CODES) == 25, f"Expected exactly 25 steps, got {len(ORDERED_STEP_CODES)}"
    assert ORDERED_STEP_CODES == frozen_ref["ordered_step_codes"]

    # Verify no screen numbers are in ORDERED_STEP_CODES
    forbidden_canonical = set(frozen_ref.get("forbidden_canonical_steps", []))
    for forbidden in forbidden_canonical:
        assert forbidden not in ORDERED_STEP_CODES, f"Screen index {forbidden} must NOT be in ORDERED_STEP_CODES"
        assert forbidden not in CANONICAL_STEP_CODES, f"Screen index {forbidden} must NOT be in CANONICAL_STEP_CODES"
        assert forbidden not in STEP_INITIAL_CONFIG, f"Screen index {forbidden} must NOT be in STEP_INITIAL_CONFIG"


def test_freeze_step_to_phase_mapping(frozen_ref):
    """Verifies that every canonical step maps to its frozen phase."""
    expected_mapping = frozen_ref["step_to_phase_map"]
    for step_code in ORDERED_STEP_CODES:
        assert step_code in STEP_TO_PHASE_MAP, f"Step {step_code} missing from STEP_TO_PHASE_MAP"
        assert STEP_TO_PHASE_MAP[step_code] == expected_mapping[step_code]
        assert 1 <= STEP_TO_PHASE_MAP[step_code] <= 6, "Phase ID must be between 1 and 6"


def test_freeze_no_unauthorized_stages_in_enum_codes(frozen_ref):
    """Verifies STAGE enums contain only PHASE_1 to PHASE_6 and no legacy PHASE_7..9."""
    all_stage_codes = enum_codes.codes(enum_codes.STAGE)
    phase_codes = [c for c in all_stage_codes if c.startswith("PHASE_")]
    assert len(phase_codes) == 6, f"STAGE enum should have 6 phases, got {len(phase_codes)}"
    assert phase_codes == ["PHASE_1", "PHASE_2", "PHASE_3", "PHASE_4", "PHASE_5", "PHASE_6"]

    for forbidden in frozen_ref.get("forbidden_phase_codes", []):
        assert forbidden not in all_stage_codes, f"Forbidden phase {forbidden} found in STAGE enum"

    # Check docs/enum_codes.json
    enum_file = Path("docs/enum_codes.json")
    if enum_file.exists():
        with open(enum_file, "r", encoding="utf-8") as f:
            enum_data = json.load(f)
        stage_json = enum_data.get("STAGE", {})
        codes = stage_json.get("codes", {})
        json_phase_codes = [k for k in codes.keys() if k.startswith("PHASE_")]
        assert len(json_phase_codes) == 6
        assert sorted(json_phase_codes) == ["PHASE_1", "PHASE_2", "PHASE_3", "PHASE_4", "PHASE_5", "PHASE_6"]
        for forbidden in frozen_ref.get("forbidden_phase_codes", []):
            assert forbidden not in codes


def test_freeze_system_message_catalog_phases():
    """Verifies system message catalog phases match 2.5.1 canonical names."""
    sm_file = Path("docs/system_message_codes.json")
    assert sm_file.exists(), "docs/system_message_codes.json must exist"
    with open(sm_file, "r", encoding="utf-8") as f:
        sm_data = json.load(f)
    phases = sm_data.get("_phases", {})
    assert len(phases) == 6, f"System message _phases should have 6 entries, got {len(phases)}"
    assert phases["1"] == "1. Pre-Planning & Studies"
    assert phases["2"] == "2. Shipment Initiation"
    assert phases["3"] == "3. Booking & Doc Prep"
    assert phases["4"] == "4. Digital & Banking"
    assert phases["5"] == "5. Port Operations & Clearance"
    assert phases["6"] == "6. Inbound & Final Closure"


def test_freeze_compute_file_formulas_preserves_main_behavior():
    """Verifies formula calculation preserves 2.5.1 values (Form 46 -> 65.0%)."""
    res = compute_file_formulas(form46_no="46/12345")
    assert res["progress_percent"] == 65.0
    assert res["current_module"] == "BP-019 Prepare Customs Declaration 46"
