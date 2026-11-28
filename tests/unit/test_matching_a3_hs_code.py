"""TDD tests for A3: full HS normalization without 6-digit truncation."""
from modules.compliance.service import _match_hs_code
from modules.import_documentation.ai_reconciliation_matcher import match_invoice_with_bl


def _hs_row(inv_hs, bl_hs):
    res = match_invoice_with_bl(
        {"acid_number": "1" * 19, "hs_code": inv_hs},
        {"acid_number": "1" * 19, "hs_code": bl_hs},
    )
    return next(r for r in res["comparison_matrix"] if r["item_code"] == "CHK_HS_CODE"), res


def test_a3_exact_match_after_normalization():
    row, _ = _hs_row("4820.50.0000", "4820 50 0000")
    assert row["match_status"] == "MATCH"
    assert row["severity"] == "NONE"


def test_a3_length_mismatch_full_prefix_warns_and_names_both():
    row, res = _hs_row("4820500000", "482050000")
    assert row["severity"] == "WARNING"
    assert row["warning_code"] == "HS_LENGTH_MISMATCH"
    assert "4820500000" in row["details"]
    assert "482050000" in row["details"]
    assert res["warning_discrepancies_count"] >= 1


def test_a3_diff_within_first_8_digits_is_mismatch():
    row, _ = _hs_row("4820500000", "4820990000")
    assert row["match_status"] == "MISMATCH"
    assert row["severity"] == "WARNING"


def test_a3_diff_only_in_digits_9_to_10_is_warning():
    row, _ = _hs_row("4820500010", "4820500020")
    assert row["severity"] == "WARNING"
    assert row["match_status"] != "MATCH"


def test_a3_compliance_hs_helper_preserves_prefixes_and_normalizes():
    assert _match_hs_code(["9403", "8418.10"], "9403.10.51") is True
    assert _match_hs_code(["4820.50.00.10"], "4820 50 00 20") is False
